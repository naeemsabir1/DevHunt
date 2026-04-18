"""
Contra scraper – uses Playwright with stealth since Contra is a
React SPA behind Cloudflare.
Runs Playwright in a background thread to avoid Windows asyncio issues.
"""
import hashlib
import logging
import re

from .base import BaseScraper
from .pw_helpers import run_playwright_task
from config import CONTRA_URL

logger = logging.getLogger("scraper.contra")

PAY_PATTERN = re.compile(
    r"\$[\d,]+(?:\s*[-–/]\s*\$?[\d,]+)?",
    re.IGNORECASE,
)


class ContraScraper(BaseScraper):
    name = "contra"

    async def scrape(self) -> list[dict]:
        try:
            from playwright.sync_api import sync_playwright
            from playwright_stealth import stealth_sync
        except ImportError:
            logger.warning("Playwright not installed – skipping Contra scrape")
            return []

        ua = self.random_ua()

        def _pw_task():
            jobs: list[dict] = []
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(user_agent=ua)
                page = context.new_page()
                stealth_sync(page)

                page.goto(CONTRA_URL, wait_until="networkidle", timeout=45000)
                page.wait_for_timeout(3000)

                selectors = [
                    "[data-testid='opportunity-card']",
                    ".opportunity-card",
                    "a[href*='/opportunity/']",
                    "div[class*='OpportunityCard']",
                    "article",
                ]

                cards = []
                for sel in selectors:
                    cards = page.query_selector_all(sel)
                    if cards:
                        break

                if not cards:
                    links = page.query_selector_all("a[href*='opportunity'], a[href*='project']")
                    for link_el in links[:30]:
                        href = link_el.get_attribute("href") or ""
                        text = link_el.inner_text().strip()
                        if not text or not href:
                            continue
                        full_url = href if href.startswith("http") else f"https://contra.com{href}"
                        ext_id = hashlib.md5(full_url.encode()).hexdigest()
                        pay_match = PAY_PATTERN.search(text)
                        jobs.append({
                            "source": "contra", "external_id": ext_id,
                            "title": text[:200], "company": "Contra",
                            "description": text[:2000],
                            "pay": pay_match.group(0) if pay_match else "",
                            "job_type": "Freelance", "url": full_url, "tags": ["contra"],
                        })
                else:
                    for card in cards[:30]:
                        text = card.inner_text().strip()
                        link_el = card.query_selector("a")
                        href = (link_el.get_attribute("href") or "") if link_el else (card.get_attribute("href") or "")
                        full_url = href if href.startswith("http") else f"https://contra.com{href}"
                        lines = [l.strip() for l in text.split("\n") if l.strip()]
                        title = lines[0] if lines else "Contra Opportunity"
                        description = " | ".join(lines[:5])
                        pay_match = PAY_PATTERN.search(text)
                        ext_id = hashlib.md5(full_url.encode()).hexdigest()
                        jobs.append({
                            "source": "contra", "external_id": ext_id,
                            "title": title[:200],
                            "company": lines[1] if len(lines) > 1 else "Contra",
                            "description": description[:2000],
                            "pay": pay_match.group(0) if pay_match else "",
                            "job_type": "Freelance", "url": full_url, "tags": ["contra"],
                        })

                browser.close()
            return jobs

        try:
            jobs = await run_playwright_task(_pw_task)
        except Exception as exc:
            logger.error(f"Contra scrape failed: {exc!r}")
            jobs = []

        logger.info(f"Contra: found {len(jobs)} opportunities")
        return jobs
