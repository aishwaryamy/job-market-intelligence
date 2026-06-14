"""
Scraper for Hacker News "Who is Hiring?" monthly threads.

HN exposes a public Firebase API — no auth needed, no rate limit issues.
We fetch the top-level Ask HN thread and then each comment (which is one job posting).
"""
import asyncio
import logging
from datetime import datetime
from typing import Optional
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

HN_API = "https://hacker-news.firebaseio.com/v0"
SEARCH_API = "https://hn.algolia.com/api/v1/search"


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
async def fetch_json(client: httpx.AsyncClient, url: str) -> dict:
    resp = await client.get(url, timeout=15.0)
    resp.raise_for_status()
    return resp.json()


async def find_latest_who_is_hiring_id(client: httpx.AsyncClient) -> Optional[int]:
    """Use Algolia HN search to find the latest 'Ask HN: Who is hiring?' thread."""
    resp = await client.get(
        SEARCH_API,
        params={
            "query": "Ask HN: Who is hiring?",
            "tags": "ask_hn",
            "hitsPerPage": 5,
        },
        timeout=10.0,
    )
    resp.raise_for_status()
    data = resp.json()
    hits = data.get("hits", [])
    if not hits:
        return None
    # Algolia returns newest first
    return int(hits[0]["objectID"])


async def scrape_hn_who_is_hiring(max_comments: int = 200) -> list[dict]:
    """
    Fetch the latest HN Who's Hiring thread and return a list of job dicts.
    Each dict has: title, raw_text, source, source_url, posted_at
    """
    results = []

    async with httpx.AsyncClient(
        headers={"User-Agent": "JobMarketIntelligenceBot/1.0 (research project)"}
    ) as client:
        # Step 1: Find the thread ID
        thread_id = await find_latest_who_is_hiring_id(client)
        if not thread_id:
            logger.warning("Could not find HN Who is Hiring thread")
            return results

        logger.info(f"Found HN thread: {thread_id}")

        # Step 2: Fetch thread metadata
        thread = await fetch_json(client, f"{HN_API}/item/{thread_id}.json")
        comment_ids = thread.get("kids", [])[:max_comments]

        logger.info(f"Fetching {len(comment_ids)} comments...")

        # Step 3: Fetch each comment concurrently (batches of 20)
        for i in range(0, len(comment_ids), 20):
            batch = comment_ids[i : i + 20]
            tasks = [fetch_json(client, f"{HN_API}/item/{cid}.json") for cid in batch]
            comments = await asyncio.gather(*tasks, return_exceptions=True)

            for comment in comments:
                if isinstance(comment, Exception) or not comment:
                    continue
                if comment.get("deleted") or comment.get("dead"):
                    continue
                text = comment.get("text", "")
                if not text or len(text) < 50:
                    continue

                # Clean HTML entities from HN's text
                text = _clean_hn_html(text)
                posted_at = datetime.fromtimestamp(comment.get("time", 0)) if comment.get("time") else None

                results.append({
                    "title": _extract_title_from_hn_comment(text),
                    "raw_text": text,
                    "source": "hn",
                    "source_url": f"https://news.ycombinator.com/item?id={comment.get('id')}",
                    "posted_at": posted_at,
                })

            await asyncio.sleep(0.2)  # be polite to HN API

        logger.info(f"Scraped {len(results)} HN job postings")
    return results


def _clean_hn_html(text: str) -> str:
    """HN stores text as HTML — strip tags and decode entities."""
    from html.parser import HTMLParser
    import html

    class TagStripper(HTMLParser):
        def __init__(self):
            super().__init__()
            self.parts = []

        def handle_data(self, data):
            self.parts.append(data)

        def handle_entityref(self, name):
            self.parts.append(f"&{name};")

    stripper = TagStripper()
    stripper.feed(text)
    raw = "".join(stripper.parts)
    return html.unescape(raw).strip()


def _extract_title_from_hn_comment(text: str) -> str:
    """
    HN job comments usually start with 'Company | Role | Location | ...'
    Extract the first line as the title.
    """
    first_line = text.split("\n")[0].strip()
    return first_line[:300] if first_line else "HN Job Posting"
