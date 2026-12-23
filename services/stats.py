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


LABELS = [
    ("new_date", "new date", "new dates"),
    ("movie", "movie with new showtimes", "movies with new showtimes"),
    ("coming_soon", "coming-soon title", "coming-soon titles"),
    ("availability", "availability change", "availability changes"),
    ("removed", "removal", "removals"),
]


def summarize(events):
    """[events] -> "1 new date, 2 movies with new showtimes" """

    counts = {}

    for event in events:
        counts[event["kind"]] = counts.get(event["kind"], 0) + 1

    parts = []

    for kind, one, many in LABELS:

        n = counts.get(kind, 0)

        if n:
            parts.append(f"{n} {one if n == 1 else many}")

    return ", ".join(parts)


def record_change(events):

    STATS_FILE.parent.mkdir(exist_ok=True)

    stats = {
        "last_change": datetime.now(CAIRO).isoformat(timespec="seconds"),
        "last_change_summary": summarize(events),
    }

    with open(STATS_FILE, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=4, ensure_ascii=False)
