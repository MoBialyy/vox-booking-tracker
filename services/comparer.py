"""
Compares two snapshots and returns a list of events for the notifiers.

Event kinds:
  new_date  {"date", "titles"}                 a booking date opened
  movie     {"slug", "title", "info", "dates": [...]}  new showtimes for one movie,
            each date: {"date", "new_on_date", "showtimes": [...]}
  removed   {"items": [(title, date)], "dates": [date]}

Removed showtimes are not reported (times pass during the day), and
nothing is reported as removed from today for the same reason.
"""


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


def compare_snapshots(old, new, today):

    old = {date: movies for date, movies in old.items() if date >= today}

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

            old_ids = set(old_movies.get(slug, {}).get("showtimes", {}))

            added = set(movie["showtimes"]) - old_ids

            if not added:
                continue

            event = movie_events.setdefault(
                slug,
                {
                    "kind": "movie",
                    "slug": slug,
                    "title": movie["title"],
                    "info": movie.get("info", {}),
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
