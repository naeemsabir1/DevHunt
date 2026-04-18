"""
DevHunt – FastAPI application.
Serves the AI-curated dashboard and exposes JSON APIs.
Runs the full curation pipeline daily + on-demand refresh.
"""
import asyncio
import json
import logging
from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI, Request, Query
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from apscheduler.schedulers.asyncio import AsyncIOScheduler

import config
import database
from curator import run_full_pipeline

# ── Logging ──────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(name)-24s  %(levelname)-7s  %(message)s",
)
logger = logging.getLogger("portal")

# Track pipeline state so the UI can show status
_pipeline_running = False


# ── App lifecycle ────────────────────────────────────────────────────
scheduler = AsyncIOScheduler()


async def _run_pipeline_safe():
    global _pipeline_running
    if _pipeline_running:
        logger.info("Pipeline already running, skipping")
        return
    _pipeline_running = True
    try:
        await run_full_pipeline()
    except Exception as e:
        logger.error(f"Pipeline error: {e!r}")
    finally:
        _pipeline_running = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    await database.init_db()
    # Run first pipeline immediately in background
    asyncio.create_task(_run_pipeline_safe())
    # Schedule daily pipeline
    scheduler.add_job(_run_pipeline_safe, "interval", hours=config.SCRAPE_INTERVAL_HOURS)
    scheduler.start()
    logger.info(f"Scheduler started – full pipeline every {config.SCRAPE_INTERVAL_HOURS}h")
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="DevHunt", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


# ── Helper to parse JSON fields safely ───────────────────────────────
def _parse_job_for_template(job: dict) -> dict:
    """Parse JSON string fields back into lists for the template."""
    j = dict(job)
    for field in ("ai_skills", "ai_red_flags", "tags"):
        val = j.get(field, "")
        if isinstance(val, str) and val:
            try:
                j[field] = json.loads(val)
            except (json.JSONDecodeError, TypeError):
                j[field] = []
        elif not val:
            j[field] = []
    return j


# ── Dashboard (HTML) – curated daily view ────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    today = date.today().isoformat()
    curated = await database.get_curated_jobs(today)
    curated = [_parse_job_for_template(j) for j in curated]

    # Split into contact vs apply-only
    with_contact = [j for j in curated if j.get("email") and j.get("contact_method") != "apply_link"]
    apply_only = [j for j in curated if not j.get("email") or j.get("contact_method") == "apply_link"]

    total_db = await database.get_job_count()
    sources = await database.get_sources()

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "with_contact": with_contact,
            "apply_only": apply_only,
            "total_curated": len(curated),
            "total_db": total_db,
            "today": today,
            "sources": sources,
            "pipeline_running": _pipeline_running,
        },
    )


# ── All Jobs browser ────────────────────────────────────────────────
@app.get("/all", response_class=HTMLResponse)
async def all_jobs_page(
    request: Request,
    page: int = Query(1, ge=1),
    source: str = Query("", alias="source"),
    search: str = Query(""),
    job_type: str = Query("", alias="type"),
    category: str = Query("", alias="cat"),
):
    limit = config.DASHBOARD_PAGE_SIZE
    offset = (page - 1) * limit

    # Category-based filtering takes priority over raw source
    if category:
        jobs = await database.get_jobs_by_category(
            category=category, limit=limit, offset=offset,
            search=search or None,
        )
        total = await database.get_job_count_by_category(
            category=category, search=search or None,
        )
    else:
        jobs = await database.get_jobs(
            limit=limit, offset=offset,
            source=source or None, search=search or None, job_type=job_type or None,
        )
        total = await database.get_job_count(
            source=source or None, search=search or None, job_type=job_type or None,
        )

    jobs = [_parse_job_for_template(j) for j in jobs]
    sources = await database.get_sources()
    source_counts = await database.get_source_counts()
    total_pages = max(1, (total + limit - 1) // limit)

    return templates.TemplateResponse(
        "all_jobs.html",
        {
            "request": request,
            "jobs": jobs,
            "page": page,
            "total_pages": total_pages,
            "total": total,
            "sources": sources,
            "source_counts": source_counts,
            "current_source": source,
            "current_search": search,
            "current_type": job_type,
            "current_category": category,
        },
    )


# ── JSON API ─────────────────────────────────────────────────────────
@app.get("/api/curated")
async def api_curated():
    today = date.today().isoformat()
    curated = await database.get_curated_jobs(today)
    return JSONResponse({"jobs": curated, "date": today, "count": len(curated)})


@app.get("/api/jobs")
async def api_jobs(
    page: int = Query(1, ge=1),
    source: str = Query(""),
    search: str = Query(""),
    job_type: str = Query("", alias="type"),
):
    limit = config.DASHBOARD_PAGE_SIZE
    offset = (page - 1) * limit
    jobs = await database.get_jobs(
        limit=limit, offset=offset,
        source=source or None, search=search or None, job_type=job_type or None,
    )
    total = await database.get_job_count(
        source=source or None, search=search or None, job_type=job_type or None,
    )
    return JSONResponse({"jobs": jobs, "total": total, "page": page})


@app.get("/api/job/{job_id}")
async def api_job_detail(job_id: int):
    job = await database.get_job_by_id(job_id)
    if not job:
        return JSONResponse({"error": "Not found"}, status_code=404)
    return JSONResponse(_parse_job_for_template(job))


@app.post("/api/refresh")
async def trigger_refresh():
    """Manually trigger the full curation pipeline."""
    if _pipeline_running:
        return JSONResponse({"status": "already_running"})
    asyncio.create_task(_run_pipeline_safe())
    return JSONResponse({"status": "pipeline_started"})


@app.get("/api/status")
async def api_status():
    today = date.today().isoformat()
    curated_count = await database.get_curated_count(today)
    total = await database.get_job_count()
    return JSONResponse({
        "pipeline_running": _pipeline_running,
        "curated_today": curated_count,
        "total_jobs": total,
        "date": today,
    })


@app.get("/api/sources")
async def api_sources():
    sources = await database.get_sources()
    return JSONResponse({"sources": sources})


# ── Run ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app:app",
        host=config.HOST,
        port=config.PORT,
        reload=True,
    )
