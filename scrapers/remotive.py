"""
Remotive scraper – 100% free public API, no auth needed.
Endpoint: https://remotive.com/api/remote-jobs
Returns curated remote developer jobs.
"""
import hashlib
import logging
import re

from .base import BaseScraper

logger = logging.getLogger("scraper.remotive")

PAY_PATTERN = re.compile(
    r"\$[\d,]+(?:k)?(?:\s*[-–/to]+\s*\$?[\d,]+(?:k)?)?",
    re.IGNORECASE,
)

STRIP_HTML = re.compile(r"<[^>]+>")


class RemotiveScraper(BaseScraper):
    name = "remotive"

    async def scrape(self) -> list[dict]:
        url = "https://remotive.com/api/remote-jobs?category=software-dev&limit=50"
        data = await self.fetch_json(url)
        if not data:
            logger.warning("No data from Remotive API")
            return []

        raw_jobs = data.get("jobs", [])
        jobs: list[dict] = []

        for item in raw_jobs:
            title = item.get("title", "")
            company = item.get("company_name", "")
            desc_html = item.get("description", "")
            description = STRIP_HTML.sub(" ", desc_html).strip()[:2000]
            job_url = item.get("url", "")
            salary = item.get("salary", "") or ""

            # Extract pay from salary field or description
            pay = salary
            if not pay:
                pm = PAY_PATTERN.search(description[:500])
                pay = pm.group(0) if pm else ""

            # Job type
            job_type_raw = item.get("job_type", "")
            job_type = "Remote"
            if "freelance" in job_type_raw.lower():
                job_type = "Freelance"
            elif "contract" in job_type_raw.lower():
                job_type = "Contract"
            elif "full_time" in job_type_raw.lower() or "full-time" in job_type_raw.lower():
                job_type = "Full-Time"
            elif "part_time" in job_type_raw.lower():
                job_type = "Part-Time"

            ext_id = str(item.get("id", "")) or hashlib.md5(job_url.encode()).hexdigest()
            tags_raw = item.get("tags", []) or []

            jobs.append({
                "source": "remotive",
                "external_id": ext_id,
                "title": title,
                "company": company,
                "description": description,
                "pay": pay,
                "job_type": job_type,
                "url": job_url,
                "tags": tags_raw[:5] if isinstance(tags_raw, list) else [],
            })

        logger.info(f"Remotive: found {len(jobs)} remote dev jobs")
        return jobs
