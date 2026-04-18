"""
Discord scraper.
- If DISCORD_BOT_TOKEN is set in .env → reads channels from configured servers via API
- Fallback: Bing RSS search for discord project posts
"""
import asyncio
import hashlib
import logging
import re
from urllib.parse import quote_plus, urlparse

import httpx
from bs4 import BeautifulSoup

from .base import BaseScraper
from config import DISCORD_BOT_TOKEN, DISCORD_GOOGLE_QUERIES

logger = logging.getLogger("scraper.discord")

PAY_PATTERN = re.compile(
    r"\$[\d,]+(?:\s*[-–/]\s*\$?[\d,]+)?(?:\s*/\s*(?:hr|hour|mo|month|yr|year|week|project|fixed))?",
    re.IGNORECASE,
)

HIRING_SIGNALS = re.compile(
    r"need\s+(a\s+)?developer|looking\s+for|build\s+me|hiring|freelance|"
    r"project\s+available|website\s+needed|app\s+needed|need\s+someone\s+to\s+build|"
    r"budget|paying|\$\d+",
    re.IGNORECASE,
)


class DiscordScraper(BaseScraper):
    name = "discord"

    async def scrape(self) -> list[dict]:
        all_jobs: list[dict] = []

        if DISCORD_BOT_TOKEN:
            try:
                bot_results = await self._scrape_via_bot()
                all_jobs.extend(bot_results)
            except Exception as exc:
                logger.error(f"Discord bot scrape failed: {exc!r}")
        else:
            logger.warning("Discord: no DISCORD_BOT_TOKEN set")

        # Fallback: Bing search for Discord posts
        for query in DISCORD_GOOGLE_QUERIES:
            try:
                results = await self._search_bing(query)
                all_jobs.extend(results)
                await asyncio.sleep(2)
            except Exception as exc:
                logger.warning(f"Discord Bing search failed: {exc!r}")

        # Deduplicate
        seen: set[str] = set()
        unique: list[dict] = []
        for j in all_jobs:
            key = j.get("url", "") or j.get("external_id", "")
            if key not in seen:
                seen.add(key)
                unique.append(j)

        logger.info(f"Discord: found {len(unique)} results")
        return unique

    async def _scrape_via_bot(self) -> list[dict]:
        """Use Discord bot token to read messages from servers via httpx."""
        headers = {
            "Authorization": f"Bot {DISCORD_BOT_TOKEN}",
            "Content-Type": "application/json",
        }
        results: list[dict] = []

        async with httpx.AsyncClient(timeout=15, headers=headers) as client:
            # Get guilds
            resp = await client.get("https://discord.com/api/v10/users/@me/guilds")
            if resp.status_code != 200:
                logger.warning(f"Discord API guilds failed: {resp.status_code} {resp.text[:200]}")
                return []
            guilds = resp.json()

            for guild in guilds[:10]:
                guild_id = guild["id"]
                guild_name = guild.get("name", "")

                # Get channels
                resp = await client.get(f"https://discord.com/api/v10/guilds/{guild_id}/channels")
                if resp.status_code != 200:
                    continue
                channels = resp.json()

                # Filter text channels with relevant names
                target_channels = [
                    ch for ch in channels
                    if ch.get("type") == 0 and any(
                        kw in (ch.get("name", "") or "").lower()
                        for kw in ["hire", "job", "freelance", "project", "gig",
                                   "work", "commission", "request", "looking-for",
                                   "dev", "build", "outsource"]
                    )
                ]

                for channel in target_channels[:5]:
                    ch_id = channel["id"]
                    ch_name = channel.get("name", "")

                    resp = await client.get(
                        f"https://discord.com/api/v10/channels/{ch_id}/messages?limit=50"
                    )
                    if resp.status_code != 200:
                        continue
                    messages = resp.json()

                    for msg in messages:
                        content = msg.get("content", "")
                        if not content or len(content) < 30:
                            continue
                        if not HIRING_SIGNALS.search(content):
                            continue

                        author = msg.get("author", {}).get("username", "")
                        msg_id = msg.get("id", "")
                        msg_url = f"https://discord.com/channels/{guild_id}/{ch_id}/{msg_id}"
                        pay_match = PAY_PATTERN.search(content)

                        results.append({
                            "source": "discord",
                            "external_id": msg_id or hashlib.md5(content[:200].encode()).hexdigest(),
                            "title": content[:200].strip(),
                            "company": f"{author} ({guild_name}/#{ch_name})",
                            "description": content[:2000],
                            "pay": pay_match.group(0) if pay_match else "",
                            "job_type": "Freelance",
                            "url": msg_url,
                            "tags": ["discord", guild_name],
                        })

                    await asyncio.sleep(0.5)

        return results

    async def _search_bing(self, query: str) -> list[dict]:
        """Bing RSS search for Discord-related project posts."""
        encoded = quote_plus(query)
        url = f"https://www.bing.com/search?format=rss&q={encoded}&count=15&mkt=en-US&setlang=en"

        resp = await self.fetch(url)
        if not resp:
            return []

        soup = BeautifulSoup(resp.text, "xml")
        results: list[dict] = []

        for item in soup.find_all("item")[:15]:
            try:
                title = item.find("title").get_text(strip=True) if item.find("title") else ""
                link = item.find("link").get_text(strip=True) if item.find("link") else ""
                snippet = item.find("description").get_text(strip=True) if item.find("description") else ""

                if not link or not link.startswith("http") or "bing.com" in link:
                    continue
                if not title:
                    continue
                # Only keep results related to Discord or freelance
                combined = f"{title} {snippet}".lower()
                if "discord" not in combined and "freelanc" not in combined:
                    continue

                pay_match = PAY_PATTERN.search(f"{title} {snippet}")
                ext_id = hashlib.md5(link.encode()).hexdigest()

                results.append({
                    "source": "discord",
                    "external_id": ext_id,
                    "title": title[:200].strip(),
                    "company": urlparse(link).hostname or "Discord",
                    "description": f"{title}\n{snippet}".strip()[:2000],
                    "pay": pay_match.group(0) if pay_match else "",
                    "job_type": "Freelance",
                    "url": link,
                    "tags": ["discord", "web_search"],
                })
            except Exception:
                continue

        return results
