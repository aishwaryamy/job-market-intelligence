"""
Skill extractor — uses Claude to pull structured data from raw job posting text.

For each job posting we extract:
  - skills (list of normalized skill names)
  - role_level (junior / mid / senior / staff / principal)
  - role_category (ml_engineer, backend, frontend, devops, data_scientist, etc.)
  - salary range (if present)
  - remote (bool)

We batch multiple postings per API call to reduce cost and latency.
"""
import json
import logging
from typing import Optional
import anthropic
from tenacity import retry, stop_after_attempt, wait_exponential
from app.config import settings

logger = logging.getLogger(__name__)

client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

EXTRACTION_SYSTEM_PROMPT = """You are a precise job posting parser. Extract structured data from job posting text.

Return ONLY valid JSON. No explanation, no markdown, no backticks. Just the JSON object.

For skills, normalize to lowercase standard names:
- "Python 3.x" → "python"
- "PostgreSQL" → "postgresql" 
- "React.js" → "react"
- "Machine Learning" → "machine learning"
- "LLMs" → "llms"
- "LangChain" → "langchain"
- "REST API" → "rest api"
"""

EXTRACTION_USER_TEMPLATE = """Extract structured data from this job posting.

Return this exact JSON structure:
{{
  "skills": ["skill1", "skill2", ...],
  "role_level": "junior|mid|senior|staff|principal|unknown",
  "role_category": "ml_engineer|backend|frontend|fullstack|devops|data_scientist|data_engineer|researcher|product_manager|other",
  "salary_min": null_or_integer_in_usd,
  "salary_max": null_or_integer_in_usd,
  "remote": true_or_false_or_null
}}

Job posting:
---
{text}
---"""


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=30))
async def extract_skills_from_text(raw_text: str) -> dict:
    """
    Extract structured skills and metadata from a single job posting.
    Returns dict with keys: skills, role_level, role_category, salary_min, salary_max, remote
    """
    # Truncate very long postings — we don't need more than 3000 chars for extraction
    text = raw_text[:3000] if len(raw_text) > 3000 else raw_text

    try:
        # Using sync client in async context — wrap with asyncio.to_thread in production
        # For simplicity here we use the sync client
        message = client.messages.create(
            model="claude-haiku-4-5-20251001",  # Haiku is fast + cheap for extraction
            max_tokens=500,
            system=EXTRACTION_SYSTEM_PROMPT,
            messages=[
                {"role": "user", "content": EXTRACTION_USER_TEMPLATE.format(text=text)}
            ],
        )

        content = message.content[0].text.strip()

        # Strip markdown code fences if present
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        content = content.strip()

        result = json.loads(content)

        # Normalize skills list
        skills = [s.lower().strip() for s in result.get("skills", []) if s and len(s) > 1]
        result["skills"] = skills

        return result

    except json.JSONDecodeError as e:
        logger.error(f"JSON parse error in skill extraction: {e}")
        return {"skills": [], "role_level": "unknown", "role_category": "other",
                "salary_min": None, "salary_max": None, "remote": None}
    except Exception as e:
        logger.error(f"Skill extraction error: {e}")
        raise


async def extract_skills_batch(postings: list[dict], delay: float = 0.3) -> list[dict]:
    """
    Process a batch of job postings, adding extracted fields to each dict.
    Adds: extracted_skills, role_level, role_category, salary_min, salary_max, remote
    """
    import asyncio
    results = []
    for i, posting in enumerate(postings):
        try:
            extracted = await extract_skills_from_text(posting.get("raw_text", ""))
            posting["extracted_skills"] = extracted.get("skills", [])
            posting["extracted_role_level"] = extracted.get("role_level", "unknown")
            posting["role_category"] = extracted.get("role_category", "other")
            posting["salary_min"] = extracted.get("salary_min")
            posting["salary_max"] = extracted.get("salary_max")
            if posting.get("remote") is None:
                posting["remote"] = extracted.get("remote")
            results.append(posting)

            if i % 10 == 0 and i > 0:
                logger.info(f"Extracted skills from {i}/{len(postings)} postings")

            await asyncio.sleep(delay)

        except Exception as e:
            logger.error(f"Failed to extract skills for posting {i}: {e}")
            posting["extracted_skills"] = []
            results.append(posting)

    return results


async def extract_skills_from_resume(resume_text: str) -> dict:
    """
    Extract structured data from a resume PDF text.
    Returns: skills, years_experience, current_role, education
    """
    prompt = f"""Extract structured data from this resume.

Return ONLY valid JSON:
{{
  "skills": ["skill1", "skill2", ...],
  "years_experience": integer_or_null,
  "current_role": "string_or_null",
  "education": ["degree1", "degree2"],
  "target_roles": ["role1", "role2"]
}}

Resume:
---
{resume_text[:4000]}
---"""

    try:
        message = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=600,
            system="You are a resume parser. Return ONLY valid JSON. No markdown, no explanation.",
            messages=[{"role": "user", "content": prompt}],
        )
        content = message.content[0].text.strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        result = json.loads(content.strip())
        result["skills"] = [s.lower().strip() for s in result.get("skills", []) if s]
        return result
    except Exception as e:
        logger.error(f"Resume extraction error: {e}")
        return {"skills": [], "years_experience": None, "current_role": None,
                "education": [], "target_roles": []}
