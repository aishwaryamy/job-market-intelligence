from typing import Optional
from pydantic import BaseModel


class AnalysisRequest(BaseModel):
    session_id: str
    resume_text: str


class SkillGap(BaseModel):
    skill: str
    gap_severity: str
    why_it_matters: str
    market_mentions: int
    related_to_your_stack: bool


class CompanyMatch(BaseModel):
    company: str
    matched_skills: int
    fit_score: float
    why: str


class Recommendation(BaseModel):
    skill: str
    priority: str
    why: str
    resources: list[str]
    estimated_weeks: int


class AnalysisResponse(BaseModel):
    session_id: str
    summary: str
    trending_skills: list[dict]
    skills_you_have: list[str]
    skill_gaps: list[SkillGap]
    skills_to_add: list[str]
    matched_companies: list[CompanyMatch]
    similar_jobs: list[dict]
    recommendations: list[Recommendation]
    errors: list[str]


class IngestStatusResponse(BaseModel):
    total_jobs: int
    total_skills: int
    total_companies: int


class TrendingSkillsResponse(BaseModel):
    skills: list[dict]
    by_category: dict
