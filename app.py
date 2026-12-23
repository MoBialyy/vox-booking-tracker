import traceback

from config import redact
from services import health
from services.comparer import compare_snapshots, is_legacy
from services.discord import send_notification
from services.snapshot import build_snapshot, today_cairo
from services.stats import record_change
from services.storage import load_snapshot, save_snapshot
from services.telegram import send_notification as send_telegram
from services.telegram_updates import check_updates


def run(problems):

    try:
        check_updates()
    except Exception as e:
        print(f"Telegram update error: {redact(e)}")
        problems.append(f"Telegram commands could not be read ({redact(e)})")

    old_snapshot = load_snapshot()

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

    events = compare_snapshots(old_snapshot, new_snapshot, today)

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
