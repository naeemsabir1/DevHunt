"""
Base scraper with exponential backoff, rotating user-agents,
and shared async HTTP + Playwright helpers.
"""
import asyncio
import random
import logging
from abc import ABC, abstractmethod

import httpx

from config import (
    MAX_RETRIES,
    BACKOFF_BASE,
    REQUEST_TIMEOUT,
    USER_AGENTS,
)

logger = logging.getLogger("scraper")


class BaseScraper(ABC):
    """All scrapers inherit from this to get retry / backoff / UA rotation."""

    name: str = "base"

    # ── helpers ──────────────────────────────────────────────────────

    @staticmethod
    def random_ua() -> str:
        return random.choice(USER_AGENTS)

    @staticmethod
    def default_headers() -> dict:
        return {
            "User-Agent": BaseScraper.random_ua(),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }

    # ── HTTP with exponential backoff ────────────────────────────────

    async def fetch(self, url: str, headers: dict | None = None, **kwargs) -> httpx.Response | None:
        """GET *url* with retries + exponential backoff. Returns Response or None."""
        hdrs = headers or self.default_headers()
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=REQUEST_TIMEOUT,
                    follow_redirects=True,
                    headers=hdrs,
                ) as client:
                    resp = await client.get(url, **kwargs)
                    if resp.status_code == 429:
                        wait = BACKOFF_BASE ** attempt + random.uniform(0, 1)
                        logger.warning(f"[{self.name}] 429 on {url} – waiting {wait:.1f}s (attempt {attempt})")
                        await asyncio.sleep(wait)
                        continue
                    resp.raise_for_status()
                    return resp
            except (httpx.HTTPStatusError, httpx.RequestError, httpx.TimeoutException) as exc:
                wait = BACKOFF_BASE ** attempt + random.uniform(0, 1)
                logger.warning(f"[{self.name}] {exc!r} on {url} – retrying in {wait:.1f}s (attempt {attempt})")
                await asyncio.sleep(wait)
        logger.error(f"[{self.name}] Failed after {MAX_RETRIES} attempts: {url}")
        return None

    async def fetch_json(self, url: str, headers: dict | None = None) -> dict | list | None:
        hdrs = headers or self.default_headers()
        hdrs["Accept"] = "application/json"
        resp = await self.fetch(url, headers=hdrs)
        if resp is not None:
            try:
                return resp.json()
            except Exception:
                logger.error(f"[{self.name}] JSON decode failed for {url}")
        return None

    # ── abstract interface ───────────────────────────────────────────

    @abstractmethod
    async def scrape(self) -> list[dict]:
        """Return a list of job dicts ready for database.upsert_jobs()."""
        ...
