"""
Hacker News scraper – uses the free Algolia HN Search API.
Targets:
  - "Who is Hiring?" monthly threads
  - "Freelancer? Seeking Freelancer?" monthly threads
  - General search for freelance project posts
Only returns RECENT posts (last 7 days).
No API key needed.
"""
import hashlib
import logging
import re
import time

from .base import BaseScraper
from config import HN_SEARCH_QUERIES, HN_RESULTS_LIMIT

logger = logging.getLogger("scraper.hackernews")

# Only keep posts from the last 7 days
MAX_AGE_SECONDS = 7 * 24 * 60 * 60

PAY_PATTERN = re.compile(
    r"\$[\d,]+(?:\s*[-–/]\s*\$?[\d,]+)?(?:k)?(?:\s*/\s*(?:hr|hour|mo|month|yr|year|week|project|fixed))?",
    re.IGNORECASE,
)

STRIP_HTML = re.compile(r"<[^>]+>")

# Keywords that suggest someone is HIRING (not seeking work)
HIRING_SIGNALS = re.compile(
    r"seeking freelancer|need\s+(a\s+)?developer|looking\s+for\s+(a\s+)?(developer|freelancer|programmer)|"
    r"hiring|build\s+me|need\s+(someone|help)\s+to\s+build|project\s+available|contract\s+work|"
    r"freelance\s+opportunity|remote\s+project",
    re.IGNORECASE,
)


def _clean_html(text: str) -> str:
    return STRIP_HTML.sub("", text).strip()


class HackerNewsScraper(BaseScraper):
    name = "hackernews"

    async def scrape(self) -> list[dict]:
        all_jobs: list[dict] = []

        # Strategy 1: Search for "Freelancer? Seeking Freelancer?" threads
        freelancer_threads = await self._search_threads("Freelancer? Seeking Freelancer?")
        for thread_id in freelancer_threads[:3]:  # Latest 3 threads
            comments = await self._get_thread_comments(thread_id)
            all_jobs.extend(comments)

        # Strategy 2: Search for "Who is Hiring?" threads
        hiring_threads = await self._search_threads("Ask HN: Who is hiring?")
        for thread_id in hiring_threads[:2]:  # Latest 2 threads
            comments = await self._get_thread_comments(thread_id)
            all_jobs.extend(comments)

        # Strategy 3: General search queries
        for query in HN_SEARCH_QUERIES:
            try:
                results = await self._search_stories(query)
                all_jobs.extend(results)
            except Exception as exc:
                logger.warning(f"HN search '{query}' failed: {exc!r}")

        # Deduplicate
        seen: set[str] = set()
        unique: list[dict] = []
        for j in all_jobs:
            if j["external_id"] not in seen:
                seen.add(j["external_id"])
                unique.append(j)

        logger.info(f"Hacker News: found {len(unique)} results")
        return unique

    async def _search_threads(self, title_query: str) -> list[int]:
        """Search for HN thread IDs matching the title (last 60 days only)."""
        cutoff = int(time.time()) - 60 * 24 * 60 * 60  # 60 days ago
        url = (
            f"https://hn.algolia.com/api/v1/search?query={title_query}"
            f"&tags=story&hitsPerPage=3&numericFilters=created_at_i>{cutoff}"
        )
        data = await self.fetch_json(url)
        if not data:
            return []

        thread_ids = []
        for hit in data.get("hits", []):
            object_id = hit.get("objectID")
            if object_id:
                thread_ids.append(int(object_id))
        return thread_ids

    async def _get_thread_comments(self, thread_id: int) -> list[dict]:
        """Get comments from a specific HN thread and filter for hiring posts."""
        url = f"https://hn.algolia.com/api/v1/items/{thread_id}"
        data = await self.fetch_json(url)
        if not data:
            return []

        results: list[dict] = []
        children = data.get("children", [])

        now = int(time.time())
        for comment in children[:100]:  # Top-level comments only
            # Skip old comments
            created = comment.get("created_at_i", 0)
            if created and (now - created) > MAX_AGE_SECONDS:
                continue

            text = _clean_html(comment.get("text", "") or "")
            if not text or len(text) < 50:
                continue

            # Only keep comments that look like someone hiring
            if not HIRING_SIGNALS.search(text):
                continue

            author = comment.get("author", "")
            comment_id = str(comment.get("id", ""))
            hn_url = f"https://news.ycombinator.com/item?id={comment_id}"

            pay_match = PAY_PATTERN.search(text)
            ext_id = comment_id or hashlib.md5(text[:200].encode()).hexdigest()

            # Extract a title from first line
            first_line = text.split("\n")[0][:200].strip()

            results.append({
                "source": "hackernews",
                "external_id": ext_id,
                "title": first_line or f"HN Freelance Post by {author}",
                "company": author,
                "description": text[:2000],
                "pay": pay_match.group(0) if pay_match else "",
                "job_type": "Freelance",
                "url": hn_url,
                "tags": ["hackernews"],
            })

        return results

    async def _search_stories(self, query: str) -> list[dict]:
        """General search across HN stories and comments (last 7 days)."""
        cutoff = int(time.time()) - MAX_AGE_SECONDS
        url = (
            f"https://hn.algolia.com/api/v1/search?query={query}"
            f"&tags=comment&hitsPerPage={HN_RESULTS_LIMIT}"
            f"&numericFilters=created_at_i>{cutoff}"
        )
        data = await self.fetch_json(url)
        if not data:
            return []

        results: list[dict] = []
        for hit in data.get("hits", []):
            text = _clean_html(hit.get("comment_text", "") or hit.get("story_text", "") or "")
            if not text or len(text) < 50:
                continue

            if not HIRING_SIGNALS.search(text):
                continue

            author = hit.get("author", "")
            object_id = hit.get("objectID", "")
            hn_url = f"https://news.ycombinator.com/item?id={object_id}"
            story_title = hit.get("story_title", "")

            pay_match = PAY_PATTERN.search(text)

            first_line = text.split("\n")[0][:200].strip()
            title = first_line or story_title or f"HN Post by {author}"

            results.append({
                "source": "hackernews",
                "external_id": object_id or hashlib.md5(text[:200].encode()).hexdigest(),
                "title": title,
                "company": author,
                "description": text[:2000],
                "pay": pay_match.group(0) if pay_match else "",
                "job_type": "Freelance",
                "url": hn_url,
                "tags": ["hackernews"],
            })

        return results
