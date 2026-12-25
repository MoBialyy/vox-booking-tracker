import os
import traceback
from datetime import datetime

import requests

from config import CINEMA_SLUGS, redact
from services import health
from services.coming_soon import check_coming_soon, load_coming_soon
from services.comparer import compare_snapshots, is_legacy
from services.discord import send_notification
from services.snapshot import CAIRO, bookable_dates, build_snapshot, today_cairo
from services.stats import record_change
from services.storage import all_days, load_snapshot, save_snapshot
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
    Quick check on odd minutes: one page request per cinema. True if a
    date bar lists a date the snapshot doesn't have yet (or a bar is
    missing, or a cinema has never been scanned), meaning a full scan is
    needed now.
    """

    for cinema in CINEMA_SLUGS:

        try:
            _, dates = bookable_dates(cinema)
        except Exception as e:
            problems.append(f"VOX unreachable for {cinema} ({redact(e)})")
            continue

        if not dates:
            return True

        new = [d for d in dates if d not in old_snapshot.get(cinema, {})]

        if new:
            print(f"Quick check: {cinema} has new date(s) {', '.join(new)}; scanning now")
            return True

    print("Quick check: no new dates")

    return False


def scan_cinema(cinema, old, today, now_minutes, problems):
    """
    Full scan of one cinema. Returns (snapshot to save or None, events,
    complete). None means nothing usable was found: keep the old data.
    """

    new, failed_dates = build_snapshot(cinema)

    if not new:

        if failed_dates:
            problems.append(f"VOX unreachable for {cinema} ({len(failed_dates)} pages failed)")
        else:
            problems.append(f"No movies found for {cinema}; VOX may have changed its site")

        print(f"[{cinema}] No usable scan. Keeping the previous data.")
        return None, [], False

    if old is None or is_legacy(old):

        # First scan of this cinema (or the old count-only format):
        # comparing would report every showtime as new.
        print(f"[{cinema}] First scan. Saving a baseline without alerts.")
        return new, [], not failed_dates

    # Keep the previous data for dates whose page failed to download.
    for date in failed_dates:
        if date in old:
            new[date] = old[date]

    events = compare_snapshots(old, new, today, now_minutes=now_minutes)

    for event in events:
        event["cinema"] = cinema

    return new, events, not failed_dates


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

    today = today_cairo().strftime("%Y-%m-%d")

    now = datetime.now(CAIRO)

    now_minutes = now.hour * 60 + now.minute

    new_snapshot = {}
    events = []
    complete = True
    usable = False

    for cinema in CINEMA_SLUGS:

        old = old_snapshot.get(cinema)

        scanned, cinema_events, cinema_complete = scan_cinema(cinema, old, today, now_minutes, problems)

        if scanned is None:
            complete = False
            if old is not None:
                new_snapshot[cinema] = old
            continue

        usable = True
        new_snapshot[cinema] = scanned
        events += cinema_events
        complete = complete and cinema_complete

    if not usable:
        # Nothing usable from any cinema: change nothing, try again next run.
        print("No usable scan. Skipping this run.")
        return

    minute = (started or now).minute

    if minute % COMING_SOON_EVERY == 0 or load_coming_soon() is None:

        showing = {slug for _, _, movies in all_days(new_snapshot) for slug in movies}

        try:
            events += check_coming_soon(showing)
        except Exception as e:
            print(f"Coming soon error: {redact(e)}")
            problems.append(f"Coming-soon check failed ({redact(e)})")

    if events:

        print(f"{len(events)} change(s) detected:")

        record_change(events)

        for event in events:
            where = f" [{event['cinema']}]" if event.get("cinema") else ""
            print(f"  {event['kind']}{where}: {event.get('title') or event.get('date') or ''}")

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

    save_snapshot(new_snapshot)

    # Only trust a complete scan of every cinema to decide that a movie
    # has finished.
    if complete:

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
