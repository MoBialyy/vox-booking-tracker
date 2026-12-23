"""
Per-subscriber alert filtering: watchlist, screen formats, new movies.

Watchlist matching: a term matches a title when every word of the term
appears in the title, ignoring case and punctuation: "dune" and
"dune part" both match "Dune: Part Three", and "avengers" matches both
Avengers versions.

A subscriber's settings (all optional):
  watch       ["dune", ...]   only these movies (empty = every movie)
  formats     ["imax", ...]   only these screen formats (empty = all)
  new_movies  True/False      with a watchlist, still hear about
                              brand-new movies and coming-soon titles
                              (default True)
"""

import re


def normalize(text):

    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def matches(title, terms):

    if not terms:
        return True

    words_in_title = normalize(title)

    for term in terms:

        words = normalize(term).split()

        if words and all(word in words_in_title for word in words):
            return True

    return False


def format_ok(screen_format, formats):

    return not formats or normalize(screen_format) in {normalize(f) for f in formats}


def _filter_movie(event, formats):
    """Keeps only showtimes in the chosen formats; None if nothing is left."""

    if not formats:
        return event

    dates = []

    for day in event["dates"]:

        showtimes = [s for s in day["showtimes"] if format_ok(s["format"], formats)]

        if showtimes:
            dates.append({**day, "showtimes": showtimes})

    if not dates:
        return None

    return {
        **event,
        "dates": dates,
        "new_formats": [f for f in event.get("new_formats", []) if format_ok(f, formats)],
    }


def filter_events(events, user=None):
    """Keeps only what this subscriber cares about."""

    user = user or {}

    terms = user.get("watch") or []
    formats = user.get("formats") or []
    new_movies = user.get("new_movies", True)

    kept = []

    for event in events:

        kind = event["kind"]

        watched = matches(event.get("title", ""), terms)

        if kind == "movie":

            # Brand-new movies get through a watchlist unless turned off.
            if not (watched or (event.get("brand_new") and new_movies)):
                continue

            event = _filter_movie(event, formats)

            if event:
                kept.append(event)

        elif kind == "coming_soon":

            if watched or not terms or new_movies:
                kept.append(event)

        elif kind == "availability":

            # Sold-out news is only useful for movies someone is following.
            if not terms or not watched:
                continue

            changes = [c for c in event["changes"] if format_ok(c["format"], formats)]

            if changes:
                kept.append({**event, "changes": changes})

        elif kind == "new_date":

            if not terms:
                kept.append(event)
                continue

            titles = [t for t in event["titles"] if matches(t, terms)]

            if titles:
                kept.append({**event, "titles": titles})

        elif kind == "removed":

            items = [(t, d) for t, d in event["items"] if matches(t, terms)]

            if not terms:
                kept.append(event)
            elif items:
                kept.append({**event, "items": items, "dates": []})

    return kept
