"""
Compares two snapshots and returns a list of events for the notifiers.

Event kinds:
  new_date      {"date", "titles"}          a booking date opened
  movie         {"slug", "title", "info", "brand_new", "new_formats",
                 "dates": [{"date", "new_on_date", "showtimes": [...]}]}
                new showtimes for one movie. brand_new: the movie wasn't
                in the previous snapshot at all. new_formats: formats it
                didn't have before, e.g. ["IMAX"] (empty for brand-new).
  removed       {"items": [(title, date)], "dates": [date]}

Removed showtimes are not reported (times pass during the day), and
nothing is reported as removed from today for the same reason. New times
without a booking link (unavailable) are not reported, and neither are
times going sold out or back on sale. Today's times that have already
started are not reported either.

VOX's servers sometimes serve an older copy of a page for a few minutes,
so showtimes, whole movies and dates can vanish and come back. Anything
missing is kept (with a "missing" count) until it has been absent for
MISSING_SCANS scans in a row; only then is it dropped and reported as
removed. Coming back before that is not news.

A time is "announced" once it has been bookable. compare_snapshots marks
announced times in the new snapshot, so a time listed before booking
opens is reported when it opens, and a time that sells out and comes back
on sale is not reported again.
"""


from services.messages import minutes_after_midnight

# Full scans run every 2 minutes, so this is about 10 minutes.
MISSING_SCANS = 5


def _announced(showtime):

    return bool(showtime.get("announced") or showtime.get("url"))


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
                s["format"] for s in movie["showtimes"].values() if _announced(s)
            )

    return formats


def _carry_missing(old, new):
    """
    Copies showtimes that are in old but not in new into new, counting how
    many scans in a row they've been missing, until MISSING_SCANS.
    """

    for date, movies in old.items():
        for slug, movie in movies.items():

            current = new.get(date, {}).get(slug, {}).get("showtimes", {})

            for showtime_id, showtime in movie["showtimes"].items():

                if showtime_id in current:
                    continue

                missed = showtime.get("missing", 0) + 1

                if missed >= MISSING_SCANS:
                    continue

                target = new.setdefault(date, {}).setdefault(
                    slug,
                    {"title": movie["title"], "info": movie.get("info", {}), "showtimes": {}},
                )

                target["showtimes"][showtime_id] = {**showtime, "missing": missed}


def _mark_announced(old, new):
    """
    Carry the announced flag into the new snapshot (it is saved after).
    Bookable times don't need it; only unavailable times that were
    bookable before (sold out) carry it.
    """

    for date, movies in new.items():
        for slug, movie in movies.items():
            before = old.get(date, {}).get(slug, {}).get("showtimes", {})

            for showtime_id, showtime in movie["showtimes"].items():
                if not showtime.get("url") and _announced(before.get(showtime_id, {})):
                    showtime["announced"] = True


def compare_snapshots(old, new, today, now_minutes=None):
    """
    today: "YYYY-MM-DD" (Cairo). now_minutes: minutes since midnight
    (Cairo), used to skip today's times that have already started.

    new is updated in place (missing items carried over, flags set) and
    should be saved as the next snapshot.
    """

    old = {date: movies for date, movies in old.items() if date >= today}

    _carry_missing(old, new)
    _mark_announced(old, new)

    old_formats = _formats_by_movie(old)
    new_formats = _formats_by_movie(new)

    new_dates = []
    movie_events = {}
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

            # Bookable times that were never bookable before. Unavailable
            # times, and times back on sale after selling out, are skipped.
            added = {
                showtime_id
                for showtime_id, showtime in movie["showtimes"].items()
                if showtime["url"]
                and not _announced(old_showtimes.get(showtime_id, {}))
                and not (
                    date == today
                    and now_minutes is not None
                    and minutes_after_midnight(showtime["time"]) <= now_minutes
                )
            }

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

        if date > today:

            for slug, movie in old_movies.items():
                if slug not in new_movies:
                    removed_items.append((movie["title"], date))

    events = new_dates + list(movie_events.values())

    if removed_items or removed_dates:

        events.append(
            {
                "kind": "removed",
                "items": removed_items,
                "dates": removed_dates,
            }
        )

    return events
