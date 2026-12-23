"""
Matching movie titles against a subscriber's watchlist.

A term matches a title when every word of the term appears in the title,
ignoring case and punctuation: "dune" and "dune part" both match
"Dune: Part Three", and "avengers" matches both Avengers versions.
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


def filter_events(events, terms):
    """Keeps only what a subscriber with this watchlist cares about."""

    if not terms:
        return events

    kept = []

    for event in events:

        if event["kind"] == "movie":

            if matches(event["title"], terms):
                kept.append(event)

        elif event["kind"] == "new_date":

            titles = [t for t in event["titles"] if matches(t, terms)]

            if titles:
                kept.append({**event, "titles": titles})

        elif event["kind"] == "removed":

            items = [(t, d) for t, d in event["items"] if matches(t, terms)]

            if items:
                kept.append({**event, "items": items, "dates": []})

    return kept
