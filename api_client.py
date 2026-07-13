"""
Thin HTTP client for hiring42.com's two internal API Gateway endpoints.

Design notes:
- No headless browser needed: these are plain JSON POST endpoints with no
  auth token, just a client-generated device_id. Using requests directly is
  both simpler and lower-footprint than driving Playwright for this.
- device_id is generated once and persisted to disk so this "client" looks
  consistent across runs, rather than minting a new device on every process
  start (which itself can look like fingerprint-cycling/bot behaviour).
"""
import json
import logging
import time
import uuid
import requests

import config

logger = logging.getLogger("hiring42.api")

_HEADERS = {
    "accept": "*/*",
    "accept-language": "en-US,en;q=0.9",
    "content-type": "application/json",
    "origin": config.ORIGIN,
    "referer": config.REFERER,
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36"
    ),
}


def _get_device_id() -> str:
    if config.os.path.exists(config.DEVICE_ID_PATH):
        with open(config.DEVICE_ID_PATH, "r") as f:
            device_id = f.read().strip()
            if device_id:
                return device_id
    device_id = str(uuid.uuid4())
    with open(config.DEVICE_ID_PATH, "w") as f:
        f.write(device_id)
    return device_id


DEVICE_ID = _get_device_id()

_session = requests.Session()
_session.headers.update(_HEADERS)


def _post_with_retry(url: str, payload: dict) -> dict | None:
    last_exc = None
    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            resp = _session.post(url, json=payload, timeout=config.REQUEST_TIMEOUT_SEC)
            if resp.status_code == 200:
                return resp.json()
            logger.warning(
                "Non-200 response (%s) from %s on attempt %d: %s",
                resp.status_code, url, attempt, resp.text[:300],
            )
        except (requests.RequestException, json.JSONDecodeError) as exc:
            last_exc = exc
            logger.warning("Request error on attempt %d for %s: %s", attempt, url, exc)

        if attempt < config.MAX_RETRIES:
            backoff = config.RETRY_BACKOFF_BASE_SEC * attempt
            time.sleep(backoff)

    logger.error("All %d attempts failed for %s. Last error: %s", config.MAX_RETRIES, url, last_exc)
    return None


def search_jobs(keyword: str) -> list[dict]:
    """
    Calls the search-jobs endpoint for a single keyword.
    Returns a list of job stub dicts (id, title, loc, contract, ts, uid, ...).
    Returns [] on failure (logged) so a single bad call doesn't kill the cycle.
    """
    payload = {
        "search_type": "text",
        "search_value": keyword,
        "scope": "all",
        "uid": None,
        "use_case": "search",
        "requester_uid": None,
        "device_id": DEVICE_ID,
    }
    data = _post_with_retry(config.SEARCH_URL, payload)
    if data is None:
        return []

    # Defensive parsing: API may return a bare list, or wrap it under a key.
    # Confirmed shape from live capture: bare list of job-stub dicts.
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("results", "jobs", "items", "data"):
            if key in data and isinstance(data[key], list):
                return data[key]
    logger.warning("Unrecognized search-jobs response shape for keyword=%r: %s", keyword, str(data)[:300])
    return []


def get_job(job_id: str) -> dict | None:
    """
    Calls the get-job endpoint for full job detail (desc, dedupe_key, etc).
    Returns None on failure.
    """
    payload = {"job_id": job_id}
    data = _post_with_retry(config.DETAIL_URL, payload)
    if data is None:
        return None

    # Confirmed shape: a single dict (sometimes wrapped in a 1-item list per
    # the sample capture) — handle both.
    if isinstance(data, list):
        return data[0] if data else None
    if isinstance(data, dict):
        return data
    return None
