"""
Scrapers for Greenhouse and Lever job boards.

Both platforms expose public JSON APIs for published jobs — no auth needed.
Greenhouse: https://boards-api.greenhouse.io/v1/boards/{company}/jobs
Lever:      https://api.lever.co/v0/postings/{company}?mode=json
"""
import asyncio
import logging
from typing import Optional
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

# Companies to scrape — add more as you build up your dataset
# Format: (company_name_display, greenhouse_board_token_or_None, lever_slug_or_None)
TARGET_COMPANIES = [
    ("Anthropic", "anthropic", None),
    ("Stripe", "stripe", None),
    ("Notion", "notion", None),
    ("Linear", None, "linear"),
    ("Vercel", None, "vercel"),
    ("PlanetScale", None, "planetscale"),
    ("Supabase", None, "supabase"),
    ("Render", None, "render"),
    ("Retool", "retool", None),
    ("Figma", "figma", None),
    ("Hugging Face", None, "huggingface"),
    ("Cohere", None, "cohere"),
    ("Mistral AI", None, "mistral"),
    ("OpenAI", "openai", None),
    ("Scale AI", "scaleai", None),
    ("Weights & Biases", None, "wandb"),
    ("Modal", None, "modal-labs"),
    ("Replicate", None, "replicate"),
]


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8))
async def fetch_greenhouse_jobs(client: httpx.AsyncClient, board_token: str, company_name: str) -> list[dict]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs"
    try:
        resp = await client.get(url, timeout=15.0, params={"content": "true"})
        if resp.status_code == 404:
            logger.warning(f"Greenhouse board not found for {company_name} ({board_token})")
            return []
        resp.raise_for_status()
        data = resp.json()
        jobs = []
        for job in data.get("jobs", []):
            content = job.get("content", "")
            # Strip HTML from content
            content = _strip_html(content)
            jobs.append({
                "title": job.get("title", ""),
                "raw_text": f"{job.get('title', '')}\n\n{content}",
                "source": "greenhouse",
                "source_url": job.get("absolute_url", ""),
                "company_name": company_name,
                "location": job.get("location", {}).get("name"),
            })
        logger.info(f"Greenhouse: {company_name} → {len(jobs)} jobs")
        return jobs
    except httpx.HTTPStatusError as e:
        logger.error(f"Greenhouse HTTP error for {company_name}: {e}")
        return []
    except Exception as e:
        logger.error(f"Greenhouse error for {company_name}: {e}")
        return []


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8))
async def fetch_lever_jobs(client: httpx.AsyncClient, slug: str, company_name: str) -> list[dict]:
    url = f"https://api.lever.co/v0/postings/{slug}"
    try:
        resp = await client.get(url, timeout=15.0, params={"mode": "json"})
        if resp.status_code == 404:
            logger.warning(f"Lever posting not found for {company_name} ({slug})")
            return []
        resp.raise_for_status()
        postings = resp.json()
        jobs = []
        for posting in postings:
            # Lever returns structured lists: description, lists (sections), additional
            text_parts = [posting.get("text", ""), posting.get("descriptionPlain", "")]
            for lst in posting.get("lists", []):
                text_parts.append(lst.get("text", ""))
                for item in lst.get("content", "").split("<li>"):
                    text_parts.append(_strip_html(item))
            text_parts.append(_strip_html(posting.get("additional", "")))
            raw_text = "\n\n".join(t for t in text_parts if t.strip())

            jobs.append({
                "title": posting.get("text", ""),
                "raw_text": raw_text,
                "source": "lever",
                "source_url": posting.get("hostedUrl", ""),
                "company_name": company_name,
                "location": posting.get("categories", {}).get("location"),
                "remote": "remote" in (posting.get("categories", {}).get("commitment", "")).lower(),
            })
        logger.info(f"Lever: {company_name} → {len(jobs)} jobs")
        return jobs
    except Exception as e:
        logger.error(f"Lever error for {company_name}: {e}")
        return []


async def scrape_all_companies(delay: float = 1.5) -> list[dict]:
    """
    Scrape all companies from TARGET_COMPANIES list.
    Returns combined list of job dicts ready for DB insertion.
    """
    results = []
    async with httpx.AsyncClient(
        headers={"User-Agent": "JobMarketIntelligenceBot/1.0 (research project)"},
        follow_redirects=True,
    ) as client:
        for company_name, greenhouse_token, lever_slug in TARGET_COMPANIES:
            if greenhouse_token:
                jobs = await fetch_greenhouse_jobs(client, greenhouse_token, company_name)
                results.extend(jobs)
                await asyncio.sleep(delay)

            if lever_slug:
                jobs = await fetch_lever_jobs(client, lever_slug, company_name)
                results.extend(jobs)
                await asyncio.sleep(delay)

    logger.info(f"Total jobs scraped from company boards: {len(results)}")
    return results


def _strip_html(html: str) -> str:
    """Fast HTML stripper using Python stdlib."""
    from html.parser import HTMLParser
    import html as html_module

    class Stripper(HTMLParser):
        def __init__(self):
            super().__init__()
            self.parts = []

        def handle_data(self, data):
            self.parts.append(data)

    s = Stripper()
    s.feed(html)
    return html_module.unescape(" ".join(s.parts)).strip()
