"""
SQLite database layer – async via aiosqlite.
Handles table creation, job upserts, AI scoring, email storage,
daily curation, and queries.
"""
import aiosqlite
import json
from datetime import datetime, timezone, date
from config import DB_PATH


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS jobs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source          TEXT    NOT NULL,
    external_id     TEXT    NOT NULL,
    title           TEXT,
    company         TEXT,
    description     TEXT,
    pay             TEXT,
    job_type        TEXT,
    url             TEXT    NOT NULL,
    tags            TEXT,
    scraped_at      TEXT    NOT NULL,
    email           TEXT    DEFAULT '',
    contact_method  TEXT    DEFAULT 'apply_link',
    ai_score        INTEGER DEFAULT 0,
    ai_verdict      TEXT    DEFAULT '',
    ai_reason       TEXT    DEFAULT '',
    ai_skills       TEXT    DEFAULT '',
    ai_estimated_pay TEXT   DEFAULT '',
    ai_red_flags    TEXT    DEFAULT '',
    ai_scored_at    TEXT    DEFAULT '',
    curated_date    TEXT    DEFAULT '',
    is_curated      INTEGER DEFAULT 0,
    UNIQUE(source, external_id)
);
"""

CREATE_INDEX_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_scraped_at ON jobs(scraped_at DESC);",
    "CREATE INDEX IF NOT EXISTS idx_curated ON jobs(curated_date, is_curated);",
    "CREATE INDEX IF NOT EXISTS idx_ai_score ON jobs(ai_score DESC);",
]

# Columns to add if migrating from old schema
MIGRATION_COLUMNS = [
    ("email", "TEXT DEFAULT ''"),
    ("contact_method", "TEXT DEFAULT 'apply_link'"),
    ("ai_score", "INTEGER DEFAULT 0"),
    ("ai_verdict", "TEXT DEFAULT ''"),
    ("ai_reason", "TEXT DEFAULT ''"),
    ("ai_skills", "TEXT DEFAULT ''"),
    ("ai_estimated_pay", "TEXT DEFAULT ''"),
    ("ai_red_flags", "TEXT DEFAULT ''"),
    ("ai_scored_at", "TEXT DEFAULT ''"),
    ("curated_date", "TEXT DEFAULT ''"),
    ("is_curated", "INTEGER DEFAULT 0"),
]


async def init_db():
    """Create the database and table if they don't exist. Auto-migrate."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(CREATE_TABLE_SQL)

        # Auto-migrate: add missing columns to existing table
        cursor = await db.execute("PRAGMA table_info(jobs)")
        existing = {row[1] for row in await cursor.fetchall()}
        for col_name, col_def in MIGRATION_COLUMNS:
            if col_name not in existing:
                await db.execute(f"ALTER TABLE jobs ADD COLUMN {col_name} {col_def}")

        # Create indexes after migration so columns exist
        for idx_sql in CREATE_INDEX_SQL:
            await db.execute(idx_sql)

        await db.commit()


async def upsert_jobs(jobs: list[dict]) -> int:
    """Bulk upsert. Returns count of newly inserted jobs."""
    inserted = 0
    async with aiosqlite.connect(DB_PATH) as db:
        for job in jobs:
            try:
                await db.execute(
                    """
                    INSERT INTO jobs (source, external_id, title, company, description,
                                     pay, job_type, url, tags, scraped_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job.get("source", ""),
                        job.get("external_id", ""),
                        job.get("title", ""),
                        job.get("company", ""),
                        job.get("description", ""),
                        job.get("pay", ""),
                        job.get("job_type", ""),
                        job.get("url", ""),
                        json.dumps(job.get("tags", [])),
                        datetime.now(timezone.utc).isoformat(),
                    ),
                )
                inserted += 1
            except aiosqlite.IntegrityError:
                continue
        await db.commit()
    return inserted


# ── Email / contact updates ─────────────────────────────────────────

async def update_email(job_id: int, email: str, contact_method: str):
    """Set extracted email and contact method for a job."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE jobs SET email = ?, contact_method = ? WHERE id = ?",
            (email, contact_method, job_id),
        )
        await db.commit()


async def update_emails_bulk(updates: list[tuple]):
    """Bulk update emails: list of (email, contact_method, job_id)."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executemany(
            "UPDATE jobs SET email = ?, contact_method = ? WHERE id = ?",
            updates,
        )
        await db.commit()


async def get_jobs_without_email(limit: int = 200) -> list[dict]:
    """Jobs that haven't had email extraction yet."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM jobs WHERE email = '' AND contact_method = 'apply_link' ORDER BY scraped_at DESC LIMIT ?",
            (limit,),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


# ── AI scoring ──────────────────────────────────────────────────────

async def update_ai_score(job_id: int, score_data: dict):
    """Save AI evaluation results for a job."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """UPDATE jobs SET ai_score = ?, ai_verdict = ?, ai_reason = ?,
               ai_skills = ?, ai_estimated_pay = ?, ai_red_flags = ?,
               ai_scored_at = ? WHERE id = ?""",
            (
                score_data.get("score", 0),
                score_data.get("verdict", ""),
                score_data.get("reason", ""),
                json.dumps(score_data.get("skills_match", [])),
                score_data.get("estimated_pay", ""),
                json.dumps(score_data.get("red_flags", [])),
                datetime.now(timezone.utc).isoformat(),
                job_id,
            ),
        )
        await db.commit()


async def update_ai_scores_bulk(updates: list[tuple]):
    """Bulk update AI scores: list of (score, verdict, reason, skills, est_pay, red_flags, scored_at, job_id)."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executemany(
            """UPDATE jobs SET ai_score = ?, ai_verdict = ?, ai_reason = ?,
               ai_skills = ?, ai_estimated_pay = ?, ai_red_flags = ?,
               ai_scored_at = ? WHERE id = ?""",
            updates,
        )
        await db.commit()


async def get_unscored_jobs(limit: int = 50) -> list[dict]:
    """Jobs that haven't been AI-scored yet."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM jobs WHERE ai_scored_at = '' ORDER BY scraped_at DESC LIMIT ?",
            (limit,),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


# ── Curation ────────────────────────────────────────────────────────

async def clear_old_curation():
    """Remove curation flags from all jobs."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE jobs SET is_curated = 0, curated_date = ''")
        await db.commit()


async def mark_curated(job_ids: list[int], curated_date: str):
    """Mark selected jobs as curated for a specific date."""
    async with aiosqlite.connect(DB_PATH) as db:
        placeholders = ",".join("?" for _ in job_ids)
        await db.execute(
            f"UPDATE jobs SET is_curated = 1, curated_date = ? WHERE id IN ({placeholders})",
            [curated_date] + job_ids,
        )
        await db.commit()


async def get_curated_jobs(curated_date: str | None = None) -> list[dict]:
    """Fetch today's curated jobs, split by contact method."""
    if curated_date is None:
        curated_date = date.today().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM jobs WHERE is_curated = 1 AND curated_date = ? ORDER BY ai_score DESC",
            (curated_date,),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def get_curated_count(curated_date: str | None = None) -> int:
    if curated_date is None:
        curated_date = date.today().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT COUNT(*) FROM jobs WHERE is_curated = 1 AND curated_date = ?",
            (curated_date,),
        )
        row = await cursor.fetchone()
        return row[0] if row else 0


async def get_top_scored_jobs(min_score: int = 7, limit: int = 100) -> list[dict]:
    """Get highest-scored jobs for curation selection."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM jobs WHERE ai_score >= ? ORDER BY ai_score DESC, scraped_at DESC LIMIT ?",
            (min_score, limit),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


# ── General queries ─────────────────────────────────────────────────

async def get_jobs(
    limit: int = 50,
    offset: int = 0,
    source: str | None = None,
    search: str | None = None,
    job_type: str | None = None,
) -> list[dict]:
    """Fetch jobs ordered by most recent, with optional filters."""
    query = "SELECT * FROM jobs WHERE 1=1"
    params: list = []

    if source:
        query += " AND source = ?"
        params.append(source)
    if job_type:
        query += " AND job_type = ?"
        params.append(job_type)
    if search:
        query += " AND (title LIKE ? OR description LIKE ? OR company LIKE ?)"
        wildcard = f"%{search}%"
        params.extend([wildcard, wildcard, wildcard])

    query += " ORDER BY scraped_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(query, params)
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def get_job_count(
    source: str | None = None,
    search: str | None = None,
    job_type: str | None = None,
) -> int:
    """Return total job count (for pagination)."""
    query = "SELECT COUNT(*) FROM jobs WHERE 1=1"
    params: list = []

    if source:
        query += " AND source = ?"
        params.append(source)
    if job_type:
        query += " AND job_type = ?"
        params.append(job_type)
    if search:
        query += " AND (title LIKE ? OR description LIKE ? OR company LIKE ?)"
        wildcard = f"%{search}%"
        params.extend([wildcard, wildcard, wildcard])

    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(query, params)
        row = await cursor.fetchone()
        return row[0] if row else 0


async def get_job_by_id(job_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None


async def get_sources() -> list[str]:
    """Return distinct source names currently in the DB."""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("SELECT DISTINCT source FROM jobs ORDER BY source")
        rows = await cursor.fetchall()
        return [r[0] for r in rows]


# Source → display category mapping
SOURCE_CATEGORY_MAP = {
    "facebook": "Facebook",
    "instagram": "Instagram",
    "x_twitter": "Twitter",
    "discord": "Discord",
    "google": "Google",
    "craigslist": "Craigslist",
    "hackernews": "Hacker News",
    "linkedin": "LinkedIn",
    "contra": "Contra",
    "freelancermap": "FreelancerMap",
    "remotive": "Remotive",
    "arbeitnow": "Arbeitnow",
    "workingnomads": "Working Nomads",
    "golangjobs": "Golang Jobs",
}


def _source_to_category(source: str) -> str:
    """Map a raw source string to its display category."""
    lower = source.lower()
    for key, label in SOURCE_CATEGORY_MAP.items():
        if key in lower:
            return label
    if "reddit" in lower:
        return "Reddit"
    return source.title()


async def get_source_counts() -> list[dict]:
    """Return [{category, count, sources}, ...] for the category tabs UI."""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("SELECT source, COUNT(*) as cnt FROM jobs GROUP BY source ORDER BY cnt DESC")
        rows = await cursor.fetchall()

    # Aggregate by display category
    category_data: dict[str, dict] = {}
    for source, count in rows:
        cat = _source_to_category(source)
        if cat not in category_data:
            category_data[cat] = {"category": cat, "count": 0, "sources": []}
        category_data[cat]["count"] += count
        category_data[cat]["sources"].append(source)

    # Sort by count descending
    return sorted(category_data.values(), key=lambda x: x["count"], reverse=True)


async def get_jobs_by_category(
    category: str,
    limit: int = 50,
    offset: int = 0,
    search: str | None = None,
) -> list[dict]:
    """Fetch jobs filtered by display category (maps to one or more source values)."""
    # Find all source values that belong to this category
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT DISTINCT source FROM jobs")
        all_sources = [r[0] for r in await cursor.fetchall()]

    matching_sources = [s for s in all_sources if _source_to_category(s) == category]
    if not matching_sources:
        return []

    placeholders = ",".join("?" for _ in matching_sources)
    query = f"SELECT * FROM jobs WHERE source IN ({placeholders})"
    params: list = list(matching_sources)

    if search:
        query += " AND (title LIKE ? OR description LIKE ? OR company LIKE ?)"
        wildcard = f"%{search}%"
        params.extend([wildcard, wildcard, wildcard])

    query += " ORDER BY scraped_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(query, params)
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def get_job_count_by_category(
    category: str,
    search: str | None = None,
) -> int:
    """Count jobs in a display category."""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("SELECT DISTINCT source FROM jobs")
        all_sources = [r[0] for r in await cursor.fetchall()]

    matching_sources = [s for s in all_sources if _source_to_category(s) == category]
    if not matching_sources:
        return 0

    placeholders = ",".join("?" for _ in matching_sources)
    query = f"SELECT COUNT(*) FROM jobs WHERE source IN ({placeholders})"
    params: list = list(matching_sources)

    if search:
        query += " AND (title LIKE ? OR description LIKE ? OR company LIKE ?)"
        wildcard = f"%{search}%"
        params.extend([wildcard, wildcard, wildcard])

    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(query, params)
        row = await cursor.fetchone()
        return row[0] if row else 0
