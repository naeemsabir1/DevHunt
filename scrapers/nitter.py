"""
X (Twitter) scraper.
Strategy:
  1. Twitter API v2 Recent Search (requires Basic plan — $200/mo)
  2. Fallback: Nitter RSS instances (free, but unreliable)
  3. Fallback: Bing RSS search for tweets (free, always works)
"""
import asyncio
import hashlib
import logging
import os
import re
from html import unescape
from urllib.parse import quote_plus

import httpx
import feedparser
from bs4 import BeautifulSoup

from .base import BaseScraper
from config import TWITTER_KEYWORDS

logger = logging.getLogger("scraper.nitter")

PAY_PATTERN = re.compile(
    r"\$[\d,]+(?:\s*[-–/]\s*\$?[\d,]+)?(?:\s*/\s*(?:hr|hour|mo|month|yr|year|week|project|fixed))?",
    re.IGNORECASE,
)

STRIP_HTML = re.compile(r"<[^>]+>")
BEARER_TOKEN = os.getenv("TWITTER_BEARER_TOKEN", "")

NITTER_INSTANCES = [
    "https://nitter.privacydev.net",
    "https://nitter.poast.org",
    "https://nitter.woodland.cafe",
    "https://nitter.net",
]


def _clean(text: str) -> str:
    return unescape(STRIP_HTML.sub("", text)).strip()


class NitterScraper(BaseScraper):
    name = "x_twitter"

    async def scrape(self) -> list[dict]:
        all_jobs: list[dict] = []

        # Strategy 1: Twitter API (if token works)
        if BEARER_TOKEN:
            api_works = await self._try_api(all_jobs)
            if api_works:
                logger.info(f"X/Twitter API: got {len(all_jobs)} tweets")

        # Strategy 2: Nitter RSS (free fallback)
        if not all_jobs:
            logger.info("X/Twitter: trying Nitter RSS instances")
            for instance in NITTER_INSTANCES:
                test = await self._try_nitter(instance, TWITTER_KEYWORDS[0])
                if test:
                    all_jobs.extend(test)
                    for kw in TWITTER_KEYWORDS[1:6]:  # Limit to first 6 keywords
                        results = await self._try_nitter(instance, kw)
                        all_jobs.extend(results)
                        await asyncio.sleep(0.5)
                    break

        # Strategy 3: Bing RSS search for tweets (always works)
        if not all_jobs:
            logger.info("X/Twitter: using Bing RSS fallback")
            for kw in TWITTER_KEYWORDS[:8]:
                results = await self._search_bing(kw)
                all_jobs.extend(results)
                await asyncio.sleep(1)

        # Deduplicate
        seen: set[str] = set()
        unique: list[dict] = []
        for j in all_jobs:
            if j["external_id"] not in seen:
                seen.add(j["external_id"])
                unique.append(j)

        logger.info(f"X/Twitter: found {len(unique)} tweets")
        return unique

    async def _try_api(self, all_jobs: list[dict]) -> bool:
        """Try Twitter API v2. Returns False if plan doesn't support search."""
        url = "https://api.x.com/2/tweets/search/recent"
        headers = {"Authorization": f"Bearer {BEARER_TOKEN}"}
        params = {
            "query": f"{TWITTER_KEYWORDS[0]} -is:retweet lang:en",
            "max_results": 10,
            "tweet.fields": "author_id,created_at,text",
            "expansions": "author_id",
            "user.fields": "username",
        }
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(url, headers=headers, params=params)
                if resp.status_code in (402, 403):
                    logger.warning(f"Twitter API requires paid plan (status {resp.status_code}). Using free fallbacks.")
                    return False
                if resp.status_code == 429:
                    logger.warning("Twitter API rate limited")
                    return False
                resp.raise_for_status()
                data = resp.json()

            tweets = data.get("data", [])
            if not tweets:
                return True  # API works, just no results for this query

            users = {u["id"]: u.get("username", "") for u in data.get("includes", {}).get("users", [])}

            for tweet in tweets:
                text = tweet.get("text", "")
                tid = tweet.get("id", "")
                uname = users.get(tweet.get("author_id", ""), "")
                url = f"https://x.com/{uname}/status/{tid}" if uname else f"https://x.com/i/status/{tid}"
                pay_match = PAY_PATTERN.search(text)
                all_jobs.append({
                    "source": "x_twitter",
                    "external_id": tid,
                    "title": text[:200].strip(),
                    "company": f"@{uname}" if uname else "",
                    "description": text[:2000],
                    "pay": pay_match.group(0) if pay_match else "",
                    "job_type": "Freelance",
                    "url": url,
                    "tags": ["twitter"],
                })

            # Fetch remaining keywords
            for kw in TWITTER_KEYWORDS[1:]:
                try:
                    params["query"] = f"{kw} -is:retweet lang:en"
                    async with httpx.AsyncClient(timeout=15) as client:
                        r = await client.get("https://api.x.com/2/tweets/search/recent", headers=headers, params=params)
                        if r.status_code != 200:
                            continue
                        d = r.json()
                    for t in d.get("data", []):
                        tid = t.get("id", "")
                        text = t.get("text", "")
                        uname = users.get(t.get("author_id", ""), "")
                        all_jobs.append({
                            "source": "x_twitter", "external_id": tid,
                            "title": text[:200].strip(), "company": f"@{uname}",
                            "description": text[:2000], "pay": "",
                            "job_type": "Freelance",
                            "url": f"https://x.com/{uname}/status/{tid}",
                            "tags": ["twitter"],
                        })
                    await asyncio.sleep(1)
                except Exception:
                    continue
            return True
        except Exception as exc:
            logger.warning(f"Twitter API error: {exc!r}")
            return False

    async def _try_nitter(self, instance: str, keyword: str) -> list[dict]:
        """Try Nitter RSS feed."""
        encoded = keyword.replace(" ", "+")
        url = f"{instance}/search/rss?f=tweets&q={encoded}"
        try:
            async with httpx.AsyncClient(timeout=8, follow_redirects=True,
                                         headers=self.default_headers()) as client:
                resp = await client.get(url)
                if resp.status_code != 200:
                    return []
        except Exception:
            return []

        feed = feedparser.parse(resp.text)
        results: list[dict] = []
        for entry in feed.entries[:20]:
            title_raw = _clean(entry.get("title", ""))
            desc_raw = _clean(entry.get("description", entry.get("summary", "")))
            link = entry.get("link", "")
            for inst in NITTER_INSTANCES:
                link = link.replace(inst, "https://x.com")

            pay_match = PAY_PATTERN.search(f"{title_raw} {desc_raw}")
            ext_id = hashlib.md5(link.encode()).hexdigest()
            results.append({
                "source": "x_twitter", "external_id": ext_id,
                "title": title_raw[:200] or keyword,
                "company": entry.get("author", ""),
                "description": desc_raw[:2000],
                "pay": pay_match.group(0) if pay_match else "",
                "job_type": "Freelance", "url": link,
                "tags": ["twitter", keyword],
            })
        return results

    async def _search_bing(self, keyword: str) -> list[dict]:
        """Bing RSS search for tweets mentioning freelance projects."""
        encoded = quote_plus(f"site:x.com OR site:twitter.com {keyword}")
        url = f"https://www.bing.com/search?format=rss&q={encoded}&count=10&mkt=en-US&setlang=en"

        resp = await self.fetch(url)
        if not resp:
            return []

        soup = BeautifulSoup(resp.text, "xml")
        results: list[dict] = []
        for item in soup.find_all("item")[:10]:
            try:
                title = item.find("title").get_text(strip=True) if item.find("title") else ""
                link = item.find("link").get_text(strip=True) if item.find("link") else ""
                snippet = item.find("description").get_text(strip=True) if item.find("description") else ""

                if not link or "bing.com" in link:
                    continue
                # Only keep actual twitter/x.com links
                if "x.com" not in link and "twitter.com" not in link:
                    continue

                pay_match = PAY_PATTERN.search(f"{title} {snippet}")
                ext_id = hashlib.md5(link.encode()).hexdigest()
                results.append({
                    "source": "x_twitter", "external_id": ext_id,
                    "title": title[:200].strip(),
                    "company": "",
                    "description": f"{title}\n{snippet}".strip()[:2000],
                    "pay": pay_match.group(0) if pay_match else "",
                    "job_type": "Freelance", "url": link,
                    "tags": ["twitter", keyword],
                })
            except Exception:
                continue
        return results
