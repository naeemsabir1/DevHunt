"""
Daily Curation Pipeline.
Orchestrates: Scrape → Email Extract → AI Score → Filter → Curate 20/day.
"""
import asyncio
import logging
import json
from datetime import date, datetime, timezone

import config
import database
from parser import enrich_job
from scrapers import ALL_SCRAPERS
from email_finder import process_emails
from ai_scorer import score_jobs_batch

logger = logging.getLogger("curator")


async def run_full_pipeline():
    """
    Full daily pipeline:
    1. Scrape all sources
    2. Extract emails for new jobs
    3. AI-score unscored jobs
    4. Curate top 20 for today
    """
    logger.info("=" * 60)
    logger.info("STARTING FULL CURATION PIPELINE")
    logger.info("=" * 60)

    # ── Step 1: Scrape ──────────────────────────────────────────────
    logger.info("[1/4] Scraping all sources...")
    tasks = [cls().scrape() for cls in ALL_SCRAPERS]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    total_new = 0
    for i, result in enumerate(results):
        name = ALL_SCRAPERS[i].name
        if isinstance(result, Exception):
            logger.error(f"  X {name} raised: {result!r}")
            continue
        enriched = [enrich_job(j) for j in result]
        inserted = await database.upsert_jobs(enriched)
        logger.info(f"  + {name}: {len(enriched)} scraped, {inserted} new")
        total_new += inserted

    logger.info(f"  Total new jobs inserted: {total_new}")

    # ── Step 2: Email extraction ────────────────────────────────────
    logger.info("[2/4] Extracting emails...")
    unprocessed = await database.get_jobs_without_email(limit=300)
    if unprocessed:
        email_updates = await process_emails(unprocessed)
        if email_updates:
            await database.update_emails_bulk(email_updates)
            logger.info(f"  Emails found for {len(email_updates)} jobs")
    else:
        logger.info("  No new jobs need email extraction")

    # ── Step 3: AI scoring ──────────────────────────────────────────
    logger.info("[3/4] AI scoring unscored jobs...")
    unscored = await database.get_unscored_jobs(limit=50)
    if unscored:
        scored_results = await score_jobs_batch(unscored)
        # Build bulk update tuples
        bulk_updates = []
        for job_id, score_data in scored_results:
            bulk_updates.append((
                score_data.get("score", 0),
                score_data.get("verdict", ""),
                score_data.get("reason", ""),
                json.dumps(score_data.get("skills_match", [])),
                score_data.get("estimated_pay", ""),
                json.dumps(score_data.get("red_flags", [])),
                datetime.now(timezone.utc).isoformat(),
                job_id,
            ))
        if bulk_updates:
            await database.update_ai_scores_bulk(bulk_updates)
            logger.info(f"  Scored {len(bulk_updates)} jobs")
    else:
        logger.info("  No unscored jobs remaining")

    # ── Step 4: Curate top 20 ──────────────────────────────────────
    logger.info("[4/4] Curating today's top picks...")
    await _curate_daily()

    logger.info("=" * 60)
    logger.info("PIPELINE COMPLETE")
    logger.info("=" * 60)


async def _curate_daily():
    """Select today's 20 best jobs: 10 with emails + 10 with apply links."""
    today = date.today().isoformat()

    # Clear old curation
    await database.clear_old_curation()

    # Get all scored jobs above threshold
    candidates = await database.get_top_scored_jobs(
        min_score=config.AI_SCORE_THRESHOLD,
        limit=200,
    )

    if not candidates:
        # Fallback: if no jobs meet threshold, lower it
        logger.warning("  No jobs above threshold, lowering to score >= 4")
        candidates = await database.get_top_scored_jobs(min_score=4, limit=200)

    if not candidates:
        logger.warning("  No scored jobs available for curation")
        return

    # Split into jobs with emails and without
    with_email = [j for j in candidates if j.get("email") and j.get("contact_method") != "apply_link"]
    without_email = [j for j in candidates if not j.get("email") or j.get("contact_method") == "apply_link"]

    # Pick up to DAILY_EMAIL_LIMIT with emails, rest from apply-link jobs
    email_picks = with_email[:config.DAILY_EMAIL_LIMIT]
    remaining_slots = config.DAILY_CURATED_LIMIT - len(email_picks)
    apply_picks = without_email[:remaining_slots]

    # If we don't have enough email jobs, fill with more apply jobs
    if len(email_picks) + len(apply_picks) < config.DAILY_CURATED_LIMIT:
        extra_needed = config.DAILY_CURATED_LIMIT - len(email_picks) - len(apply_picks)
        extra = without_email[remaining_slots:remaining_slots + extra_needed]
        apply_picks.extend(extra)

    all_picks = email_picks + apply_picks
    if not all_picks:
        logger.warning("  No jobs to curate")
        return

    job_ids = [j["id"] for j in all_picks]
    await database.mark_curated(job_ids, today)

    email_count = len(email_picks)
    apply_count = len(apply_picks)
    logger.info(f"  Curated {len(all_picks)} jobs for {today}: {email_count} with contact, {apply_count} apply-only")
