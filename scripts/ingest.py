#!/usr/bin/env python3
"""
Standalone ingestion script — run this to seed your database.

Usage:
    cd backend
    python -m scripts.ingest

This scrapes HN + company boards, extracts skills with Claude,
stores everything in pgvector + knowledge graph tables.
Takes ~5-15 minutes on first run depending on number of companies.
"""
import asyncio
import logging
import sys
import os

# Add backend to path when running from project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
load_dotenv()

from app.db.database import init_db, AsyncSessionLocal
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
    get_unprocessed_jobs,
    mark_job_processed,
    get_db_stats,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def main():
    logger.info("=== Job Market Intelligence — Ingestion Pipeline ===")

    # Initialize DB tables
    await init_db()
    logger.info("Database initialized")

    async with AsyncSessionLocal() as db:
        # ── Step 1: Scrape ──────────────────────────────────────────────
        logger.info("\n[1/4] Scraping data sources...")
        hn_jobs = await scrape_hn_who_is_hiring(max_comments=150)
        logger.info(f"  HN: {len(hn_jobs)} postings")

        company_jobs = await scrape_all_companies(delay=1.5)
        logger.info(f"  Company boards: {len(company_jobs)} postings")

        all_jobs = hn_jobs + company_jobs
        logger.info(f"  Total: {len(all_jobs)} postings")

        if not all_jobs:
            logger.warning("No jobs scraped — check network connectivity")
            return

        # ── Step 2: Extract skills ──────────────────────────────────────
        logger.info("\n[2/4] Extracting skills with Claude (this takes a few minutes)...")
        all_jobs = await extract_skills_batch(all_jobs, delay=0.4)
        logger.info(f"  Skill extraction complete")

        # ── Step 3: Store in DB ─────────────────────────────────────────
        logger.info("\n[3/4] Storing in database + building knowledge graph...")
        stored = 0
        for job_data in all_jobs:
            try:
                company_name = job_data.get("company_name", "Unknown")
                company = await get_or_create_company(db, name=company_name)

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

                for skill_name in job_data.get("extracted_skills", []):
                    if not skill_name or len(skill_name) < 2:
                        continue
                    skill = await get_or_create_skill(db, name=skill_name)
                    await increment_skill_mention(db, skill.id)
                    await add_job_skill_edge(db, job.id, skill.id)
                    await upsert_company_skill(db, company.id, skill.id)

                stored += 1
            except Exception as e:
                logger.error(f"Failed to store job: {e}")
                continue

        await db.commit()
        logger.info(f"  Stored {stored} job postings with skill edges")

        # ── Step 4: Generate embeddings ─────────────────────────────────
        logger.info("\n[4/4] Generating embeddings for semantic search...")
        unprocessed = await get_unprocessed_jobs(db, limit=1000)
        if unprocessed:
            texts = [j.raw_text[:1500] for j in unprocessed]
            embeddings = generate_embeddings_batch(texts)
            for job, emb in zip(unprocessed, embeddings):
                skills = (job.extracted_skills or {}).get("skills", [])
                await mark_job_processed(db, job.id, skills, emb)
            await db.commit()
            logger.info(f"  Embedded {len(unprocessed)} postings")
        else:
            logger.info("  No new postings to embed")

        # ── Stats ───────────────────────────────────────────────────────
        stats = await get_db_stats(db)
        logger.info(f"\n=== Ingestion Complete ===")
        logger.info(f"  Jobs indexed:     {stats['total_jobs']}")
        logger.info(f"  Skills extracted: {stats['total_skills']}")
        logger.info(f"  Companies tracked:{stats['total_companies']}")
        logger.info("\nYou're ready! Start the API: uvicorn main:app --reload")


if __name__ == "__main__":
    asyncio.run(main())
