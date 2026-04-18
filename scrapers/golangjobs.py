"""
Golang Jobs (golangprojects.com) scraper – free RSS feed, no auth.
Source: https://golangprojects.com/rss.xml
Returns Go developer positions via standard RSS/XML feed.
"""
import hashlib
import logging
import re
import xml.etree.ElementTree as ET

from .base import BaseScraper

logger = logging.getLogger("scraper.golangjobs")

# Pattern: "Job Title @ Company Name"
COMPANY_PATTERN = re.compile(r"@\s*(.+)$")

STRIP_HTML = re.compile(r"<[^>]+>")

PAY_PATTERN = re.compile(
    r"\$[\d,]+(?:k)?(?:\s*[-–/to]+\s*\$?[\d,]+(?:k)?)?",
    re.IGNORECASE,
)


class GolangJobsScraper(BaseScraper):
    name = "golangjobs"

    async def scrape(self) -> list[dict]:
        url = "https://golangprojects.com/rss.xml"
        resp = await self.fetch(url)
        if resp is None:
            logger.warning("No response from Golang Jobs RSS")
            return []

        try:
            root = ET.fromstring(resp.text)
        except ET.ParseError as e:
            logger.error(f"RSS XML parse error: {e}")
            return []

        jobs: list[dict] = []
        channel = root.find("channel")
        if channel is None:
            logger.warning("No <channel> in Golang Jobs RSS")
            return []

        for item in channel.findall("item"):
            title_el = item.find("title")
            link_el = item.find("link")
            desc_el = item.find("description")
            guid_el = item.find("guid")

            title = (title_el.text or "").strip() if title_el is not None else ""
            job_url = (link_el.text or "").strip() if link_el is not None else ""
            desc_raw = (desc_el.text or "").strip() if desc_el is not None else ""
            guid = (guid_el.text or "").strip() if guid_el is not None else ""

            if not title or not job_url:
                continue

            # Clean HTML from description
            description = STRIP_HTML.sub(" ", desc_raw).strip()[:2000]

            # Extract company from title pattern "Title @ Company"
            company = ""
            cm = COMPANY_PATTERN.search(title)
            if cm:
                company = cm.group(1).strip()

            # Extract pay from description
            pay = ""
            pm = PAY_PATTERN.search(description[:600])
            if pm:
                pay = pm.group(0)

            # Detect remote from title/description
            combined = (title + " " + description).lower()
            if "remote" in combined:
                job_type = "Remote"
            elif "contract" in combined:
                job_type = "Contract"
            elif "freelance" in combined:
                job_type = "Freelance"
            else:
                job_type = "Full-Time"

            # External ID from guid or URL hash
            ext_id = guid or hashlib.md5(job_url.encode()).hexdigest()

            jobs.append({
                "source": "golangjobs",
                "external_id": ext_id,
                "title": title,
                "company": company,
                "description": description,
                "pay": pay,
                "job_type": job_type,
                "url": job_url,
                "tags": ["golang", "go"],
            })

        logger.info(f"Golang Jobs: found {len(jobs)} Go developer jobs")
        return jobs
