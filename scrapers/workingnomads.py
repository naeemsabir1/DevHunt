"""
Working Nomads scraper – 100% free public API, no auth needed.
Endpoint: https://www.workingnomads.co/api/exposed_jobs/
Returns curated remote-only jobs across categories.
"""
import hashlib
import logging
import re

from .base import BaseScraper

logger = logging.getLogger("scraper.workingnomads")

PAY_PATTERN = re.compile(
    r"\$[\d,]+(?:k)?(?:\s*[-–/to]+\s*\$?[\d,]+(?:k)?)?",
    re.IGNORECASE,
)

STRIP_HTML = re.compile(r"<[^>]+>")

# Only keep developer/tech jobs
DEV_KEYWORDS = re.compile(
    r"develop|engineer|programm|frontend|backend|full.?stack|devops|software|react|python"
    r"|java|node|web dev|mobile|ios|android|flutter|django|rails|golang|typescript|php"
    r"|wordpress|shopify|saas|cloud|data.?scien|machine.?learn|AI|automation|scraping|API",
    re.IGNORECASE,
)

# Developer-related category slugs from Working Nomads
DEV_CATEGORIES = {
    "development", "dev", "design", "devops", "data-science",
    "data", "sysadmin", "cyber-security",
}


class WorkingNomadsScraper(BaseScraper):
    name = "workingnomads"

    async def scrape(self) -> list[dict]:
        url = "https://www.workingnomads.co/api/exposed_jobs/"
        data = await self.fetch_json(url)
        if not data:
            logger.warning("No data from Working Nomads API")
            return []

        # API returns a flat JSON array
        if not isinstance(data, list):
            logger.warning("Unexpected Working Nomads response format")
            return []

        jobs: list[dict] = []

        for item in data:
            title = item.get("title", "")
            company = item.get("company_name", "")
            desc_html = item.get("description", "")
            description = STRIP_HTML.sub(" ", desc_html).strip()[:2000]
            job_url = item.get("url", "")
            category = (item.get("category_name", "") or "").lower()

            # Filter: only dev-related jobs by category or keyword match
            is_dev_category = any(cat in category for cat in DEV_CATEGORIES)
            is_dev_keyword = DEV_KEYWORDS.search(title + " " + description[:400])

            if not is_dev_category and not is_dev_keyword:
                continue

            # Extract pay from description
            pay = ""
            pm = PAY_PATTERN.search(description[:600])
            if pm:
                pay = pm.group(0)

            # All Working Nomads jobs are remote by definition
            job_type = "Remote"

            # Generate external ID from slug or URL hash
            ext_id = item.get("slug", "") or hashlib.md5(job_url.encode()).hexdigest()

            # Tags from category
            tags = []
            if item.get("category_name"):
                tags.append(item["category_name"].lower())
            tags.append("remote")

            pub_date = item.get("pub_date", "")

            jobs.append({
                "source": "workingnomads",
                "external_id": ext_id,
                "title": title,
                "company": company,
                "description": description,
                "pay": pay,
                "job_type": job_type,
                "url": job_url,
                "tags": tags[:5],
            })

        logger.info(f"Working Nomads: found {len(jobs)} remote dev jobs")
        return jobs
