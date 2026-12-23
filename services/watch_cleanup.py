"""
Removes finished movies from watchlists.

A watched term is removed only when the movie it matched has been showing
(the term is in the subscriber's "watch_seen" list) and nothing matching
it has been listed on any bookable date or on the coming-soon page for
GRACE. Terms for movies that haven't come out yet are never removed.
The subscriber is told, and an empty watchlist means every alert again.
"""

import html
from datetime import datetime, timedelta

from services.telegram_users import load_users, save_users
from services.watchlist import matches

GRACE = timedelta(hours=24)


def _titles(snapshot, coming_soon):

    titles = {movie["title"] for movies in snapshot.values() for movie in movies.values()}

    titles.update(movie["title"] for movie in (coming_soon or {}).values())

    return titles


def cleanup(snapshot, coming_soon, now):
    """
    snapshot: the latest full scan. coming_soon: {slug: {...}} or None.
    now: timezone-aware datetime. Returns [(chat_id, message), ...] to send.
    """

    titles = _titles(snapshot, coming_soon)

    users = load_users()

    changed = False

    notices = []

    for user in users:

        terms = user.get("watch") or []

        if not terms:
            continue

        seen = set(user.get("watch_seen") or [])
        missing = dict(user.get("watch_missing") or {})

        finished = []

        for term in terms:

            found = [t for t in titles if matches(t, [term])]

            if found:

                seen.add(term)
                missing.pop(term, None)
                continue

            if term not in seen:
                continue                      # not out yet: keep waiting

            since = missing.setdefault(term, now.isoformat(timespec="seconds"))

            if now - datetime.fromisoformat(since) >= GRACE:
                finished.append(term)

        if finished:

            user["watch"] = [t for t in terms if t not in finished]

            for term in finished:
                seen.discard(term)
                missing.pop(term, None)

            names = ", ".join(f"\"{html.escape(t)}\"" for t in finished)

            text = (
                f"🏁 {names} {'has' if len(finished) == 1 else 'have'} finished showing, "
                "so I removed it from your watchlist."
            )

            if user["watch"]:
                text += "\n\nStill watching: " + ", ".join(html.escape(t) for t in user["watch"])
            else:
                text += "\n\nYour watchlist is empty, so you'll get alerts for every movie again."

            notices.append((user["chat_id"], text))

        new_seen = sorted(seen & set(user["watch"]))

        if new_seen != sorted(user.get("watch_seen") or []) or missing != (user.get("watch_missing") or {}):
            user["watch_seen"] = new_seen
            user["watch_missing"] = missing
            changed = True

        if finished:
            changed = True

    if changed:
        save_users(users)

    return notices
