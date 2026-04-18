"""
Web Search scraper – uses Bing (scraper-friendly) to find freelance
project posts. Auto-tags results by URL domain:
  facebook.com → "facebook", instagram.com → "instagram", etc.
"""
import asyncio
import hashlib
import logging
import re
from urllib.parse import urlparse, quote_plus

from bs4 import BeautifulSoup

from .base import BaseScraper
from config import GOOGLE_SEARCH_QUERIES, GOOGLE_RESULTS_PER_QUERY

logger = logging.getLogger("scraper.google")

PAY_PATTERN = re.compile(
    r"\$[\d,]+(?:\s*[-–/]\s*\$?[\d,]+)?(?:\s*/\s*(?:hr|hour|mo|month|yr|year|week|project|fixed))?",
    re.IGNORECASE,
)

DOMAIN_SOURCE_MAP = {
    "facebook.com": "facebook",
    "www.facebook.com": "facebook",
    "m.facebook.com": "facebook",
    "instagram.com": "instagram",
    "www.instagram.com": "instagram",
    "twitter.com": "x_twitter",
    "x.com": "x_twitter",
    "discord.com": "discord",
    "discord.gg": "discord",
}


def _domain_to_source(url: str) -> str:
    try:
        host = urlparse(url).hostname or ""
        for domain, source in DOMAIN_SOURCE_MAP.items():
            if host == domain or host.endswith("." + domain):
                return source
    except Exception:
        pass
    return "google"


RELEVANCE_PATTERN = re.compile(
    r"freelanc|developer.need|need.developer|build.me|hire.developer|"
    r"looking.for.developer|project.budget|app.build|website.build|"
    r"need.website|need.app|gig|contract|remote.work|commission",
    re.IGNORECASE,
)


class GoogleSearchScraper(BaseScraper):
    name = "google"

    async def scrape(self) -> list[dict]:
        all_jobs: list[dict] = []

        for query in GOOGLE_SEARCH_QUERIES:
            try:
                results = await self._search_bing(query)
                # Keep only results that look relevant to freelance projects
                relevant = [
                    r for r in results
                    if RELEVANCE_PATTERN.search(f"{r['title']} {r['description']}")
                ]
                all_jobs.extend(relevant)
                await asyncio.sleep(2)
            except Exception as exc:
                logger.error(f"Search failed for '{query[:50]}': {exc!r}")

        # Deduplicate by URL
        seen: set[str] = set()
        unique: list[dict] = []
        for j in all_jobs:
            key = j.get("url", "")
            if key not in seen:
                seen.add(key)
                unique.append(j)

        logger.info(f"Web Search: found {len(unique)} results across {len(GOOGLE_SEARCH_QUERIES)} queries")
        return unique

    async def _search_bing(self, query: str) -> list[dict]:
        """Bing RSS feed — returns structured XML, no JS rendering needed."""
        encoded = quote_plus(query)
        url = f"https://www.bing.com/search?format=rss&q={encoded}&count={GOOGLE_RESULTS_PER_QUERY}&mkt=en-US&setlang=en"

        resp = await self.fetch(url)
        if not resp:
            return []

        soup = BeautifulSoup(resp.text, "xml")
        results: list[dict] = []

        for item in soup.find_all("item")[:GOOGLE_RESULTS_PER_QUERY]:
            try:
                title_el = item.find("title")
                link_el = item.find("link")
                desc_el = item.find("description")

                title = title_el.get_text(strip=True) if title_el else ""
                link = link_el.get_text(strip=True) if link_el else ""
                snippet = desc_el.get_text(strip=True) if desc_el else ""

                if not link or not link.startswith("http") or "bing.com" in link:
                    continue
                if not title:
                    continue

                source = _domain_to_source(link)
                pay_match = PAY_PATTERN.search(f"{title} {snippet}")
                ext_id = hashlib.md5(link.encode()).hexdigest()

                results.append({
                    "source": source,
                    "external_id": ext_id,
                    "title": title[:200].strip(),
                    "company": urlparse(link).hostname or "",
                    "description": f"{title}\n{snippet}".strip()[:2000],
                    "pay": pay_match.group(0) if pay_match else "",
                    "job_type": "Freelance",
                    "url": link,
                    "tags": [source, "web_search"],
                })
            except Exception:
                continue

        return results
