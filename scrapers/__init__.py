from .reddit import RedditScraper
from .nitter import NitterScraper
from .linkedin import LinkedInScraper
from .contra import ContraScraper
from .freelancermap import FreelancermapScraper
from .google_search import GoogleSearchScraper
from .craigslist import CraigslistScraper
from .hackernews import HackerNewsScraper
from .discord_scraper import DiscordScraper
from .remotive import RemotiveScraper
from .arbeitnow import ArbeitnowScraper
from .workingnomads import WorkingNomadsScraper
from .golangjobs import GolangJobsScraper

ALL_SCRAPERS = [
    GoogleSearchScraper,   # Facebook + Instagram + general (via Google)
    RedditScraper,
    NitterScraper,         # X/Twitter
    CraigslistScraper,
    HackerNewsScraper,
    DiscordScraper,
    LinkedInScraper,
    ContraScraper,
    FreelancermapScraper,
    RemotiveScraper,       # Remote dev jobs (free API)
    ArbeitnowScraper,      # EU/remote dev jobs (free API)
    WorkingNomadsScraper,  # Remote-only jobs (free API)
    GolangJobsScraper,     # Go developer jobs (RSS feed)
]
