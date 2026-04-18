"""
Adzuna scraper – free API (250 req/day).
Searches multiple countries for freelance/contract developer projects.
"""
import hashlib
import logging
import re

from .base import BaseScraper
from config import ADZUNA_APP_ID, ADZUNA_APP_KEY, ADZUNA_COUNTRIES, ADZUNA_KEYWORDS

logger = logging.getLogger("scraper.adzuna")

PAY_PATTERN = re.compile(
    r"[\$£€]\s?[\d,]+(?:k)?(?:\s*[-–/to]+\s*[\$£€]?\s?[\d,]+(?:k)?)?",
    re.IGNORECASE,
)

STRIP_HTML = re.compile(r"<[^>]+>")


class AdzunaScraper(BaseScraper):
    name = "adzuna"

    async def scrape(self) -> list[dict]:
        if not ADZUNA_APP_ID or not ADZUNA_APP_KEY:
            logger.warning("Adzuna API keys not configured – skipping")
            return []

        jobs: list[dict] = []

        for country in ADZUNA_COUNTRIES:
            for keyword in ADZUNA_KEYWORDS:
                page_jobs = await self._search(country, keyword)
                jobs.extend(page_jobs)

        # Deduplicate by external_id
        seen: set[str] = set()
        unique: list[dict] = []
        for j in jobs:
            if j["external_id"] not in seen:
                seen.add(j["external_id"])
                unique.append(j)

        logger.info(f"Adzuna: found {len(unique)} project listings")
        return unique

    async def _search(self, country: str, keyword: str) -> list[dict]:
        encoded = keyword.replace(" ", "%20")
        url = (
            f"http://api.adzuna.com/v1/api/jobs/{country}/search/1"
            f"?app_id={ADZUNA_APP_ID}"
            f"&app_key={ADZUNA_APP_KEY}"
            f"&results_per_page=20"
            f"&what={encoded}"
            f"&content-type=application/json"
        )

        data = await self.fetch_json(url)
        if not data:
            return []

        results_list = data.get("results", [])
        jobs: list[dict] = []

        for item in results_list:
            title = item.get("title", "")
            desc_raw = item.get("description", "")
            description = STRIP_HTML.sub(" ", desc_raw).strip()

            company_obj = item.get("company", {})
            company = company_obj.get("display_name", "") if isinstance(company_obj, dict) else str(company_obj)

            redirect_url = item.get("redirect_url", "")
            job_id = str(item.get("id", ""))
            ext_id = job_id or hashlib.md5(redirect_url.encode()).hexdigest()

            # Pay extraction
            salary_min = item.get("salary_min")
            salary_max = item.get("salary_max")
            pay = ""
            if salary_min and salary_max:
                pay = f"${int(salary_min):,} – ${int(salary_max):,}"
            elif salary_min:
                pay = f"${int(salary_min):,}+"
            if not pay:
                pm = PAY_PATTERN.search(description[:500])
                pay = pm.group(0) if pm else ""

            # Contract type
            contract_type = item.get("contract_type", "")
            contract_time = item.get("contract_time", "")
            job_type = "Freelance"
            if "contract" in contract_type.lower():
                job_type = "Contract"
            elif "permanent" in contract_type.lower():
                job_type = "Full-Time"
            if "part_time" in contract_time.lower():
                job_type = "Part-Time"

            location_obj = item.get("location", {})
            location = location_obj.get("display_name", "") if isinstance(location_obj, dict) else ""

            category_obj = item.get("category", {})
            category = category_obj.get("label", "") if isinstance(category_obj, dict) else ""

            jobs.append({
                "source": "adzuna",
                "external_id": ext_id,
                "title": title[:200],
                "company": company,
                "description": description[:2000],
                "pay": pay,
                "job_type": job_type,
                "url": redirect_url,
                "tags": [keyword, country, category] if category else [keyword, country],
            })

        return jobs
