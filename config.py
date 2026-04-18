"""
DevHunt – Configuration
All settings are centralized here. API keys loaded from .env
"""
import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "jobs.db")

# ── API Keys (from .env) ─────────────────────────────────────────────
NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY", "")
NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
NVIDIA_MODEL = os.getenv("NVIDIA_MODEL", "meta/llama-3.1-70b-instruct")
TWITTER_BEARER_TOKEN = os.getenv("TWITTER_BEARER_TOKEN", "")

# ── Scraping behaviour ──────────────────────────────────────────────
SCRAPE_INTERVAL_HOURS = 24            # full pipeline runs daily
REQUEST_TIMEOUT = 30                  # seconds per HTTP request
MAX_RETRIES = 2                       # exponential-backoff ceiling
BACKOFF_BASE = 2                      # base seconds for backoff
MIN_PAY = 250                         # minimum project budget ($)
DAILY_CURATED_LIMIT = 20              # jobs shown per day
DAILY_EMAIL_LIMIT = 10                # of those, how many must have emails
AI_SCORE_THRESHOLD = 5                # minimum AI score to curate
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
]

# ── Your profile (fed to AI scorer) ─────────────────────────────────
# Customize this in your .env file or edit directly here.
# This tells the AI what kind of projects to score highest for YOU.
USER_PROFILE = os.getenv("USER_PROFILE", """
Full-stack developer who uses AI-assisted coding tools.
Can build software projects quickly and to a high standard.

Skills: iOS apps (Swift/SwiftUI), Android apps (Kotlin/Java), React/React Native, Next.js,
Python, Node.js, full-stack web development, AI workflows/automation, chatbots, GPT integrations,
Shopify stores & themes, WordPress sites & plugins, SaaS applications, browser extensions,
app store publishing (Play Store & App Store), data scraping/automation, API development,
payment integrations (Stripe), database design, cloud deployment, UI/UX redesigns.

Looking for: short-term freelance PROJECTS (not full-time jobs or IT support).
Good projects: app builds, website builds, SaaS, e-commerce, redesigns, bug fixes,
AI integrations, chatbots, automation scripts, browser extensions, mobile apps,
Shopify/WordPress development, landing pages, dashboards, API work.
BAD projects: IT support, hardware repair, data entry, virtual assistant, content writing,
social media management, SEO-only, telemarketing, MLM, crypto scams.

Minimum budget: $250+. Prefers high-paying clients with clear project scope.
""")

# ── Reddit ──────────────────────────────────────────────────────────
REDDIT_SUBREDDITS = [
    # Core hiring subreddits
    "forhire",
    "freelance_forhire",
    "slavelabour",
    "jobbit",
    "hiring",
    "freelance",
    # Dev communities (people post project needs)
    "webdev",
    "androiddev",
    "iOSProgramming",
    "startups",
    "SideProject",
    "cofounder",
    "Entrepreneur",
    "smallbusiness",
    "indiehackers",
    # Niche dev communities
    "reactjs",
    "nextjs",
    "node",
    "Python",
    "shopify",
    "wordpress",
    "NoCode",
]
REDDIT_LIMIT = 50

# ── X / Twitter (API v2) ───────────────────────────────────────────
TWITTER_KEYWORDS = [
    # App/web development
    "need app built",
    "build me a website",
    "build me an app",
    "need a developer to build",
    "need website built",
    "need someone to build my app",
    "who can build me a website",
    "looking for developer to build",
    # Freelancer search
    "looking for freelancer",
    "hiring freelance developer",
    "need freelancer for project",
    "paying someone to build",
    # Specific tech
    "need react developer freelance",
    "need shopify developer",
    "need wordpress developer",
    "need mobile app developer",
    # AI/automation
    "need AI automation built",
    "build me a chatbot",
    "need GPT integration",
]

# ── LinkedIn ────────────────────────────────────────────────────────
LINKEDIN_KEYWORDS = [
    "freelance developer",
    "contract developer remote",
    "freelance web developer",
    "mobile app developer freelance",
    "React developer freelance",
    "full stack freelance",
    "freelance AI developer",
    "shopify developer freelance",
    "freelance python developer",
]

# ── Niche platforms ─────────────────────────────────────────────────
CONTRA_URL = "https://contra.com/opportunities"
FREELANCERMAP_URL = "https://www.freelancermap.com/projects"

# ── Job Board APIs (free, no auth) ──────────────────────────────────
REMOTIVE_API_URL = "https://remotive.com/api/remote-jobs"
ARBEITNOW_API_URL = "https://www.arbeitnow.com/api/job-board-api"
WORKINGNOMADS_API_URL = "https://www.workingnomads.co/api/exposed_jobs/"
GOLANGJOBS_RSS_URL = "https://golangprojects.com/rss.xml"

# ── Web Search (Bing RSS) ───────────────────────────────────────────
GOOGLE_SEARCH_QUERIES = [
    # Social media project posts
    'facebook "need developer" build app website freelance',
    'facebook "looking for freelancer" build website app',
    'facebook "hiring developer" freelance project',
    'instagram "need developer" freelance build app',
    # General project hunting
    '"need website built" freelance project budget',
    '"need app built" freelance developer',
    '"build me a website" freelance paying',
    '"looking for freelancer" build app project',
    '"need someone to build" app website',
    '"need shopify developer" OR "need wordpress developer" freelance',
    '"need mobile app" developer freelance build',
    '"need AI automation" OR "need chatbot built" freelance',
    '"need react developer" freelance project',
    '"build me an ecommerce" OR "build online store" developer',
    '"need SaaS built" OR "need dashboard built" developer freelance',
    '"need browser extension" developer build',
]
GOOGLE_RESULTS_PER_QUERY = 15

# ── Craigslist Gigs (INTERNATIONAL + US) ─────────────────────────────
CRAIGSLIST_CITIES = [
    # US Major Cities
    "newyork", "losangeles", "sfbay", "chicago", "seattle",
    "austin", "denver", "boston", "miami", "atlanta",
    "portland", "sandiego", "dallas", "houston", "philadelphia",
    "washingtondc", "minneapolis", "nashville", "raleigh", "detroit",
    # Canada (English)
    "toronto", "vancouver", "ottawa", "calgary", "montreal",
    # UK
    "london", "manchester", "edinburgh", "birmingham",
    # Australia
    "sydney", "melbourne", "brisbane", "perth",
    # Other English-speaking
    "dublin",
]
CRAIGSLIST_GIG_SECTIONS = ["cpg", "web"]  # computer gigs, web/info design

# ── Hacker News ──────────────────────────────────────────────────────
HN_SEARCH_QUERIES = [
    "freelancer seeking freelancer",
    "need developer build",
    "hiring freelance",
    "looking for developer project",
    "need app built",
    "freelance react developer",
    "build me a website",
    "looking for freelancer",
]
HN_RESULTS_LIMIT = 50

# ── Discord ──────────────────────────────────────────────────────────
DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN", "")
DISCORD_GOOGLE_QUERIES = [
    'discord "need developer" freelance project build',
    'discord "hiring developer" freelance app website',
    'discord "freelance developer" community projects gigs',
]

# ── Dashboard ───────────────────────────────────────────────────────
DASHBOARD_PAGE_SIZE = 50
HOST = "127.0.0.1"
PORT = 8000
