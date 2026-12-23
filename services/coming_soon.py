"""
Watches VOX's coming-soon page and reports newly announced movies.
"""

import json
from pathlib import Path

from config import BASE_URL
from services.fetcher import fetch_html
from services.parser import parse_coming_soon

COMING_SOON_URL = f"{BASE_URL}/movies/comingsoon"

COMING_SOON_FILE = Path("data/coming_soon.json")


def load_coming_soon():

    if not COMING_SOON_FILE.exists():
        return None

    with open(COMING_SOON_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_coming_soon(movies):

    COMING_SOON_FILE.parent.mkdir(exist_ok=True)

    with open(COMING_SOON_FILE, "w", encoding="utf-8") as f:
        json.dump(movies, f, indent=4, ensure_ascii=False)


def check_coming_soon(known_slugs=()):
    """
    Downloads the coming-soon page and returns events for new titles:
    [{"kind": "coming_soon", "slug", "title", "release", "poster"}].

    The first time (no saved list) nothing is reported. Movies already
    showing (known_slugs) are not announced again. Movies that drop off
    the page are forgotten, so they are not announced twice.
    Raises if the page can't be downloaded or has no movies.
    """

    current = parse_coming_soon(fetch_html(COMING_SOON_URL))

    if not current:
        raise RuntimeError("Coming-soon page has no movies; VOX may have changed its site")

    previous = load_coming_soon()

    if current != previous:
        save_coming_soon(current)

    if previous is None:
        print(f"Coming soon: saved {len(current)} movies as a baseline")
        return []

    events = [
        {"kind": "coming_soon", "slug": slug, **movie}
        for slug, movie in current.items()
        if slug not in previous and slug not in known_slugs
    ]

    print(f"Coming soon: {len(current)} movies, {len(events)} new")

    return events
