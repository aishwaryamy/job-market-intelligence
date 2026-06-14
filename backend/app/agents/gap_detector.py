"""
Node 2: Gap Detector

Compares the user's resume skills against market trending skills
to surface gaps and strengths. Uses Claude to add context about
*why* a gap matters and what level of urgency it carries.
"""
import json
import logging
import anthropic
from app.agents.state import AgentState
from app.config import settings

logger = logging.getLogger(__name__)
claude = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)


async def gap_detector_node(state: AgentState, db) -> dict:
    """
    Compare resume skills against trending market skills.
    Updates: skill_gaps, skills_you_have, skills_to_add
    """
    logger.info("Running Gap Detector node")

    resume_skills = set(state.get("resume_skills", []))
    trending_skills = state.get("trending_skills", [])

    if not trending_skills:
        return {
            "skill_gaps": [],
            "skills_you_have": list(resume_skills),
            "skills_to_add": [],
            "errors": ["No trending skills available to compare against"],
        }

    trending_names = {item["skill"] for item in trending_skills}

    # Split resume skills into strengths vs gaps
    strengths = [s for s in resume_skills if s in trending_names]
    gaps_raw = [
        item for item in trending_skills[:25]
        if item["skill"] not in resume_skills
    ]

    # Use Claude to contextualize the gaps
    gaps_context = await _contextualize_gaps(
        resume_skills=list(resume_skills),
        current_role=state.get("resume_current_role"),
        gaps=[g["skill"] for g in gaps_raw[:15]],
        strengths=strengths,
    )

    # Build final gap list with Claude's context merged in
    skill_gaps = []
    for gap_item in gaps_raw[:15]:
        skill = gap_item["skill"]
        context = gaps_context.get(skill, {})
        skill_gaps.append({
            "skill": skill,
            "market_mentions": gap_item.get("mention_count", 0),
            "gap_severity": context.get("severity", "medium"),  # high/medium/low
            "why_it_matters": context.get("why", f"{skill} appears frequently in job postings"),
            "related_to_your_stack": context.get("related", False),
        })

    # Sort: high severity + related to your stack first
    skill_gaps.sort(
        key=lambda x: (
            {"high": 3, "medium": 2, "low": 1}.get(x["gap_severity"], 1),
            1 if x["related_to_your_stack"] else 0,
        ),
        reverse=True,
    )

    skills_to_add = [g["skill"] for g in skill_gaps if g["gap_severity"] == "high"][:5]

    logger.info(f"Gap Detector: {len(skill_gaps)} gaps, {len(strengths)} strengths")
    return {
        "skill_gaps": skill_gaps,
        "skills_you_have": strengths,
        "skills_to_add": skills_to_add,
    }


async def _contextualize_gaps(
    resume_skills: list[str],
    current_role: str | None,
    gaps: list[str],
    strengths: list[str],
) -> dict[str, dict]:
    """Use Claude to explain why each gap matters in context of the user's background."""
    if not gaps:
        return {}

    prompt = f"""You are a career advisor analyzing skill gaps for a software engineer.

Current role: {current_role or "Software Engineer"}
Existing skills: {", ".join(resume_skills[:20])}
Strong market-trending skills they already have: {", ".join(strengths[:10])}

Market gaps (skills trending in job postings they don't have):
{", ".join(gaps)}

For each gap skill, return a JSON object:
{{
  "SKILL_NAME": {{
    "severity": "high|medium|low",
    "why": "1-2 sentence explanation of why this matters for their career path",
    "related": true_if_it_builds_on_their_existing_skills
  }}
}}

Be specific to their background. Return ONLY valid JSON."""

    try:
        msg = claude.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1000,
            messages=[{"role": "user", "content": prompt}],
        )
        content = msg.content[0].text.strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        return json.loads(content.strip())
    except Exception as e:
        logger.error(f"Gap contextualization error: {e}")
        # Return basic context without Claude's insight
        return {g: {"severity": "medium", "why": f"{g} is trending in the market", "related": False} for g in gaps}
