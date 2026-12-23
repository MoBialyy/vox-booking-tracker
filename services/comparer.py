"""
Compares two snapshots and returns a list of events for the notifiers.

Event kinds:
  new_date      {"date", "titles"}          a booking date opened
  movie         {"slug", "title", "info", "brand_new", "new_formats",
                 "dates": [{"date", "new_on_date", "showtimes": [...]}]}
                new showtimes for one movie. brand_new: the movie wasn't
                in the previous snapshot at all. new_formats: formats it
                didn't have before, e.g. ["IMAX"] (empty for brand-new).
  availability  {"slug", "title", "info",
                 "changes": [{"date", "format", "time", "url", "status"}]}
                status "sold_out" (was bookable, now unavailable) or
                "back" (was unavailable, now bookable)
  removed       {"items": [(title, date)], "dates": [date]}

Removed showtimes are not reported (times pass during the day), and
nothing is reported as removed from today for the same reason. A time
that becomes unavailable within SOLD_OUT_CUTOFF minutes of starting today
is booking closing, not selling out, so it is not reported either.
"""

from services.messages import minutes_after_midnight

SOLD_OUT_CUTOFF = 60


def is_legacy(snapshot):
    """True for the old format, which stored a count per movie title."""

    for movies in snapshot.values():
        for value in movies.values():
            return not isinstance(value, dict) or "showtimes" not in value

    return False


def _showtime_list(showtimes, ids):

    return [
        {"id": showtime_id, **showtimes[showtime_id]}
        for showtime_id in showtimes
        if showtime_id in ids
    ]


def _formats_by_movie(snapshot):

    formats = {}

    for movies in snapshot.values():
        for slug, movie in movies.items():
            formats.setdefault(slug, set()).update(
                s["format"] for s in movie["showtimes"].values()
            )

    return formats


def compare_snapshots(old, new, today, now_minutes=None):
    """
    today: "YYYY-MM-DD" (Cairo). now_minutes: minutes since midnight
    (Cairo), used to ignore booking closing for shows about to start.
    """

    old = {date: movies for date, movies in old.items() if date >= today}

    old_formats = _formats_by_movie(old)
    new_formats = _formats_by_movie(new)

    new_dates = []
    movie_events = {}
    availability = {}
    removed_items = []
    removed_dates = []

    for date in sorted(set(old) | set(new)):

        if date not in old:

            new_dates.append(
                {
                    "kind": "new_date",
                    "date": date,
                    "titles": [movie["title"] for movie in new[date].values()],
                }
            )

            continue

        if date not in new:

            if date > today:
                removed_dates.append(date)

            continue

        old_movies = old[date]
        new_movies = new[date]

        for slug, movie in new_movies.items():

            old_showtimes = old_movies.get(slug, {}).get("showtimes", {})

            added = set(movie["showtimes"]) - set(old_showtimes)

            if added:

                brand_new = slug not in old_formats

                event = movie_events.setdefault(
                    slug,
                    {
                        "kind": "movie",
                        "slug": slug,
                        "title": movie["title"],
                        "info": movie.get("info", {}),
                        "brand_new": brand_new,
                        "new_formats": (
                            []
                            if brand_new
                            else sorted(new_formats.get(slug, set()) - old_formats[slug])
                        ),
                        "dates": [],
                    },
                )

                event["dates"].append(
                    {
                        "date": date,
                        "new_on_date": slug not in old_movies,
                        "showtimes": _showtime_list(movie["showtimes"], added),
                    }
                )

            for showtime_id, showtime in movie["showtimes"].items():

                before = old_showtimes.get(showtime_id)

                if not before or bool(before["url"]) == bool(showtime["url"]):
                    continue

                status = "back" if showtime["url"] else "sold_out"

                if (
                    status == "sold_out"
                    and date == today
                    and now_minutes is not None
                    and minutes_after_midnight(showtime["time"]) - now_minutes < SOLD_OUT_CUTOFF
                ):
                    continue

                availability.setdefault(
                    slug,
                    {
                        "kind": "availability",
                        "slug": slug,
                        "title": movie["title"],
                        "info": movie.get("info", {}),
                        "changes": [],
                    },
                )["changes"].append(
                    {
                        "date": date,
                        "format": showtime["format"],
                        "time": showtime["time"],
                        "url": showtime["url"],
                        "status": status,
                    }
                )

        if date > today:

            for slug, movie in old_movies.items():
                if slug not in new_movies:
                    removed_items.append((movie["title"], date))

    events = new_dates + list(movie_events.values()) + list(availability.values())

    if removed_items or removed_dates:

        events.append(
            {
                "kind": "removed",
                "items": removed_items,
                "dates": removed_dates,
            }
        )

    return events
