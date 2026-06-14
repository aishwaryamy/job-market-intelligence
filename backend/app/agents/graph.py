"""
LangGraph orchestrator — wires all 4 agent nodes into a compiled graph.

Flow:
  trend_analyzer → gap_detector → company_matcher → upskill_advisor → END

Each node is an async function that receives state + db session.
We wrap them to inject the db session from FastAPI's dependency system.
"""
import logging
from typing import Any
from langgraph.graph import StateGraph, END
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.state import AgentState
from app.agents.trend_analyzer import trend_analyzer_node
from app.agents.gap_detector import gap_detector_node
from app.agents.company_matcher import company_matcher_node
from app.agents.upskill_advisor import upskill_advisor_node

logger = logging.getLogger(__name__)


def build_graph(db: AsyncSession):
    """
    Build and compile the LangGraph agent graph with a db session injected.
    Returns a compiled graph ready to invoke.
    """

    # Wrap each node to inject the db session
    async def run_trend_analyzer(state: AgentState) -> dict:
        return await trend_analyzer_node(state, db)

    async def run_gap_detector(state: AgentState) -> dict:
        return await gap_detector_node(state, db)

    async def run_company_matcher(state: AgentState) -> dict:
        return await company_matcher_node(state, db)

    async def run_upskill_advisor(state: AgentState) -> dict:
        return await upskill_advisor_node(state, db)

    # Build the graph
    graph = StateGraph(AgentState)

    graph.add_node("trend_analyzer", run_trend_analyzer)
    graph.add_node("gap_detector", run_gap_detector)
    graph.add_node("company_matcher", run_company_matcher)
    graph.add_node("upskill_advisor", run_upskill_advisor)

    # Linear flow: each node feeds the next
    graph.set_entry_point("trend_analyzer")
    graph.add_edge("trend_analyzer", "gap_detector")
    graph.add_edge("gap_detector", "company_matcher")
    graph.add_edge("company_matcher", "upskill_advisor")
    graph.add_edge("upskill_advisor", END)

    return graph.compile()


async def run_analysis(
    db: AsyncSession,
    resume_skills: list[str],
    resume_text: str,
    resume_years_experience: int | None = None,
    resume_current_role: str | None = None,
    session_id: str = "default",
) -> AgentState:
    """
    Main entry point — runs the full agent pipeline for a given resume.
    Returns the final AgentState with all 4 nodes' outputs.
    """
    logger.info(f"Starting analysis for session: {session_id}")

    initial_state: AgentState = {
        "resume_skills": resume_skills,
        "resume_text": resume_text,
        "resume_years_experience": resume_years_experience,
        "resume_current_role": resume_current_role,
        "session_id": session_id,
        # Initialize outputs as empty — nodes will fill them in
        "trending_skills": [],
        "trending_by_category": {},
        "skill_gaps": [],
        "skills_you_have": [],
        "skills_to_add": [],
        "matched_companies": [],
        "similar_jobs": [],
        "recommendations": [],
        "summary": "",
        "errors": [],
    }

    graph = build_graph(db)

    try:
        final_state = await graph.ainvoke(initial_state)
        logger.info(f"Analysis complete for session: {session_id}")
        return final_state
    except Exception as e:
        logger.error(f"Agent graph error: {e}")
        initial_state["errors"].append(f"Agent pipeline failed: {str(e)}")
        return initial_state
