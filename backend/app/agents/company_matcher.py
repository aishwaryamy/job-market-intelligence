"""
Node 3: Company Matcher

Uses the knowledge graph (CompanySkillEdge table) to find companies
that are the best match for the user's current skill set.
Also does semantic search on job postings to surface relevant open roles.
"""
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from app.agents.state import AgentState
from app.db.queries import get_skill_overlap, semantic_search_jobs
from app.utils.embeddings import generate_embedding

logger = logging.getLogger(__name__)


async def company_matcher_node(state: AgentState, db: AsyncSession) -> dict:
    """
    Find best-fit companies and semantically similar open roles.
    Updates: matched_companies, similar_jobs
    """
    logger.info("Running Company Matcher node")

    resume_skills = state.get("resume_skills", [])
    resume_text = state.get("resume_text", "")

    if not resume_skills:
        return {
            "matched_companies": [],
            "similar_jobs": [],
            "errors": ["No resume skills to match against"],
        }

    try:
        # Knowledge graph query: which companies use the most of your skills?
        company_rows = await get_skill_overlap(db, skill_names=resume_skills)

        matched_companies = []
        for row in company_rows:
            company_name, matched_count, total_freq = row
            fit_score = min(round((matched_count / max(len(resume_skills), 1)) * 100, 1), 100.0)
            matched_companies.append({
                "company": company_name,
                "matched_skills": matched_count,
                "total_skill_mentions": total_freq,
                "fit_score": fit_score,
                "why": _generate_match_reason(company_name, matched_count, total_freq),
            })

        # Sort by fit score
        matched_companies.sort(key=lambda x: x["fit_score"], reverse=True)

        # Semantic search: find open roles most similar to this resume
        similar_jobs = []
        if resume_text:
            embedding = generate_embedding(resume_text[:2000])
            if embedding:
                job_rows = await semantic_search_jobs(db, query_embedding=embedding, limit=8)
                for job in job_rows:
                    similar_jobs.append({
                        "title": job.title,
                        "source": job.source,
                        "source_url": job.source_url or "",
                        "skills": (job.extracted_skills or {}).get("skills", [])[:6],
                        "location": job.location,
                        "remote": job.remote,
                    })

        logger.info(f"Company Matcher: {len(matched_companies)} companies, {len(similar_jobs)} similar jobs")
        return {
            "matched_companies": matched_companies[:10],
            "similar_jobs": similar_jobs,
        }

    except Exception as e:
        logger.error(f"Company Matcher error: {e}")
        return {
            "matched_companies": [],
            "similar_jobs": [],
            "errors": [f"Company Matcher failed: {str(e)}"],
        }


def _generate_match_reason(company: str, matched_skills: int, total_freq: int) -> str:
    """Generate a human-readable explanation for the match."""
    if matched_skills >= 10:
        return f"Strong match — they use {matched_skills} of your skills across their tech stack"
    elif matched_skills >= 5:
        return f"Good match — {matched_skills} overlapping skills, appearing {total_freq} times in postings"
    else:
        return f"{matched_skills} skill overlaps found in {total_freq} job mentions"
