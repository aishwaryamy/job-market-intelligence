"""
Database models — jobs, skills, companies, and the knowledge graph edges between them.
The pgvector column on JobPosting stores OpenAI-compatible embeddings for semantic search.
"""
from datetime import datetime
from typing import Optional, List
from sqlalchemy import (
    String, Text, DateTime, ForeignKey, Integer, Float, Boolean, JSON
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from pgvector.sqlalchemy import Vector
from app.db.database import Base


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    domain: Mapped[Optional[str]] = mapped_column(String(255))
    description: Mapped[Optional[str]] = mapped_column(Text)
    tech_stack: Mapped[Optional[dict]] = mapped_column(JSON)  # {skill: frequency}
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    job_postings: Mapped[List["JobPosting"]] = relationship(back_populates="company")


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    category: Mapped[Optional[str]] = mapped_column(String(100))  # e.g. "language", "framework", "tool", "concept"
    mention_count: Mapped[int] = mapped_column(Integer, default=0)
    trend_score: Mapped[float] = mapped_column(Float, default=0.0)  # updated periodically
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class JobPosting(Base):
    __tablename__ = "job_postings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    company_id: Mapped[Optional[int]] = mapped_column(ForeignKey("companies.id"))
    source: Mapped[str] = mapped_column(String(100))  # "hn", "greenhouse", "lever", "blog"
    source_url: Mapped[Optional[str]] = mapped_column(String(1000))
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_skills: Mapped[Optional[dict]] = mapped_column(JSON)  # list of skill names
    extracted_role_level: Mapped[Optional[str]] = mapped_column(String(100))  # "junior", "mid", "senior", "staff"
    salary_min: Mapped[Optional[int]] = mapped_column(Integer)
    salary_max: Mapped[Optional[int]] = mapped_column(Integer)
    location: Mapped[Optional[str]] = mapped_column(String(255))
    remote: Mapped[Optional[bool]] = mapped_column(Boolean)
    embedding: Mapped[Optional[List[float]]] = mapped_column(Vector(1536))  # text-embedding-3-small dim
    posted_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    processed: Mapped[bool] = mapped_column(Boolean, default=False)

    company: Mapped[Optional["Company"]] = relationship(back_populates="job_postings")
    skill_edges: Mapped[List["JobSkillEdge"]] = relationship(back_populates="job_posting")


class JobSkillEdge(Base):
    """Knowledge graph edge: JobPosting → Skill with a weight (how prominently mentioned)."""
    __tablename__ = "job_skill_edges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_posting_id: Mapped[int] = mapped_column(ForeignKey("job_postings.id"), nullable=False)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id"), nullable=False)
    weight: Mapped[float] = mapped_column(Float, default=1.0)  # 1 = mentioned, 2 = required, 3 = core

    job_posting: Mapped["JobPosting"] = relationship(back_populates="skill_edges")
    skill: Mapped["Skill"] = relationship()


class CompanySkillEdge(Base):
    """Aggregated: Company → Skill with frequency across all their postings."""
    __tablename__ = "company_skill_edges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), nullable=False)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id"), nullable=False)
    frequency: Mapped[int] = mapped_column(Integer, default=1)

    company: Mapped["Company"] = relationship()
    skill: Mapped["Skill"] = relationship()


class ResumeAnalysis(Base):
    """Stores uploaded resume analyses so users don't re-upload every time."""
    __tablename__ = "resume_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[str] = mapped_column(String(100), index=True)
    raw_text: Mapped[str] = mapped_column(Text)
    extracted_skills: Mapped[Optional[dict]] = mapped_column(JSON)
    years_experience: Mapped[Optional[int]] = mapped_column(Integer)
    current_role: Mapped[Optional[str]] = mapped_column(String(255))
    target_roles: Mapped[Optional[dict]] = mapped_column(JSON)
    analysis_result: Mapped[Optional[dict]] = mapped_column(JSON)  # cached agent output
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
