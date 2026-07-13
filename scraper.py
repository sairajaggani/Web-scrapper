"""
A single scrape cycle:
  1. For each keyword, call search-jobs (with a random delay between calls).
  2. Filter each returned stub (contract allowlist + <24h freshness).
  3. Skip anything already in the dedup ledger.
  4. For new candidates, call get-job (throttled, capped per cycle) to pull
     the full description + recruiter email.
  5. Persist to SQLite ledger + daily JSONL + daily Markdown.

This module has no scheduling logic — scheduler.py calls run_cycle() at
randomized intervals. Keeping them separate makes both independently
testable (you can `python scraper.py` for a single one-off run).
"""
import datetime
import logging
import random
import time

import api_client
import config
import filters
import storage

logger = logging.getLogger("hiring42.scraper")


def _sleep_jitter():
    delay = random.uniform(config.MIN_DELAY_SEC, config.MAX_DELAY_SEC)
    logger.debug("Sleeping %.1fs before next request", delay)
    time.sleep(delay)


def run_cycle() -> dict:
    """Runs one full scrape cycle. Returns a summary dict for logging."""
    conn = storage.init_db()
    summary = {"searched_keywords": 0, "candidates_seen": 0, "filtered_out": 0,
               "already_seen": 0, "new_saved": 0, "detail_fetch_failures": 0}

    keywords = list(config.KEYWORDS)
    random.shuffle(keywords)

    detail_fetches_used = 0

    for keyword in keywords:
        logger.info("Searching keyword=%r", keyword)
        stubs = api_client.search_jobs(keyword)
        summary["searched_keywords"] += 1
        _sleep_jitter()

        for stub in stubs:
            if detail_fetches_used >= config.MAX_DETAIL_FETCHES_PER_CYCLE:
                logger.info(
                    "Reached MAX_DETAIL_FETCHES_PER_CYCLE=%d for this cycle; "
                    "remaining candidates will be picked up next cycle.",
                    config.MAX_DETAIL_FETCHES_PER_CYCLE,
                )
                break

            summary["candidates_seen"] += 1
            job_id = stub.get("id")

            passed, reason = filters.passes_filters(stub)
            if not passed:
                summary["filtered_out"] += 1
                logger.debug("Filtered out id=%s: %s", job_id, reason)
                continue

            if storage.is_seen(conn, job_id):
                summary["already_seen"] += 1
                continue

            _sleep_jitter()
            detail = api_client.get_job(job_id)
            detail_fetches_used += 1

            if detail is None:
                summary["detail_fetch_failures"] += 1
                logger.warning("get-job failed for id=%s; will retry next cycle (not marked seen)", job_id)
                continue

            record = {
                "id": detail.get("id", job_id),
                "title": detail.get("title", stub.get("title")),
                "loc": detail.get("loc", stub.get("loc")),
                "city": detail.get("city"),
                "state": detail.get("state"),
                "country": detail.get("country"),
                "contract": detail.get("contract", stub.get("contract")),
                "work_pref": detail.get("work_pref", stub.get("work_pref")),
                "visas": detail.get("visas", stub.get("visas")),
                "exp": detail.get("exp", stub.get("exp")),
                "ts": detail.get("ts", stub.get("ts")),
                "recruiter_email": detail.get("uid", stub.get("uid")),
                "src": detail.get("src"),
                "src_id": detail.get("src_id"),
                "status": detail.get("status"),
                "desc": detail.get("desc", ""),
                "scraped_at": datetime.datetime.utcnow().isoformat() + "Z",
            }

            storage.append_jsonl(record)
            storage.append_md(record)
            storage.mark_seen(conn, job_id, record["title"])
            summary["new_saved"] += 1
            logger.info("Saved new job id=%s title=%r", job_id, record["title"])

        if detail_fetches_used >= config.MAX_DETAIL_FETCHES_PER_CYCLE:
            break

    conn.close()
    logger.info("Cycle summary: %s", summary)
    return summary


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    run_cycle()
