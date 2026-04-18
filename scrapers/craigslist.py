"""
Craigslist Gigs scraper – scrapes the gigs section for short-term projects.
Uses httpx + BeautifulSoup (no API key needed, no JS required).
"""
import hashlib
import logging
import re

from bs4 import BeautifulSoup

from .base import BaseScraper
from config import CRAIGSLIST_CITIES, CRAIGSLIST_GIG_SECTIONS

logger = logging.getLogger("scraper.craigslist")

PAY_PATTERN = re.compile(
    r"\$[\d,]+(?:\s*[-–/]\s*\$?[\d,]+)?(?:\s*/\s*(?:hr|hour|mo|month|yr|year|week|project|fixed))?",
    re.IGNORECASE,
)


class CraigslistScraper(BaseScraper):
    name = "craigslist"

    async def scrape(self) -> list[dict]:
        all_jobs: list[dict] = []

        for city in CRAIGSLIST_CITIES:
            for section in CRAIGSLIST_GIG_SECTIONS:
                try:
                    jobs = await self._scrape_city_section(city, section)
                    all_jobs.extend(jobs)
                except Exception as exc:
                    logger.warning(f"Craigslist {city}/{section} failed: {exc!r}")

        # Deduplicate
        seen: set[str] = set()
        unique: list[dict] = []
        for j in all_jobs:
            if j["external_id"] not in seen:
                seen.add(j["external_id"])
                unique.append(j)

        logger.info(f"Craigslist: found {len(unique)} gigs across {len(CRAIGSLIST_CITIES)} cities")
        return unique

    async def _scrape_city_section(self, city: str, section: str) -> list[dict]:
        """Scrape one city's gig section."""
        # Craigslist gigs URL format
        url = f"https://{city}.craigslist.org/search/{section}"
        resp = await self.fetch(url)
        if not resp:
            return []

        soup = BeautifulSoup(resp.text, "lxml")
        results: list[dict] = []

        # Modern Craigslist uses <li class="cl-static-search-result">
        # with <div class="title"> and an <a> inside
        listings = soup.select(
            "li.cl-static-search-result, li.cl-search-result, .result-row, "
            "div.result-node, li[data-pid]"
        )

        if not listings:
            # Broadest fallback: find all links that look like CL post URLs
            all_links = soup.select("a[href*='/gig/'], a[href*='/cpg/'], a[href*='/web/']")
            for a_tag in all_links[:30]:
                link = a_tag.get("href", "")
                title = a_tag.get_text(strip=True)
                if not title or len(title) < 5:
                    continue
                if link and not link.startswith("http"):
                    link = f"https://{city}.craigslist.org{link}"
                ext_id = hashlib.md5(link.encode()).hexdigest()
                pay_match = PAY_PATTERN.search(title)
                results.append({
                    "source": "craigslist",
                    "external_id": ext_id,
                    "title": title.strip(),
                    "company": f"Craigslist/{city}",
                    "description": title.strip(),
                    "pay": pay_match.group(0) if pay_match else "",
                    "job_type": "Freelance",
                    "url": link,
                    "tags": ["craigslist", city, section],
                })
            return results

        for listing in listings[:30]:
            try:
                # Try multiple title selectors for different CL layouts
                title_el = listing.select_one(
                    ".titlestring, a.result-title, .posting-title a, "
                    "div.title a, a.titlestring, a"
                )
                if not title_el:
                    continue

                title = title_el.get_text(strip=True)
                if not title or len(title) < 5:
                    continue

                link = title_el.get("href", "")
                if link and not link.startswith("http"):
                    link = f"https://{city}.craigslist.org{link}"

                # Price
                price_el = listing.select_one(".priceinfo, .result-price, .price")
                pay = price_el.get_text(strip=True) if price_el else ""
                if not pay:
                    pay_match = PAY_PATTERN.search(title)
                    pay = pay_match.group(0) if pay_match else ""

                ext_id = hashlib.md5(link.encode()).hexdigest()

                results.append({
                    "source": "craigslist",
                    "external_id": ext_id,
                    "title": title.strip(),
                    "company": f"Craigslist/{city}",
                    "description": title.strip(),
                    "pay": pay,
                    "job_type": "Freelance",
                    "url": link,
                    "tags": ["craigslist", city, section],
                })
            except Exception:
                continue

        return results
