"""
Node 4: Upskill Advisor

The final node — synthesizes all previous node outputs and uses Claude
to generate a personalized upskilling plan and narrative summary.
This is what the user actually reads in the dashboard.
"""
import json
import logging
import anthropic
from app.agents.state import AgentState
from app.config import settings

logger = logging.getLogger(__name__)
claude = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

# Curated learning resources per skill category — expandable
RESOURCE_HINTS = {
    "python": ["Real Python (realpython.com)", "Python docs", "FastAPI docs"],
    "langchain": ["LangChain docs", "LangChain cookbook", "GitHub examples"],
    "langgraph": ["LangGraph docs", "LangChain blog tutorials"],
    "react": ["React docs (react.dev)", "Josh W Comeau blog", "Epic React"],
    "postgresql": ["PostgreSQL docs", "PgExercises.com", "Use The Index, Luke"],
    "docker": ["Docker official docs", "Play with Docker", "Bret Fisher's course"],
    "kubernetes": ["Kubernetes.io docs", "KodeKloud", "CKAD exercises"],
    "machine learning": ["fast.ai", "Andrej Karpathy's Zero to Hero", "scikit-learn docs"],
    "llms": ["Andrej Karpathy's Zero to Hero", "Hugging Face course", "LLM360 papers"],
    "rag": ["LangChain RAG tutorial", "LlamaIndex docs", "Building RAG apps guide"],
    "aws": ["AWS Skill Builder", "Adrian Cantrill's courses", "A Cloud Guru"],
    "typescript": ["TypeScript handbook", "Matt Pocock's Total TypeScript", "Execute Program"],
    "rust": ["The Rust Book (doc.rust-lang.org)", "Rustlings exercises", "Jon Gjengset YouTube"],
}


async def upskill_advisor_node(state: AgentState, db) -> dict:
    """
    Generate personalized upskilling recommendations and a summary.
    Updates: recommendations, summary
    """
    logger.info("Running Upskill Advisor node")

    skill_gaps = state.get("skill_gaps", [])
    skills_to_add = state.get("skills_to_add", [])
    resume_skills = state.get("resume_skills", [])
    matched_companies = state.get("matched_companies", [])
    trending_skills = state.get("trending_skills", [])

    # Build recommendations for top priority skills
    recommendations = []
    priority_gaps = [g for g in skill_gaps if g["gap_severity"] == "high"][:5]
    medium_gaps = [g for g in skill_gaps if g["gap_severity"] == "medium"][:3]
    all_priority = priority_gaps + medium_gaps

    for gap in all_priority:
        skill = gap["skill"]
        resources = _get_resources(skill)
        est_weeks = _estimate_weeks(skill, resume_skills)
        recommendations.append({
            "skill": skill,
            "priority": gap["gap_severity"],
            "why": gap["why_it_matters"],
            "resources": resources,
            "estimated_weeks": est_weeks,
            "related_to_stack": gap.get("related_to_your_stack", False),
        })

    # Generate narrative summary with Claude
    summary = await _generate_summary(state, recommendations)

    logger.info(f"Upskill Advisor: {len(recommendations)} recommendations generated")
    return {
        "recommendations": recommendations,
        "summary": summary,
    }


def _get_resources(skill: str) -> list[str]:
    """Return curated resources for a skill, falling back to generic suggestions."""
    # Check exact match first
    if skill in RESOURCE_HINTS:
        return RESOURCE_HINTS[skill][:3]
    # Check partial match
    for key, resources in RESOURCE_HINTS.items():
        if key in skill or skill in key:
            return resources[:3]
    # Generic fallback
    return [
        f"Official {skill} documentation",
        f"Search '{skill} tutorial 2025' on YouTube",
        f"Search '{skill}' on roadmap.sh",
    ]


def _estimate_weeks(skill: str, existing_skills: list[str]) -> int:
    """Rough estimate of weeks to learn a skill given existing background."""
    # Skills that build on common foundations
    fast_if_you_know = {
        "langgraph": ["langchain", "python"],
        "fastapi": ["python", "rest api"],
        "typescript": ["javascript", "react"],
        "pytest": ["python"],
        "docker": ["linux", "bash"],
        "pgvector": ["postgresql", "python"],
        "rag": ["langchain", "python", "llms"],
    }
    prereqs = fast_if_you_know.get(skill, [])
    has_prereqs = any(p in existing_skills for p in prereqs)

    # Base estimates
    complex_skills = {"kubernetes", "rust", "machine learning", "distributed systems", "system design"}
    simple_skills = {"pytest", "git", "docker", "rest api", "sql"}

    if skill in complex_skills:
        return 4 if has_prereqs else 8
    elif skill in simple_skills:
        return 1 if has_prereqs else 2
    else:
        return 2 if has_prereqs else 4


async def _generate_summary(state: AgentState, recommendations: list[dict]) -> str:
    """Use Claude to write a personalized narrative summary of the full analysis."""
    current_role = state.get("resume_current_role", "Software Engineer")
    strengths = state.get("skills_you_have", [])[:8]
    top_companies = [c["company"] for c in state.get("matched_companies", [])[:5]]
    top_recs = [r["skill"] for r in recommendations[:4]]
    trending_top = [t["skill"] for t in state.get("trending_skills", [])[:10]]

    prompt = f"""Write a personalized 3-paragraph career intelligence summary for a {current_role}.

Data:
- Their strongest market-ready skills: {", ".join(strengths)}
- Top trending skills in the current market: {", ".join(trending_top[:8])}
- Their highest-priority skills to learn: {", ".join(top_recs)}
- Best-fit companies based on their stack: {", ".join(top_companies)}

Paragraph 1: Their current market position — what they're already strong in and why that's valuable right now.
Paragraph 2: The key gaps and what the market is signaling — be specific about what's trending and why these gaps matter.
Paragraph 3: A concrete action plan — which 2-3 skills to prioritize first, and why that order makes sense given their background.

Be direct, specific, and encouraging. Use "you" language. No bullet points — prose only. 3 paragraphs, ~200 words total."""

    try:
        msg = claude.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=400,
            messages=[{"role": "user", "content": prompt}],
        )
        return msg.content[0].text.strip()
    except Exception as e:
        logger.error(f"Summary generation error: {e}")
        return (
            f"Based on your background as a {current_role}, you have strong foundations in "
            f"{', '.join(strengths[:3]) if strengths else 'your current stack'}. "
            f"The market is actively seeking {', '.join(trending_top[:3])}. "
            f"Focus on {', '.join(top_recs[:2]) if top_recs else 'closing the identified skill gaps'} "
            f"to increase your market value and match with companies like {', '.join(top_companies[:3]) if top_companies else 'leading tech companies'}."
        )
