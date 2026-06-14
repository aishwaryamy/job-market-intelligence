"""
Reusable database query functions used by scrapers, agents, and API routes.
"""
from typing import Optional, List
from sqlalchemy import select, update, func, text
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.models import Company, Skill, JobPosting, JobSkillEdge, CompanySkillEdge


# ── Companies ──────────────────────────────────────────────────────────────

async def get_or_create_company(db: AsyncSession, name: str, **kwargs) -> Company:
    result = await db.execute(select(Company).where(Company.name == name))
    company = result.scalar_one_or_none()
    if not company:
        company = Company(name=name, **kwargs)
        db.add(company)
        await db.flush()
    return company


# ── Skills ─────────────────────────────────────────────────────────────────

async def get_or_create_skill(db: AsyncSession, name: str, category: Optional[str] = None) -> Skill:
    normalized = name.strip().lower()
    result = await db.execute(select(Skill).where(Skill.name == normalized))
    skill = result.scalar_one_or_none()
    if not skill:
        skill = Skill(name=normalized, category=category)
        db.add(skill)
        await db.flush()
    return skill


async def increment_skill_mention(db: AsyncSession, skill_id: int):
    await db.execute(
        update(Skill).where(Skill.id == skill_id).values(mention_count=Skill.mention_count + 1)
    )


async def get_trending_skills(db: AsyncSession, limit: int = 20) -> List[Skill]:
    result = await db.execute(
        select(Skill).order_by(Skill.mention_count.desc()).limit(limit)
    )
    return result.scalars().all()


# ── Job Postings ────────────────────────────────────────────────────────────

async def create_job_posting(db: AsyncSession, **kwargs) -> JobPosting:
    job = JobPosting(**kwargs)
    db.add(job)
    await db.flush()
    return job


async def get_unprocessed_jobs(db: AsyncSession, limit: int = 50) -> List[JobPosting]:
    result = await db.execute(
        select(JobPosting).where(JobPosting.processed == False).limit(limit)
    )
    return result.scalars().all()


async def mark_job_processed(db: AsyncSession, job_id: int, skills: list, embedding: list):
    await db.execute(
        update(JobPosting)
        .where(JobPosting.id == job_id)
        .values(
            processed=True,
            extracted_skills={"skills": skills},
            embedding=embedding,
        )
    )


async def semantic_search_jobs(
    db: AsyncSession, query_embedding: List[float], limit: int = 10
) -> List[JobPosting]:
    """Find jobs most similar to a query embedding using pgvector cosine distance."""
    result = await db.execute(
        select(JobPosting)
        .where(JobPosting.embedding.isnot(None))
        .order_by(JobPosting.embedding.cosine_distance(query_embedding))
        .limit(limit)
    )
    return result.scalars().all()


# ── Knowledge Graph Edges ───────────────────────────────────────────────────

async def add_job_skill_edge(
    db: AsyncSession, job_id: int, skill_id: int, weight: float = 1.0
):
    edge = JobSkillEdge(job_posting_id=job_id, skill_id=skill_id, weight=weight)
    db.add(edge)


async def upsert_company_skill(db: AsyncSession, company_id: int, skill_id: int):
    result = await db.execute(
        select(CompanySkillEdge).where(
            CompanySkillEdge.company_id == company_id,
            CompanySkillEdge.skill_id == skill_id,
        )
    )
    edge = result.scalar_one_or_none()
    if edge:
        edge.frequency += 1
    else:
        db.add(CompanySkillEdge(company_id=company_id, skill_id=skill_id, frequency=1))


async def get_companies_for_skill(db: AsyncSession, skill_name: str, limit: int = 10) -> list:
    """Knowledge graph query: which companies use this skill most?"""
    result = await db.execute(
        text("""
            SELECT c.name, cse.frequency
            FROM company_skill_edges cse
            JOIN companies c ON c.id = cse.company_id
            JOIN skills s ON s.id = cse.skill_id
            WHERE s.name = :skill
            ORDER BY cse.frequency DESC
            LIMIT :limit
        """),
        {"skill": skill_name.lower(), "limit": limit},
    )
    return result.fetchall()


async def get_skill_overlap(db: AsyncSession, skill_names: List[str]) -> list:
    """
    Knowledge graph query: given a list of skills,
    find companies that use the most of them (best fit companies).
    """
    if not skill_names:
        return []
    placeholders = ", ".join(f":s{i}" for i in range(len(skill_names)))
    params = {f"s{i}": s.lower() for i, s in enumerate(skill_names)}
    result = await db.execute(
        text(f"""
            SELECT c.name, COUNT(DISTINCT s.id) as matched_skills, SUM(cse.frequency) as total_freq
            FROM company_skill_edges cse
            JOIN companies c ON c.id = cse.company_id
            JOIN skills s ON s.id = cse.skill_id
            WHERE s.name IN ({placeholders})
            GROUP BY c.name
            ORDER BY matched_skills DESC, total_freq DESC
            LIMIT 15
        """),
        params,
    )
    return result.fetchall()


# ── Stats ───────────────────────────────────────────────────────────────────

async def get_db_stats(db: AsyncSession) -> dict:
    jobs = await db.execute(select(func.count()).select_from(JobPosting))
    skills = await db.execute(select(func.count()).select_from(Skill))
    companies = await db.execute(select(func.count()).select_from(Company))
    return {
        "total_jobs": jobs.scalar(),
        "total_skills": skills.scalar(),
        "total_companies": companies.scalar(),
    }
