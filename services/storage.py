"""
The snapshot: {cinema slug: {"YYYY-MM-DD": {movie slug: {...}}}}.

Older versions tracked one cinema and stored {"YYYY-MM-DD": {...}} at the
top level; that is read as City Centre Almaza.
"""

import json
import re
from pathlib import Path

from config import DEFAULT_CINEMA

SNAPSHOT_FILE = Path("data/snapshot.json")

DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def is_single_cinema(snapshot):
    """True for the old format with dates at the top level."""

    return any(DATE.fullmatch(key) for key in snapshot)


def load_snapshot():

    if not SNAPSHOT_FILE.exists():
        return {}

    with open(SNAPSHOT_FILE, "r", encoding="utf-8") as f:
        snapshot = json.load(f)

    if is_single_cinema(snapshot):
        return {DEFAULT_CINEMA: snapshot}

    return snapshot


def save_snapshot(snapshot):

    SNAPSHOT_FILE.parent.mkdir(exist_ok=True)

    tidy = {cinema: dict(sorted(days.items())) for cinema, days in snapshot.items()}

    with open(SNAPSHOT_FILE, "w", encoding="utf-8") as f:
        json.dump(tidy, f, indent=4, ensure_ascii=False)


def all_days(snapshot):
    """Yields (cinema, date, movies) for every cinema and date."""

    for cinema, days in snapshot.items():
        for date, movies in days.items():
            yield cinema, date, movies
