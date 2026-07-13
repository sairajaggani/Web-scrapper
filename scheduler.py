"""
Long-running scheduler daemon.

Design: for each rolling WINDOW_HOURS window, pick a random N in
[RUNS_PER_WINDOW_MIN, RUNS_PER_WINDOW_MAX], generate N random offsets within
the window, sort them, and sleep-then-run at each one. Then repeat for the
next window. This avoids both a naive fixed-interval cron (predictable,
easier to fingerprint) and clock drift from stacking sleep() calls.

Run this with:
    python scheduler.py

For production use on macOS, wrap this in a launchd plist or just run it
inside a `screen`/`tmux` session — see README.md.
"""
import datetime
import logging
import random
import time

import config
import scraper

logger = logging.getLogger("hiring42.scheduler")


def _plan_window(window_start: datetime.datetime) -> list[datetime.datetime]:
    n_runs = random.randint(config.RUNS_PER_WINDOW_MIN, config.RUNS_PER_WINDOW_MAX)
    window_seconds = config.WINDOW_HOURS * 3600
    offsets = sorted(random.uniform(0, window_seconds) for _ in range(n_runs))
    times = [window_start + datetime.timedelta(seconds=off) for off in offsets]
    logger.info(
        "Planned %d runs for window starting %s: %s",
        n_runs, window_start.isoformat(),
        [t.strftime("%H:%M:%S") for t in times],
    )
    return times


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(config.LOG_PATH),
        ],
    )
    logger.info("Scheduler starting. Data dir: %s", config.DATA_DIR)

    while True:
        window_start = datetime.datetime.now()
        run_times = _plan_window(window_start)

        for run_time in run_times:
            now = datetime.datetime.now()
            wait_seconds = (run_time - now).total_seconds()
            if wait_seconds > 0:
                logger.info("Sleeping %.0fs until next run at %s", wait_seconds, run_time.strftime("%H:%M:%S"))
                time.sleep(wait_seconds)

            logger.info("Starting scrape cycle at %s", datetime.datetime.now().isoformat())
            try:
                scraper.run_cycle()
            except Exception:
                logger.exception("Scrape cycle raised an unhandled exception; continuing to next scheduled run.")

        # Loop back to plan the next window, anchored to when this one
        # actually ended (not a fixed add, to avoid compounding drift).
        logger.info("Window complete. Planning next window.")


if __name__ == "__main__":
    main()
