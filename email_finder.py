"""
Email extraction module.
Tries to find contact emails from job descriptions and metadata.
Strategies:
  1. Regex email extraction from description text
  2. Reddit poster → DM link
  3. Company domain guessing (info@, careers@, hello@)
  4. mailto: link extraction
"""
import re
import logging

logger = logging.getLogger("email_finder")

# Robust email regex – matches most valid emails
EMAIL_RE = re.compile(
    r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}",
)

# Common throwaway / non-contact domains to skip
SKIP_DOMAINS = {
    "example.com", "test.com", "email.com", "domain.com",
    "yourcompany.com", "company.com", "placeholder.com",
    "sentry.io", "github.com", "gmail.com",  # gmail usually not a business contact
}

# Reddit username pattern in URLs
REDDIT_USER_RE = re.compile(r"reddit\.com/(?:u|user)/([a-zA-Z0-9_\-]+)")


def extract_email(job: dict) -> tuple[str, str]:
    """
    Extract an email and contact_method from a job dict.
    Returns (email_or_link, contact_method).
    contact_method is one of: 'email', 'reddit_dm', 'apply_link'
    """
    description = job.get("description", "") or ""
    title = job.get("title", "") or ""
    source = job.get("source", "") or ""
    url = job.get("url", "") or ""
    company = job.get("company", "") or ""
    text = f"{title} {description} {company}"

    # Strategy 1: Extract email from text
    emails = EMAIL_RE.findall(text)
    for em in emails:
        domain = em.split("@")[1].lower()
        if domain not in SKIP_DOMAINS and not domain.endswith(".png") and not domain.endswith(".jpg"):
            return em.lower(), "email"

    # Strategy 2: Reddit poster → DM link
    if "reddit" in source.lower():
        # Try to extract username from company field (Reddit scraper stores author there)
        author = company.strip()
        if author and author.startswith("u/"):
            author = author[2:]
        if author and author not in ("", "[deleted]", "AutoModerator"):
            dm_link = f"https://www.reddit.com/message/compose/?to={author}"
            return dm_link, "reddit_dm"

        # Try from URL
        m = REDDIT_USER_RE.search(url)
        if m:
            dm_link = f"https://www.reddit.com/message/compose/?to={m.group(1)}"
            return dm_link, "reddit_dm"

    # Strategy 3: Company domain guess
    if company and "." not in company:
        # Simple company name → domain heuristic
        slug = re.sub(r"[^a-z0-9]", "", company.lower())
        if len(slug) >= 3:
            guessed = f"info@{slug}.com"
            # Only return this for structured sources (Adzuna, LinkedIn, Remotive)
            if source in ("adzuna", "linkedin", "remotive"):
                return guessed, "email"

    return "", "apply_link"


async def process_emails(jobs: list[dict]) -> list[tuple]:
    """
    Process a batch of jobs and return list of (email, contact_method, job_id).
    """
    updates = []
    for job in jobs:
        email, method = extract_email(job)
        if email:
            updates.append((email, method, job["id"]))
    logger.info(f"Email extraction: found contacts for {len(updates)}/{len(jobs)} jobs")
    return updates
