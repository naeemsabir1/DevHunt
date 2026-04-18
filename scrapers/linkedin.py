"""
LinkedIn scraper – scrapes public job search pages (no login required).
Uses Playwright with stealth to render the dynamic JS-heavy pages.
Falls back to httpx + BeautifulSoup for the guest job API endpoint.
"""
import hashlib
import logging
import re

from bs4 import BeautifulSoup

from .base import BaseScraper
from .pw_helpers import run_playwright_task
from config import LINKEDIN_KEYWORDS

logger = logging.getLogger("scraper.linkedin")

PAY_PATTERN = re.compile(
    r"\$[\d,]+(?:\s*[-–/]\s*\$?[\d,]+)?(?:\s*/\s*(?:hr|hour|mo|month|yr|year|week|project|fixed))?",
    re.IGNORECASE,
)


class LinkedInScraper(BaseScraper):
    name = "linkedin"

    async def _scrape_keyword_httpx(self, keyword: str) -> list[dict]:
        """
        LinkedIn exposes guest job search at:
          https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords=...&start=0
        Returns HTML fragments that we can parse without login.
        """
        encoded = keyword.replace(" ", "%20")
        url = (
            f"https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
            f"?keywords={encoded}&location=Remote&f_TP=1%2C2&start=0"
        )
        resp = await self.fetch(url)
        if resp is None:
            return []

        soup = BeautifulSoup(resp.text, "lxml")
        cards = soup.find_all("li")
        jobs: list[dict] = []

        for card in cards:
            # Title
            title_el = card.find("h3", class_="base-search-card__title")
            title = title_el.get_text(strip=True) if title_el else ""
            if not title:
                continue

            # Company
            company_el = card.find("h4", class_="base-search-card__subtitle")
            company = company_el.get_text(strip=True) if company_el else ""

            # Link
            link_el = card.find("a", class_="base-card__full-link")
            link = link_el["href"].split("?")[0] if link_el and link_el.get("href") else ""
            if not link:
                continue

            # Location
            loc_el = card.find("span", class_="job-search-card__location")
            location = loc_el.get_text(strip=True) if loc_el else ""

            # Description snippet (not available in listing; use title + location)
            description = f"{title} at {company}. Location: {location}"

            # Pay (rarely in listing cards)
            salary_el = card.find("span", class_="job-search-card__salary-info")
            pay = salary_el.get_text(strip=True) if salary_el else ""
            if not pay:
                pm = PAY_PATTERN.search(description)
                pay = pm.group(0) if pm else ""

            # Job type heuristic
            job_type = "Freelance"
            lower = (title + " " + keyword).lower()
            if "contract" in lower:
                job_type = "Contract"
            elif "full-time" in lower or "full time" in lower:
                job_type = "Full-Time"
            elif "part-time" in lower or "part time" in lower:
                job_type = "Part-Time"

            ext_id = hashlib.md5(link.encode()).hexdigest()
            jobs.append(
                {
                    "source": "linkedin",
                    "external_id": ext_id,
                    "title": title,
                    "company": company,
                    "description": description,
                    "pay": pay,
                    "job_type": job_type,
                    "url": link,
                    "tags": [keyword],
                }
            )

        return jobs

    async def _scrape_keyword_playwright(self, keyword: str) -> list[dict]:
        """
        Playwright fallback using sync API in a background thread
        (avoids Windows ProactorEventLoop subprocess issues).
        """
        try:
            from playwright.sync_api import sync_playwright
            from playwright_stealth import stealth_sync
        except ImportError:
            logger.warning("Playwright not installed – skipping LinkedIn Playwright scrape")
            return []

        ua = self.random_ua()
        encoded = keyword.replace(" ", "%20")
        url = f"https://www.linkedin.com/jobs/search/?keywords={encoded}&location=Remote&f_TP=1%2C2"

        def _pw_task():
            jobs: list[dict] = []
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(user_agent=ua)
                page = context.new_page()
                stealth_sync(page)
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(3000)

                cards = page.query_selector_all(".base-card")
                for card in cards[:25]:
                    title_el = card.query_selector(".base-search-card__title")
                    title = title_el.inner_text().strip() if title_el else ""
                    if not title:
                        continue

                    company_el = card.query_selector(".base-search-card__subtitle")
                    company = company_el.inner_text().strip() if company_el else ""

                    link_el = card.query_selector("a.base-card__full-link")
                    link = link_el.get_attribute("href") if link_el else ""
                    link = link.split("?")[0] if link else ""

                    ext_id = hashlib.md5(link.encode()).hexdigest()
                    jobs.append({
                        "source": "linkedin", "external_id": ext_id,
                        "title": title, "company": company,
                        "description": f"{title} at {company}",
                        "pay": "", "job_type": "Freelance",
                        "url": link, "tags": [keyword],
                    })

                browser.close()
            return jobs

        try:
            jobs = await run_playwright_task(_pw_task)
        except Exception as exc:
            logger.error(f"Playwright LinkedIn scrape failed: {exc!r}")
            jobs = []

        return jobs

    async def scrape(self) -> list[dict]:
        all_jobs: list[dict] = []
        for keyword in LINKEDIN_KEYWORDS:
            # Try lightweight httpx first, fall back to Playwright
            jobs = await self._scrape_keyword_httpx(keyword)
            if not jobs:
                logger.info(f"httpx returned nothing for '{keyword}', trying Playwright")
                jobs = await self._scrape_keyword_playwright(keyword)
            all_jobs.extend(jobs)

        # Deduplicate
        seen: set[str] = set()
        unique: list[dict] = []
        for j in all_jobs:
            if j["external_id"] not in seen:
                seen.add(j["external_id"])
                unique.append(j)

        logger.info(f"LinkedIn: found {len(unique)} public job listings")
        return unique
