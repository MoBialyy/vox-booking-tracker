from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from config import DEFAULT_CINEMA, showtimes_url
from services.fetcher import fetch_html
from services.parser import parse_date_bar, parse_movies

LOOKAHEAD_DAYS = 14

# VOX Egypt dates follow Cairo time, while GitHub runners use UTC.
CAIRO = ZoneInfo("Africa/Cairo")


def today_cairo():

    return datetime.now(CAIRO).date()


def page_url(date, cinema=DEFAULT_CINEMA):
    """"2026-12-24" -> showtimes page URL for that date and cinema."""

    return f"{showtimes_url(cinema)}&d={date.replace('-', '')}"


def bookable_dates(cinema=DEFAULT_CINEMA):
    """
    Quick check: downloads only today's page and returns
    (today's movies, [bookable dates from the date bar]).
    Raises if the page can't be downloaded.

    Just after midnight VOX still lists yesterday while its late shows
    play. That date is dropped, or it would look newly opened every run.
    """

    today = today_cairo().strftime("%Y-%m-%d")

    html = fetch_html(page_url(today, cinema))

    dates = [d for d in parse_date_bar(html, today) if d >= today]

    return parse_movies(html), dates


def build_snapshot(cinema=DEFAULT_CINEMA):
    """
    Returns (snapshot, failed_dates).

    snapshot is {"YYYY-MM-DD": {slug: {"title", "info", "showtimes": {...}}}}
    for one cinema.

    Today's page is downloaded first; its date bar lists every bookable
    date, so only those pages are fetched. If the bar is missing (site
    change), the next 14 days are probed instead.

    failed_dates lists dates whose page could not be downloaded, so the
    caller can keep the previous data for them instead of reporting
    every movie on that date as removed.
    """

    snapshot = {}
    failed_dates = []

    today = today_cairo()
    today_text = today.strftime("%Y-%m-%d")

    print(f"[{cinema}] Scanning {today_text}")

    try:

        today_movies, dates = bookable_dates(cinema)

    except Exception as e:

        print(f"Fetch failed for {today_text}: {e}")
        failed_dates.append(today_text)
        today_movies, dates = {}, []

    if today_movies:
        snapshot[today_text] = today_movies
        print(f"Found {len(today_movies)} movies")

    if dates:

        others = [d for d in dates if d != today_text][: LOOKAHEAD_DAYS - 1]

        print(f"Date bar lists {len(dates)} dates")

    else:

        # No date bar: fall back to probing day by day.
        others = [
            (today + timedelta(days=i)).strftime("%Y-%m-%d")
            for i in range(1, LOOKAHEAD_DAYS)
        ]

    consecutive_empty = 0 if today_movies else 1

    for date in others:

        print(f"Scanning {date}")

        try:

            html = fetch_html(page_url(date, cinema))

        except Exception as e:

            print(f"Fetch failed for {date}: {e}")
            failed_dates.append(date)
            continue

        movies = parse_movies(html)

        if not movies:

            print("Found 0 movies")

            consecutive_empty += 1

            # Only the blind probe needs to stop early.
            if not dates and consecutive_empty >= 3:
                break

            continue

        consecutive_empty = 0

        snapshot[date] = movies

        print(f"Found {len(movies)} movies")

    return snapshot, failed_dates
