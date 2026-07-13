"""
Central configuration for the hiring42.com scraper.
Tune everything here — no magic numbers elsewhere in the codebase.
"""
import os

# ---- API endpoints (discovered via browser DevTools, 2026-07-09) ----
SEARCH_URL = "https://lsaxfnc3jg.execute-api.ap-south-1.amazonaws.com/Prod/search-jobs"
DETAIL_URL = "https://m9l0gpbw58.execute-api.ap-south-1.amazonaws.com/Prod/get-job"
ORIGIN = "https://www.hiring42.com"
REFERER = "https://www.hiring42.com/"

# ---- Role relevance: one search-jobs call fired per keyword per cycle ----
KEYWORDS = [
    "java developer",
    "full stack developer",
    "software developer",
]

# ---- Contract-type allowlist (safe        ed is excluded) ----
ALLOWED_CONTRACTS = {"c2c", "c2h"}

# ---- Freshness filter ----
MAX_AGE_HOURS = 24

# ---- Politeness / anti-detection throttling ----
# Delay between individual HTTP calls (search calls and detail calls alike).
MIN_DELAY_SEC = 4.0
MAX_DELAY_SEC = 12.0

# Cap on how many NEW job detail calls (get-job) we make in a single cycle.
# This is your "3-4 at a time" requirement — applied to detail fetches, since
# search-jobs itself returns a list, not individual jobs (see README).
MAX_DETAIL_FETCHES_PER_CYCLE = 4

# ---- Scheduling: N random runs within a rolling window ----
WINDOW_HOURS = 8
RUNS_PER_WINDOW_MIN = 7
RUNS_PER_WINDOW_MAX = 9

# ---- HTTP behaviour ----
REQUEST_TIMEOUT_SEC = 15
MAX_RETRIES = 3
RETRY_BACKOFF_BASE_SEC = 3.0

# ---- Paths ----
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "dedup.db")
DEVICE_ID_PATH = os.path.join(DATA_DIR, "device_id.txt")
LOG_PATH = os.path.join(DATA_DIR, "scraper.log")

os.makedirs(DATA_DIR, exist_ok=True)


def jsonl_path_for_date(date_str: str) -> str:
    return os.path.join(DATA_DIR, f"jobs_{date_str}.jsonl")


def md_path_for_date(date_str: str) -> str:
    return os.path.join(DATA_DIR, f"jobs_{date_str}.md")
