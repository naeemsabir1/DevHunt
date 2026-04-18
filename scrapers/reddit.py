"""
Reddit scraper – uses the public .json endpoint (no API key needed).
Targets: r/forhire, r/freelance_forhire, r/slavelabour
"""
import hashlib
import logging
import re

from .base import BaseScraper
from config import REDDIT_SUBREDDITS, REDDIT_LIMIT

logger = logging.getLogger("scraper.reddit")

# Hiring-related flair / title patterns
HIRING_PATTERNS = re.compile(
    r"\[hiring\]|hiring|looking\s+for|need\s+a?\s*(dev|developer|programmer|freelancer)|"
    r"freelance\s+project|contract\s+work|remote\s+(dev|developer)",
    re.IGNORECASE,
)

PAY_PATTERN = re.compile(
    r"\$[\d,]+(?:\s*[-–/]\s*\$?[\d,]+)?(?:\s*/\s*(?:hr|hour|mo|month|yr|year|week|project|fixed))?",
    re.IGNORECASE,
)


class RedditScraper(BaseScraper):
    name = "reddit"

    async def scrape(self) -> list[dict]:
        jobs: list[dict] = []
        for sub in REDDIT_SUBREDDITS:
            url = f"https://www.reddit.com/r/{sub}/new.json?limit={REDDIT_LIMIT}"
            data = await self.fetch_json(url)
            if not data:
                logger.warning(f"No data from r/{sub}")
                continue

            posts = data.get("data", {}).get("children", [])
            for post in posts:
                p = post.get("data", {})
                title = p.get("title", "")

                # Only keep posts that look like hiring / job offers
                if not HIRING_PATTERNS.search(title + " " + p.get("selftext", "")[:500]):
                    continue

                description = p.get("selftext", "")[:2000] or title
                pay_match = PAY_PATTERN.search(title + " " + description)
                pay = pay_match.group(0) if pay_match else ""

                # Determine job type from flair or title
                job_type = "Freelance"
                lower_title = title.lower()
                if "contract" in lower_title:
                    job_type = "Contract"
                elif "part-time" in lower_title or "part time" in lower_title:
                    job_type = "Part-Time"
                elif "full-time" in lower_title or "full time" in lower_title:
                    job_type = "Full-Time"

                permalink = p.get("permalink", "")
                full_url = f"https://www.reddit.com{permalink}" if permalink else ""
                ext_id = p.get("id") or hashlib.md5(full_url.encode()).hexdigest()

                jobs.append(
                    {
                        "source": f"reddit/r/{sub}",
                        "external_id": ext_id,
                        "title": title.strip(),
                        "company": f"u/{p.get('author', 'unknown')}",
                        "description": description.strip(),
                        "pay": pay,
                        "job_type": job_type,
                        "url": full_url,
                        "tags": [sub],
                    }
                )

        logger.info(f"Reddit: found {len(jobs)} hiring posts")
        return jobs
