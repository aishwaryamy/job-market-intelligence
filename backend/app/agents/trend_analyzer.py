"""
Node 1: Trend Analyzer

Queries the knowledge graph to find which skills are trending
in the current job market. Returns skill counts, categories,
and a trend score based on recency-weighted mention frequency.
"""
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from app.agents.state import AgentState
from app.db.models import Skill

logger = logging.getLogger(__name__)


async def trend_analyzer_node(state: AgentState, db: AsyncSession) -> dict:
    """
    Analyze market trends from the job postings in the knowledge graph.
    Updates: trending_skills, trending_by_category
    """
    logger.info("Running Trend Analyzer node")

    try:
        # Get top trending skills by mention count
        result = await db.execute(
            select(Skill)
            .order_by(Skill.mention_count.desc())
            .limit(50)
        )
        top_skills = result.scalars().all()

        if not top_skills:
            logger.warning("No skills in DB yet — run the ingestion pipeline first")
            return {
                "trending_skills": [],
                "trending_by_category": {},
                "errors": ["No data in database yet. Run the ingestion pipeline first."],
            }

        trending_skills = [
            {
                "skill": s.name,
                "mention_count": s.mention_count,
                "category": s.category or "general",
                "trend_score": _compute_trend_score(s),
            }
            for s in top_skills
        ]

        # Group by category
        by_category: dict[str, list] = {}
        for item in trending_skills:
            cat = item["category"]
            by_category.setdefault(cat, []).append(item["skill"])

        # Also get skill velocity from recent postings (last 30 days)
        recent_skills = await _get_recent_trending(db, days=30, limit=20)

        # Merge recent signal into trending list
        for rs in recent_skills:
            for ts in trending_skills:
                if ts["skill"] == rs["skill"]:
                    ts["recent_mentions"] = rs["recent_count"]
                    ts["trend_score"] *= 1.5  # boost recently active skills
                    break

        # Re-sort by trend score
        trending_skills.sort(key=lambda x: x.get("trend_score", 0), reverse=True)

        logger.info(f"Trend Analyzer: found {len(trending_skills)} trending skills")
        return {
            "trending_skills": trending_skills[:30],
            "trending_by_category": by_category,
        }

    except Exception as e:
        logger.error(f"Trend Analyzer error: {e}")
        return {
            "trending_skills": [],
            "trending_by_category": {},
            "errors": [f"Trend Analyzer failed: {str(e)}"],
        }


async def _get_recent_trending(db: AsyncSession, days: int = 30, limit: int = 20) -> list[dict]:
    """Get skills that appear most in job postings from the last N days."""
    try:
        result = await db.execute(
            text("""
                SELECT s.name as skill, COUNT(jse.id) as recent_count
                FROM job_skill_edges jse
                JOIN job_postings jp ON jp.id = jse.job_posting_id
                JOIN skills s ON s.id = jse.skill_id
                WHERE jp.scraped_at >= NOW() - INTERVAL ':days days'
                GROUP BY s.name
                ORDER BY recent_count DESC
                LIMIT :limit
            """),
            {"days": days, "limit": limit},
        )
        return [{"skill": row[0], "recent_count": row[1]} for row in result.fetchall()]
    except Exception:
        return []


def _compute_trend_score(skill: Skill) -> float:
    """Simple trend score — can be made more sophisticated later."""
    base = min(skill.mention_count / 10.0, 10.0)
    return round(base, 2)
