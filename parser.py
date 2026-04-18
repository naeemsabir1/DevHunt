"""
Job parser – enriches raw scraped data with extracted pay, job type,
and cleaned descriptions using regex heuristics.
(Avoids heavy NLP deps; uses pattern matching for speed.)
"""
import re

# ── Pay extraction ───────────────────────────────────────────────────
PAY_PATTERNS = [
    # $50/hr, $50-100/hr, $50k-80k/yr
    re.compile(
        r"\$[\d,]+(?:k)?(?:\s*[-–to]+\s*\$?[\d,]+(?:k)?)?"
        r"(?:\s*/\s*(?:hr|hour|h|mo|month|yr|year|week|wk|day|project|fixed|annual))?",
        re.IGNORECASE,
    ),
    # €50/hr style
    re.compile(
        r"(?:€|EUR)\s?[\d.,]+(?:\s*[-–to]+\s*(?:€|EUR)?\s?[\d.,]+)?"
        r"(?:\s*/\s*(?:hr|hour|day|month|project))?",
        re.IGNORECASE,
    ),
    # "Budget: 500", "Rate: 50-80"
    re.compile(
        r"(?:budget|rate|salary|compensation|pay)[:\s]*\$?[\d,]+(?:\s*[-–]\s*\$?[\d,]+)?",
        re.IGNORECASE,
    ),
]

# ── Job type extraction ──────────────────────────────────────────────
TYPE_RULES = [
    (re.compile(r"\bfull[\s-]?time\b", re.I), "Full-Time"),
    (re.compile(r"\bpart[\s-]?time\b", re.I), "Part-Time"),
    (re.compile(r"\bcontract\b", re.I), "Contract"),
    (re.compile(r"\binternship\b", re.I), "Internship"),
    (re.compile(r"\bfreelance\b|\bgig\b|\bproject[- ]based\b", re.I), "Freelance"),
    (re.compile(r"\bremote\b", re.I), "Remote"),
]


def extract_pay(text: str) -> str:
    """Return the first pay/budget string found in *text*, or ''."""
    for pat in PAY_PATTERNS:
        m = pat.search(text)
        if m:
            return m.group(0).strip()
    return ""


def extract_job_type(text: str) -> str:
    """Return the most specific job-type label found, default 'Freelance'."""
    for pat, label in TYPE_RULES:
        if pat.search(text):
            return label
    return "Freelance"


def clean_description(desc: str, max_len: int = 500) -> str:
    """Collapse whitespace and truncate."""
    cleaned = re.sub(r"\s+", " ", desc).strip()
    if len(cleaned) > max_len:
        return cleaned[:max_len].rsplit(" ", 1)[0] + "…"
    return cleaned


def enrich_job(job: dict) -> dict:
    """
    Takes a raw job dict and fills in pay / job_type if missing,
    cleans the description.
    """
    combined_text = f"{job.get('title', '')} {job.get('description', '')}"

    if not job.get("pay"):
        job["pay"] = extract_pay(combined_text)

    if not job.get("job_type") or job["job_type"] == "Freelance":
        detected = extract_job_type(combined_text)
        if detected != "Freelance" or not job.get("job_type"):
            job["job_type"] = detected

    job["description"] = clean_description(job.get("description", ""))
    return job
