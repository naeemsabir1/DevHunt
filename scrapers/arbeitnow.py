"""
Arbeitnow scraper – free public API, no auth needed.
Endpoint: https://www.arbeitnow.com/api/job-board-api
Returns remote/EU developer jobs.
"""
import hashlib
import logging
import re

from .base import BaseScraper

logger = logging.getLogger("scraper.arbeitnow")

PAY_PATTERN = re.compile(
    r"(?:€|EUR|\$|USD)\s?[\d.,]+(?:k)?(?:\s*[-–/to]+\s*(?:€|EUR|\$|USD)?\s?[\d.,]+(?:k)?)?",
    re.IGNORECASE,
)

STRIP_HTML = re.compile(r"<[^>]+>")

DEV_KEYWORDS = re.compile(
    r"develop|engineer|programm|frontend|backend|full.?stack|devops|software|react|python|java|node|web dev",
    re.IGNORECASE,
)


class ArbeitnowScraper(BaseScraper):
    name = "arbeitnow"

    async def scrape(self) -> list[dict]:
        url = "https://www.arbeitnow.com/api/job-board-api"
        data = await self.fetch_json(url)
        if not data:
            logger.warning("No data from Arbeitnow API")
            return []

        raw_jobs = data.get("data", [])
        jobs: list[dict] = []

        for item in raw_jobs:
            title = item.get("title", "")
            description = item.get("description", "")
            clean_desc = STRIP_HTML.sub(" ", description).strip()

            # Only keep dev-related jobs
            if not DEV_KEYWORDS.search(title + " " + clean_desc[:300]):
                continue

            company = item.get("company_name", "")
            job_url = item.get("url", "")
            location = item.get("location", "")
            remote = item.get("remote", False)

            pay = ""
            pm = PAY_PATTERN.search(clean_desc[:500])
            if pm:
                pay = pm.group(0)

            job_type = "Remote" if remote else "Full-Time"
            tags_raw = item.get("tags", []) or []

            ext_id = item.get("slug", "") or hashlib.md5(job_url.encode()).hexdigest()

            jobs.append({
                "source": "arbeitnow",
                "external_id": ext_id,
                "title": title,
                "company": company,
                "description": clean_desc[:2000],
                "pay": pay,
                "job_type": job_type,
                "url": job_url,
                "tags": tags_raw[:5] if isinstance(tags_raw, list) else [],
            })

        logger.info(f"Arbeitnow: found {len(jobs)} developer jobs")
        return jobs
