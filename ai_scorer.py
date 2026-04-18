"""
AI Scoring Engine – uses NVIDIA NIM (OpenAI-compatible) to evaluate
job listings for legitimacy, relevance, and pay.
"""
import json
import logging
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from openai import OpenAI

import config

logger = logging.getLogger("ai_scorer")

_executor = ThreadPoolExecutor(max_workers=1)


def _get_client() -> OpenAI:
    return OpenAI(
        api_key=config.NVIDIA_API_KEY,
        base_url=config.NVIDIA_BASE_URL,
    )


SYSTEM_PROMPT = f"""You are a freelance project evaluator. You help a developer find legitimate, well-paying freelance SOFTWARE projects.

DEVELOPER PROFILE:
{config.USER_PROFILE}

YOUR TASK:
Evaluate the job/project listing below. Return ONLY a valid JSON object (no markdown, no explanation outside JSON) with these exact keys:

{{
  "score": <integer 1-10>,
  "verdict": "<APPLY|MAYBE|SKIP>",
  "reason": "<one sentence explaining your rating>",
  "red_flags": [<list of red flag strings, empty if none>],
  "estimated_pay": "<your estimate if pay is unclear, e.g. '$500-1000', or the stated pay>",
  "skills_match": [<list of matching skills from the developer's profile>]
}}

SCORING GUIDE:
- 9-10: Perfect match. Real SOFTWARE project, clear scope, good pay ($500+), legit client
- 7-8: Good match. Likely real software project, decent pay, some details may be vague
- 5-6: Okay. Software project but low pay, vague scope, or questionable legitimacy
- 3-4: Weak. Likely spam, MLM, "exposure" work, pay below $250, or barely software-related
- 1-2: Garbage. Scam, fake, completely irrelevant, OR non-software work

AUTOMATIC SCORE 1 (instant reject) for:
- IT support / helpdesk / tech support roles
- Hardware repair / computer fixing
- Data entry / virtual assistant work
- Content writing / social media management (unless building the tool)
- SEO-only work (unless building SEO software)
- Telemarketing / cold calling
- MLM / pyramid schemes / crypto scams
- Full-time employment (not freelance project)
- Any job from 2024 or older (we only want fresh 2025-2026 posts)

RED FLAGS to check:
- No budget/pay mentioned and description is vague
- "Work for exposure/equity only"
- Unrealistic scope for the budget
- Asks for money upfront
- Too good to be true
- Not a software development project

IMPORTANT: Return ONLY the JSON object. No other text."""


def _score_job_sync(job: dict) -> dict:
    """Sync function that calls NVIDIA NIM. Runs in thread pool."""
    client = _get_client()

    job_text = (
        f"TITLE: {job.get('title', '')}\n"
        f"COMPANY/POSTER: {job.get('company', '')}\n"
        f"SOURCE: {job.get('source', '')}\n"
        f"PAY: {job.get('pay', 'Not stated')}\n"
        f"TYPE: {job.get('job_type', '')}\n"
        f"DESCRIPTION: {job.get('description', '')[:1500]}\n"
        f"URL: {job.get('url', '')}"
    )

    try:
        response = client.chat.completions.create(
            model=config.NVIDIA_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Evaluate this listing:\n{job_text}"},
            ],
            temperature=0.3,
            max_tokens=500,
        )

        content = response.choices[0].message.content.strip()

        # Parse JSON from response (handle markdown code blocks)
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        content = content.strip()

        score_data = json.loads(content)

        # Validate and clamp score
        score_data["score"] = max(1, min(10, int(score_data.get("score", 5))))
        score_data.setdefault("verdict", "MAYBE")
        score_data.setdefault("reason", "")
        score_data.setdefault("red_flags", [])
        score_data.setdefault("estimated_pay", "")
        score_data.setdefault("skills_match", [])

        return score_data

    except json.JSONDecodeError as e:
        logger.warning(f"AI returned invalid JSON for job {job.get('id')}: {e}")
        return _fallback_score(job)
    except Exception as e:
        logger.error(f"AI scoring failed for job {job.get('id')}: {e}")
        return _fallback_score(job)


async def score_job(job: dict) -> dict:
    """Score a single job – runs sync client in thread pool."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, _score_job_sync, job)


def _fallback_score(job: dict) -> dict:
    """Simple heuristic scoring when AI is unavailable."""
    score = 5
    pay = job.get("pay", "")
    desc = job.get("description", "").lower()
    title = job.get("title", "").lower()
    combined = f"{title} {desc}"

    red_flags = []

    # Instant reject non-software work
    reject_keywords = [
        "it support", "tech support", "helpdesk", "hardware repair", "data entry",
        "virtual assistant", "content writing", "social media manager", "seo specialist",
        "telemarketing", "cold calling", "mlm", "pyramid", "crypto airdrop",
    ]
    for rk in reject_keywords:
        if rk in combined:
            return {
                "score": 1, "verdict": "SKIP",
                "reason": f"Non-software work detected: {rk}",
                "red_flags": [f"Contains '{rk}'"], "estimated_pay": pay or "Unknown",
                "skills_match": [],
            }

    # Boost for having pay info
    if pay and "$" in pay:
        score += 1
    # Boost for relevant dev keywords
    relevant = ["app", "website", "react", "python", "mobile", "ios", "android",
                "full stack", "freelance", "project", "build", "develop", "shopify",
                "wordpress", "saas", "api", "chatbot", "automation", "next.js",
                "ecommerce", "dashboard", "browser extension", "stripe"]
    matches = [k for k in relevant if k in combined]
    if matches:
        score += min(len(matches), 3)
    # Penalty for red flags
    if "exposure" in desc or "unpaid" in desc:
        score -= 3
        red_flags.append("May be unpaid/exposure work")
    if len(desc) < 50:
        score -= 1
        red_flags.append("Very short description")

    score = max(1, min(10, score))
    verdict = "APPLY" if score >= 7 else ("MAYBE" if score >= 5 else "SKIP")

    return {
        "score": score,
        "verdict": verdict,
        "reason": "Scored by heuristic (AI unavailable)",
        "red_flags": red_flags,
        "estimated_pay": pay or "Unknown",
        "skills_match": matches[:5],
    }


async def score_jobs_batch(jobs: list[dict]) -> list[tuple[int, dict]]:
    """
    Score a batch of jobs sequentially with delay to respect rate limits.
    """
    results = []

    if not config.NVIDIA_API_KEY:
        logger.warning("NVIDIA API key not set – using heuristic scoring")
        for job in jobs:
            score_data = _fallback_score(job)
            results.append((job["id"], score_data))
        return results

    ai_ok = 0
    for i, job in enumerate(jobs):
        try:
            score_data = await score_job(job)
            results.append((job["id"], score_data))
            if score_data.get("reason", "") != "Scored by heuristic (AI unavailable)":
                ai_ok += 1
            # 1.5s delay between calls to avoid 429
            if i < len(jobs) - 1:
                await asyncio.sleep(1.5)
        except Exception as e:
            logger.error(f"Batch scoring error for job {job.get('id')}: {e}")
            results.append((job["id"], _fallback_score(job)))

    logger.info(f"AI scoring: {ai_ok} AI-scored, {len(results)-ai_ok} heuristic, {len(results)}/{len(jobs)} total")
    return results
