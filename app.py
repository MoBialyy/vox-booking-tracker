import os
import traceback
from datetime import datetime

import requests

from config import redact
from services import health
from services.coming_soon import check_coming_soon, load_coming_soon
from services.comparer import compare_snapshots, is_legacy
from services.discord import send_notification
from services.snapshot import CAIRO, bookable_dates, build_snapshot, today_cairo
from services.stats import record_change
from services.storage import load_snapshot, save_snapshot
from services.telegram import send_notification as send_telegram
from services.telegram_updates import check_updates, reply
from services.watch_cleanup import cleanup as cleanup_watchlists


# How often (in minutes) to check the coming-soon page.
COMING_SOON_EVERY = 10


def trigger_time():
    """
    Cairo time of the trigger that started this run, from GitHub's record
    of the run (the script itself starts 30-60 seconds later, so the
    clock can't be used). None when it can't be found, e.g. a local run:
    the caller then does a full scan, the safe choice.
    """

    run_id = os.getenv("GITHUB_RUN_ID")
    repo = os.getenv("GITHUB_REPOSITORY")
    token = os.getenv("GITHUB_TOKEN")

    if not (run_id and repo and token):
        return None

    try:

        response = requests.get(
            f"https://api.github.com/repos/{repo}/actions/runs/{run_id}",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
            },
            timeout=10,
        )

        response.raise_for_status()

        created = response.json()["created_at"].replace("Z", "+00:00")

        return datetime.fromisoformat(created).astimezone(CAIRO)

    except Exception as e:

        print(f"Could not read the trigger time ({type(e).__name__}); doing a full scan")
        return None


def has_new_date(old_snapshot, problems):
    """
    Quick check on odd minutes: one page request. True if the date bar
    lists a date the snapshot doesn't have yet (or the bar is missing),
    meaning a full scan is needed now.
    """

    try:
        _, dates = bookable_dates()
    except Exception as e:
        problems.append(f"VOX unreachable ({redact(e)})")
        return False

    if not dates:
        return True

    new = [d for d in dates if d not in old_snapshot]

    if new:
        print(f"Quick check: new date(s) {', '.join(new)}; scanning now")
    else:
        print("Quick check: no new dates")

    return bool(new)


def run(problems):

    try:
        check_updates()
    except Exception as e:
        print(f"Telegram update error: {redact(e)}")
        problems.append(f"Telegram commands could not be read ({redact(e)})")

    started = trigger_time()

    if started:
        print(f"Triggered at {started.strftime('%H:%M:%S')} Cairo")

    old_snapshot = load_snapshot()

    # Full scans on even minutes; on odd minutes (when the external cron
    # runs every minute) only check whether a new booking date opened.
    if started and started.minute % 2 == 1 and not has_new_date(old_snapshot, problems):
        return

    new_snapshot, failed_dates = build_snapshot()

    if not new_snapshot:

        if failed_dates:
            problems.append(f"VOX unreachable ({len(failed_dates)} pages failed)")
        else:
            problems.append("No movies found on any page; VOX may have changed its site")

        # Keep the old snapshot and try again next run.
        print("No usable scan. Skipping this run.")
        return

    if is_legacy(old_snapshot):

        # First run after switching to showtime tracking: the old file only
        # has counts, so comparing would report every showtime as new.
        print("Old snapshot format found. Saving a new baseline without alerts.")
        save_snapshot(dict(sorted(new_snapshot.items())))
        return

    # Keep the previous data for dates whose page failed to download.
    for date in failed_dates:
        if date in old_snapshot:
            new_snapshot[date] = old_snapshot[date]

    today = today_cairo().strftime("%Y-%m-%d")

    now = datetime.now(CAIRO)

    events = compare_snapshots(
        old_snapshot, new_snapshot, today, now_minutes=now.hour * 60 + now.minute
    )

    minute = (started or now).minute

    if minute % COMING_SOON_EVERY == 0 or load_coming_soon() is None:

        showing = {slug for movies in new_snapshot.values() for slug in movies}

        try:
            events += check_coming_soon(showing)
        except Exception as e:
            print(f"Coming soon error: {redact(e)}")
            problems.append(f"Coming-soon check failed ({redact(e)})")

    if events:

        print(f"{len(events)} change(s) detected:")

        record_change(events)

        for event in events:
            print(f"  {event['kind']}: {event.get('title') or event.get('date') or ''}")

        try:
            send_notification(events)      # Discord
        except Exception as e:
            print(f"Discord error: {redact(e)}")
            problems.append(f"Discord alert failed ({redact(e)})")

        try:
            send_telegram(events)          # Telegram
        except Exception as e:
            print(f"Telegram error: {redact(e)}")
            problems.append(f"Telegram alerts failed ({redact(e)})")

    else:

        print("No changes detected.")

    save_snapshot(dict(sorted(new_snapshot.items())))

    # Only trust a complete scan to decide that a movie has finished.
    if not failed_dates:

        try:
            for chat_id, text in cleanup_watchlists(new_snapshot, load_coming_soon(), now):
                reply(chat_id, text)
        except Exception as e:
            print(f"Watchlist cleanup error: {redact(e)}")
            problems.append(f"Watchlist cleanup failed ({redact(e)})")


def main():

    problems = []

    crashed = None

    try:
        run(problems)
    except Exception as e:
        crashed = e
        print(redact(traceback.format_exc()))
        problems.append(f"Crash: {type(e).__name__}: {redact(e)}")

    health.record(problems)

    if crashed:
        # Fail the GitHub run so it shows red; data/ is still committed.
        raise SystemExit(1)


if __name__ == "__main__":
    main()
