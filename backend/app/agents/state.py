"""
Shared state schema for the LangGraph intelligence agent.

Each node reads from and writes to this TypedDict.
LangGraph passes state between nodes automatically.
"""
from typing import Optional, TypedDict, Annotated
import operator


class AgentState(TypedDict):
    # Input: resume data (populated before agent runs)
    resume_skills: list[str]
    resume_years_experience: Optional[int]
    resume_current_role: Optional[str]
    resume_text: str

    # Node 1 output: Trend Analyzer
    trending_skills: list[dict]        # [{skill, mention_count, trend_score}]
    trending_by_category: dict         # {category: [skills]}

    # Node 2 output: Gap Detector
    skill_gaps: list[dict]             # [{skill, gap_severity, why_it_matters}]
    skills_you_have: list[str]         # resume skills that are trending (strengths)
    skills_to_add: list[str]           # top missing skills to prioritize

    # Node 3 output: Company Matcher
    matched_companies: list[dict]      # [{company, matched_skills, fit_score, why}]
    similar_jobs: list[dict]           # semantically similar open roles

    # Node 4 output: Upskill Advisor
    recommendations: list[dict]        # [{skill, priority, resources, estimated_weeks}]
    summary: str                       # Final narrative summary for the user

    # Metadata
    session_id: str
    errors: Annotated[list[str], operator.add]  # accumulated errors from any node
