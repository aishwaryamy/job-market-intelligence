"""
FastAPI routes for the Job Market Intelligence API.

POST /api/analyze       — upload resume PDF, get full intelligence report
GET  /api/trends        — get current trending skills from the market
GET  /api/stats         — DB stats (jobs, skills, companies indexed)
POST /api/ingest        — trigger a scrape + ingest cycle (admin)
GET  /api/health        — health check
"""
import uuid
import logging
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.queries import get_db_stats, get_trending_skills
from app.agents.graph import run_analysis
from app.utils.skill_extractor import extract_skills_from_resume
from app.models.schemas import (
    AnalysisResponse,
    IngestStatusResponse,
    TrendingSkillsResponse,
)

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.get("/stats", response_model=IngestStatusResponse)
async def get_stats(db: AsyncSession = Depends(get_db)):
    stats = await get_db_stats(db)
    return stats


@router.get("/trends", response_model=TrendingSkillsResponse)
async def get_trends(db: AsyncSession = Depends(get_db)):
    """Return current top trending skills from the knowledge graph."""
    skills = await get_trending_skills(db, limit=30)
    skills_data = [
        {"skill": s.name, "mention_count": s.mention_count, "category": s.category or "general"}
        for s in skills
    ]
    by_category: dict = {}
    for s in skills_data:
        by_category.setdefault(s["category"], []).append(s["skill"])

    return {"skills": skills_data, "by_category": by_category}


@router.post("/analyze", response_model=AnalysisResponse)
async def analyze_resume(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload a resume PDF and receive a full job market intelligence report.
    """
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    session_id = str(uuid.uuid4())

    # Extract text from PDF
    try:
        pdf_bytes = await file.read()
        resume_text = _extract_pdf_text(pdf_bytes)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Could not read PDF: {e}")

    if len(resume_text.strip()) < 50:
        raise HTTPException(status_code=422, detail="PDF appears to be empty or unreadable")

    # Extract skills from resume text using Claude
    try:
        resume_data = await extract_skills_from_resume(resume_text)
    except Exception as e:
        logger.error(f"Resume extraction failed: {e}")
        raise HTTPException(status_code=500, detail="Failed to extract skills from resume")

    # Run the full LangGraph agent pipeline
    try:
        result = await run_analysis(
            db=db,
            resume_skills=resume_data.get("skills", []),
            resume_text=resume_text,
            resume_years_experience=resume_data.get("years_experience"),
            resume_current_role=resume_data.get("current_role"),
            session_id=session_id,
        )
    except Exception as e:
        logger.error(f"Agent pipeline failed: {e}")
        raise HTTPException(status_code=500, detail="Analysis pipeline failed")

    return AnalysisResponse(
        session_id=session_id,
        summary=result.get("summary", ""),
        trending_skills=result.get("trending_skills", [])[:20],
        skills_you_have=result.get("skills_you_have", []),
        skill_gaps=result.get("skill_gaps", []),
        skills_to_add=result.get("skills_to_add", []),
        matched_companies=result.get("matched_companies", []),
        similar_jobs=result.get("similar_jobs", []),
        recommendations=result.get("recommendations", []),
        errors=result.get("errors", []),
    )


@router.post("/ingest")
async def trigger_ingest(background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    """
    Trigger a full scrape + ingestion cycle in the background.
    This is the admin endpoint — call it once to seed your DB.
    """
    background_tasks.add_task(_run_full_ingestion, db)
    return {"message": "Ingestion started in background. Check /api/stats for progress."}


async def _run_full_ingestion(db: AsyncSession):
    """Full ingestion pipeline: scrape → extract → store."""
    from app.scrapers.hn_scraper import scrape_hn_who_is_hiring
    from app.scrapers.company_scraper import scrape_all_companies
    from app.utils.skill_extractor import extract_skills_batch
    from app.utils.embeddings import generate_embeddings_batch
    from app.db.queries import (
        create_job_posting,
        get_or_create_company,
        get_or_create_skill,
        add_job_skill_edge,
        upsert_company_skill,
        increment_skill_mention,
        mark_job_processed,
    )

    logger.info("Starting full ingestion pipeline")

    try:
        # 1. Scrape
        hn_jobs = await scrape_hn_who_is_hiring(max_comments=100)
        company_jobs = await scrape_all_companies()
        all_jobs = hn_jobs + company_jobs
        logger.info(f"Scraped {len(all_jobs)} total job postings")

        # 2. Extract skills
        all_jobs = await extract_skills_batch(all_jobs, delay=0.5)

        # 3. Store in DB
        for job_data in all_jobs:
            # Get or create company
            company_name = job_data.get("company_name", "Unknown")
            company = await get_or_create_company(db, name=company_name)

            # Create job posting
            job = await create_job_posting(
                db,
                title=job_data.get("title", "")[:500],
                company_id=company.id,
                source=job_data.get("source", "unknown"),
                source_url=job_data.get("source_url"),
                raw_text=job_data.get("raw_text", ""),
                extracted_skills={"skills": job_data.get("extracted_skills", [])},
                extracted_role_level=job_data.get("extracted_role_level"),
                location=job_data.get("location"),
                remote=job_data.get("remote"),
                posted_at=job_data.get("posted_at"),
            )

            # Create skill nodes and edges
            for skill_name in job_data.get("extracted_skills", []):
                if not skill_name or len(skill_name) < 2:
                    continue
                skill = await get_or_create_skill(db, name=skill_name)
                await increment_skill_mention(db, skill.id)
                await add_job_skill_edge(db, job.id, skill.id)
                if company:
                    await upsert_company_skill(db, company.id, skill.id)

        await db.commit()

        # 4. Generate embeddings for all jobs
        from app.db.queries import get_unprocessed_jobs
        unprocessed = await get_unprocessed_jobs(db, limit=500)
        texts = [j.raw_text[:1500] for j in unprocessed]
        embeddings = generate_embeddings_batch(texts)

        for job, emb in zip(unprocessed, embeddings):
            skills = (job.extracted_skills or {}).get("skills", [])
            await mark_job_processed(db, job.id, skills, emb)

        await db.commit()
        logger.info("Ingestion pipeline complete")

    except Exception as e:
        logger.error(f"Ingestion pipeline failed: {e}")
        await db.rollback()


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract plain text from a PDF file."""
    import io
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(pdf_bytes))
    parts = []
    for page in reader.pages:
        text = page.extract_text()
        if text:
            parts.append(text)
    return "\n".join(parts)
