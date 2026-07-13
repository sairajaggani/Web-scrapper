"""
Storage layer.

- SQLite (data/dedup.db): the source of truth for "have we already recorded
  this job?" Keyed on the API's own `id` field, which is a real unique key
  (confirmed from live capture) — no need for a derived hash.
- Daily JSONL (data/jobs_YYYY-MM-DD.jsonl): one JSON object per line, one
  file per calendar day. This is the machine-readable artifact your
  auto-email script should consume.
- Daily Markdown (data/jobs_YYYY-MM-DD.md): human-readable companion for
  quick review. Generated from the same records — NOT the source of truth.
"""
import json
import sqlite3
import datetime
import config


def init_db() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS seen_jobs (
            job_id TEXT PRIMARY KEY,
            title TEXT,
            recorded_at TEXT
        )
        """
    )
    conn.commit()
    return conn


def is_seen(conn: sqlite3.Connection, job_id: str) -> bool:
    cur = conn.execute("SELECT 1 FROM seen_jobs WHERE job_id = ?", (job_id,))
    return cur.fetchone() is not None


def mark_seen(conn: sqlite3.Connection, job_id: str, title: str) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO seen_jobs (job_id, title, recorded_at) VALUES (?, ?, ?)",
        (job_id, title, datetime.datetime.utcnow().isoformat()),
    )
    conn.commit()


def _today_str() -> str:
    return datetime.date.today().isoformat()


def append_jsonl(record: dict) -> None:
    path = config.jsonl_path_for_date(_today_str())
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def append_md(record: dict) -> None:
    path = config.md_path_for_date(_today_str())
    posted = datetime.datetime.utcfromtimestamp(record["ts"]).strftime("%Y-%m-%d %H:%M UTC") if record.get("ts") else "unknown"
    scraped_at = record.get("scraped_at", "")

    block = (
        f"## {record.get('title', 'Untitled')}\n\n"
        f"- **Job ID:** {record.get('id')}\n"
        f"- **Location:** {record.get('loc')}\n"
        f"- **Contract:** {record.get('contract')}\n"
        f"- **Work pref:** {record.get('work_pref')}\n"
        f"- **Visas:** {record.get('visas')}\n"
        f"- **Posted:** {posted}\n"
        f"- **Recruiter email:** {record.get('recruiter_email')}\n"
        f"- **Scraped at:** {scraped_at}\n\n"
        f"**Description:**\n\n```\n{record.get('desc', '').strip()}\n```\n\n"
        f"---\n\n"
    )
    # Write a header once per new file
    is_new_file = not config.os.path.exists(path)
    with open(path, "a", encoding="utf-8") as f:
        if is_new_file:
            f.write(f"# Job scrape — {_today_str()}\n\n")
        f.write(block)
