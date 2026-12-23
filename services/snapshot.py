from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from config import SHOWTIMES_URL
from services.fetcher import fetch_html
from services.parser import parse_movies

LOOKAHEAD_DAYS = 14

# VOX Egypt dates follow Cairo time, while GitHub runners use UTC.
CAIRO = ZoneInfo("Africa/Cairo")


def today_cairo():

    return datetime.now(CAIRO).date()


def build_snapshot():
    """
    Returns (snapshot, failed_dates).

    snapshot is {"YYYY-MM-DD": {slug: {"title", "showtimes": {...}}}}.

    failed_dates lists dates whose page could not be downloaded, so the
    caller can keep the previous data for them instead of reporting
    every movie on that date as removed.
    """

    snapshot = {}
    failed_dates = []

    consecutive_empty = 0

    for i in range(LOOKAHEAD_DAYS):

        date = today_cairo() + timedelta(days=i)

        display_date = date.strftime("%Y-%m-%d")
        vox_date = date.strftime("%Y%m%d")

        url = f"{SHOWTIMES_URL}&d={vox_date}"

        print(f"Scanning {display_date}")

        try:

            html = fetch_html(url)

        except Exception as e:

            print(f"Fetch failed for {display_date}: {e}")
            failed_dates.append(display_date)
            continue

        movies = parse_movies(html)

        if not movies:

            consecutive_empty += 1

            print("Found 0 movies")

            if consecutive_empty >= 3:
                break

            continue

        consecutive_empty = 0

        snapshot[display_date] = movies

        print(f"Found {len(movies)} movies")

    return snapshot, failed_dates
