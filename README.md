# hiring42.com Job Scraper

Personal job-search automation: polls hiring42.com's internal search API for
roles matching your profile (Java/Full Stack/Backend/Software Developer),
filters for C2C/C2H contracts posted in the last 24 hours, dedupes against
previously seen jobs, and stores results as daily JSONL (for your
auto-email script) + Markdown (for human review).

## Setup

```bash
cd hiring42-scraper
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Run

**One-off test run** (single scrape cycle, prints to console):
```bash
python scraper.py
```

**Production daemon** (runs indefinitely, 7-9 randomized cycles per 8h window):
```bash
python scheduler.py
```

Keep this running long-term with `tmux`/`screen`, or as a background
service (see "Running as a background service" below).

## Architecture decisions (and why)

| Your original ask | What was built | Why |
|---|---|---|
| Scrape 3-4 "jobs" at a time | 3-4 `get-job` **detail** calls per cycle | The site's `search-jobs` API returns a list per call, not one job per request. "3-4 at a time" is enforced on the *detail-fetch* step (`MAX_DETAIL_FETCHES_PER_CYCLE` in `config.py`), which is the actual per-job network cost. |
| Store as txt/md/sheets | JSONL as source of truth, Markdown as a generated companion | You said the JSONL/MD files feed a downstream auto-email script. Free text requires re-parsing; JSONL is already structured. Don't remove the JSONL half of this even if you only read the `.md` files day to day. |
| Avoid bot detection | Direct API calls (no headless browser) + randomized delays + persistent `device_id` + realistic browser headers | The site's own frontend calls these two endpoints directly with no auth token beyond a device_id — mimicking that exactly is lower-footprint than driving a full browser, and the randomized delays avoid a metronomic request pattern. |
| Don't scrape repeats | SQLite ledger (`data/dedup.db`) keyed on the API's real `id` field | Confirmed from the live payload that `id` is a genuine unique key — no need for a derived hash. |

## Files

- `config.py` — all tunable parameters (keywords, contract allowlist, delays, schedule, paths)
- `api_client.py` — HTTP client for `search-jobs` and `get-job`
- `filters.py` — contract-type allowlist + 24h freshness check
- `storage.py` — SQLite dedup ledger, daily JSONL writer, daily Markdown writer
- `scraper.py` — one scrape cycle (searchable standalone: `python scraper.py`)
- `scheduler.py` — long-running daemon, randomized scheduling
- `data/` — created at runtime: `dedup.db`, `device_id.txt`, `scraper.log`, `jobs_YYYY-MM-DD.jsonl`, `jobs_YYYY-MM-DD.md`

## Output format (JSONL — one object per line)

```json
{"id": "Iv3xjD3Y", "title": "Java+ AWS Developer", "loc": "PHX, AZ", "city": "PHX", "state": "AZ", "country": "US", "contract": "C2C", "work_pref": "Onsite", "visas": "All", "exp": "", "ts": 1783641780, "recruiter_email": "c2c@egnitehr.com", "src": "nvoids", "src_id": "nvoids#3511396", "status": "active", "desc": "...full JD text...", "scraped_at": "2026-07-09T19:04:00Z"}
```

Your auto-email script should read `recruiter_email` and `desc` — those are
the two fields it needs. `ts` is Unix epoch seconds if you need to
re-sort or re-filter by age later.

## Known gaps / things I could not verify without a live run

1. **Pagination**: I haven't seen whether `search-jobs` paginates for
   high-volume keywords (e.g. "software developer" might return hundreds of
   results). Current code takes whatever the API returns in one call. If you
   notice a keyword is capped at some suspiciously round number (20, 50,
   100), tell me and I'll add pagination handling — I need to see the actual
   paginated response shape first (a `page`/`next_token`/`total` field) since
   I can't invent one from an example that showed only unpaginated results.
2. **`exp` field is inconsistent** (`"84"` vs `"8+"` — months vs. free text)
   — stored as-is, not used for filtering, since normalizing it reliably
   needs more sample data than I've seen.
3. **Network access**: this sandbox couldn't reach
   `execute-api.ap-south-1.amazonaws.com` to run a live integration test
   (outside its network allowlist). Everything here was verified with
   unit-level tests against the real sample payloads you provided — run
   `python scraper.py` once on your own machine before trusting the daemon
   unattended, and check `data/scraper.log` for the cycle summary.
4. **ToS/robots.txt**: I didn't review hiring42.com's Terms of Service. Since
   this hits an internal API rather than rendering pages, it's lower-impact
   than browser automation, but you should independently confirm this is
   consistent with the site's terms before running it unattended long-term.

## Running as a background service (macOS)

Simplest reliable option — `launchd`:

```bash
cat > ~/Library/LaunchAgents/com.hiring42.scraper.plist << 'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>com.hiring42.scraper</string>
    <key>ProgramArguments</key>
    <array>
        <string>/full/path/to/hiring42-scraper/venv/bin/python</string>
        <string>/full/path/to/hiring42-scraper/scheduler.py</string>
    </array>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key><true/>
    <key>StandardOutPath</key><string>/full/path/to/hiring42-scraper/data/launchd.out.log</string>
    <key>StandardErrorPath</key><string>/full/path/to/hiring42-scraper/data/launchd.err.log</string>
</dict>
</plist>
EOF
launchctl load ~/Library/LaunchAgents/com.hiring42.scraper.plist
```

Replace `/full/path/to/` with the actual absolute path. This auto-restarts
the daemon on crash and on machine reboot.
