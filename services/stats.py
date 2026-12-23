"""
Remembers when the showtimes last changed, for the owner's /stats command.
Written only when a change is detected, so it adds no extra commits.
"""

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

STATS_FILE = Path("data/stats.json")

CAIRO = ZoneInfo("Africa/Cairo")


def load_stats():

    if not STATS_FILE.exists():
        return {}

    with open(STATS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def summarize(events):
    """[events] -> "1 new date, 2 movies with new showtimes, 1 removal" """

    counts = {"new_date": 0, "movie": 0, "removed": 0}

    for event in events:
        counts[event["kind"]] += 1

    parts = []

    if counts["new_date"]:
        parts.append(f"{counts['new_date']} new date{'s' * (counts['new_date'] > 1)}")

    if counts["movie"]:
        parts.append(
            f"{counts['movie']} movie{'s' * (counts['movie'] > 1)} with new showtimes"
        )

    if counts["removed"]:
        parts.append("removals")

    return ", ".join(parts)


def record_change(events):

    STATS_FILE.parent.mkdir(exist_ok=True)

    stats = {
        "last_change": datetime.now(CAIRO).isoformat(timespec="seconds"),
        "last_change_summary": summarize(events),
    }

    with open(STATS_FILE, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=4, ensure_ascii=False)
