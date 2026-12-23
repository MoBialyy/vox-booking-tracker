from services.snapshot import build_snapshot, today_cairo
from services.storage import save_snapshot
from services.storage import load_snapshot
from services.comparer import compare_snapshots
from services.discord import send_notification
from services.telegram import send_notification as send_telegram
from services.telegram_updates import check_updates


def main():

    try:
        check_updates()
    except Exception as e:
        print(f"Telegram update error: {e}")

    old_snapshot = load_snapshot()

    new_snapshot, failed_dates = build_snapshot()

    if not new_snapshot and failed_dates:

        # Site unreachable: keep the old snapshot and try again next run.
        print("Could not reach VOX. Skipping this run.")
        return

    # Keep the previous data for dates whose page failed to download.
    for date in failed_dates:
        if date in old_snapshot:
            new_snapshot[date] = old_snapshot[date]

    today = today_cairo().strftime("%Y-%m-%d")

    changes = compare_snapshots(old_snapshot, new_snapshot, today)

    if changes:

        print("Changes detected:")

        for change in changes:
            print(change)

        try:
            send_notification(changes)      # Discord
        except Exception as e:
            print(f"Discord error: {e}")

        try:
            send_telegram(changes)          # Telegram
        except Exception as e:
            print(f"Telegram error: {e}")

    else:

        print("No changes detected.")

    save_snapshot(dict(sorted(new_snapshot.items())))


if __name__ == "__main__":
    main()
