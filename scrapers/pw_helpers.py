"""
Playwright helper that works on Windows.
Uses the SYNC Playwright API inside a background thread.
Forces WindowsProactorEventLoopPolicy so Playwright's internal
event-loop can spawn the Node.js driver subprocess.
"""
import asyncio
import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Any

logger = logging.getLogger("scraper.pw_helpers")

_executor = ThreadPoolExecutor(max_workers=2)


def _run_with_proactor(func: Callable[[], Any]) -> Any:
    """
    Wrapper that ensures the thread uses ProactorEventLoopPolicy on Windows
    before Playwright's sync API creates its internal event-loop.
    """
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    return func()


async def run_playwright_task(sync_func: Callable[[], Any]) -> Any:
    """
    Run *sync_func* (which should use playwright.sync_api) in a background
    thread so it doesn't block the async event loop and works on Windows.
    """
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        _executor, _run_with_proactor, sync_func
    )
