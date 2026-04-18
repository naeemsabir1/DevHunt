"""
Freelancermap scraper – scrapes the public project listing pages.
Uses httpx + BeautifulSoup first, Playwright as fallback.
"""
import hashlib
import logging
import re

from bs4 import BeautifulSoup

from .base import BaseScraper
from .pw_helpers import run_playwright_task
from config import FREELANCERMAP_URL

logger = logging.getLogger("scraper.freelancermap")

PAY_PATTERN = re.compile(
    r"(?:€|EUR|\$|USD)\s?[\d.,]+(?:\s*[-–/]\s*(?:€|EUR|\$|USD)?\s?[\d.,]+)?(?:\s*/\s*(?:hr|hour|day|month|project))?",
    re.IGNORECASE,
)


class FreelancermapScraper(BaseScraper):
    name = "freelancermap"

    async def scrape(self) -> list[dict]:
        jobs: list[dict] = []

        # Try httpx first
        jobs = await self._scrape_httpx()
        if not jobs:
            logger.info("httpx returned nothing for Freelancermap, trying Playwright")
            jobs = await self._scrape_playwright()

        logger.info(f"Freelancermap: found {len(jobs)} projects")
        return jobs

    async def _scrape_httpx(self) -> list[dict]:
        resp = await self.fetch(FREELANCERMAP_URL)
        if resp is None:
            return []

        soup = BeautifulSoup(resp.text, "lxml")
        jobs: list[dict] = []

        # Freelancermap project cards
        cards = soup.select(".project-card, .project-list-item, article.project, .card.project")
        if not cards:
            # Fallback: try generic card structures
            cards = soup.select("[class*='project']")

        for card in cards[:30]:
            # Title
            title_el = card.select_one("h2 a, h3 a, .project-title a, a[class*='title']")
            if not title_el:
                title_el = card.select_one("h2, h3, .card-title")
            title = title_el.get_text(strip=True) if title_el else ""
            if not title:
                continue

            # Link
            link = ""
            if title_el and title_el.name == "a":
                link = title_el.get("href", "")
            else:
                a_el = card.select_one("a[href]")
                link = a_el.get("href", "") if a_el else ""
            if link and not link.startswith("http"):
                link = f"https://www.freelancermap.com{link}"

            # Description
            desc_el = card.select_one(".project-description, .card-text, p")
            description = desc_el.get_text(strip=True) if desc_el else title

            # Pay
            text_block = card.get_text(" ", strip=True)
            pay_match = PAY_PATTERN.search(text_block)
            pay = pay_match.group(0) if pay_match else ""

            # Company
            company_el = card.select_one(".company-name, .client-name, [class*='company']")
            company = company_el.get_text(strip=True) if company_el else "Freelancermap"

            ext_id = hashlib.md5(link.encode()).hexdigest()
            jobs.append(
                {
                    "source": "freelancermap",
                    "external_id": ext_id,
                    "title": title[:200],
                    "company": company,
                    "description": description[:2000],
                    "pay": pay,
                    "job_type": "Freelance",
                    "url": link,
                    "tags": ["freelancermap"],
                }
            )

        return jobs

    async def _scrape_playwright(self) -> list[dict]:
        try:
            from playwright.sync_api import sync_playwright
            from playwright_stealth import stealth_sync
        except ImportError:
            logger.warning("Playwright not installed – skipping Freelancermap Playwright scrape")
            return []

        ua = self.random_ua()

        def _pw_task():
            jobs: list[dict] = []
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(user_agent=ua)
                page = context.new_page()
                stealth_sync(page)
                page.goto(FREELANCERMAP_URL, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(3000)

                content = page.content()
                soup = BeautifulSoup(content, "lxml")

                project_links = soup.select("a[href*='/project/'], a[href*='/projects/']")
                seen: set[str] = set()
                for a_tag in project_links[:30]:
                    href = a_tag.get("href", "")
                    if not href or href in seen:
                        continue
                    seen.add(href)
                    full_url = href if href.startswith("http") else f"https://www.freelancermap.com{href}"
                    title = a_tag.get_text(strip=True)
                    if not title:
                        continue
                    ext_id = hashlib.md5(full_url.encode()).hexdigest()
                    jobs.append({
                        "source": "freelancermap", "external_id": ext_id,
                        "title": title[:200], "company": "Freelancermap",
                        "description": title, "pay": "",
                        "job_type": "Freelance", "url": full_url,
                        "tags": ["freelancermap"],
                    })

                browser.close()
            return jobs

        try:
            return await run_playwright_task(_pw_task)
        except Exception as exc:
            logger.error(f"Freelancermap Playwright scrape failed: {exc!r}")
            return []
