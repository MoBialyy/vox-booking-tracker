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

from services.i18n import t
from services.storage import all_days
from services.telegram_users import load_users, save_users
from services.watchlist import matches

GRACE = timedelta(hours=24)


def _titles(snapshot, coming_soon):

    titles = {movie["title"] for _, _, movies in all_days(snapshot) for movie in movies.values()}

    titles.update(movie["title"] for movie in (coming_soon or {}).values())

    return titles


def cleanup(snapshot, coming_soon, now):
    """
    snapshot: the latest full scan of every cinema. coming_soon: {slug: {...}} or None.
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

            found = [title for title in titles if matches(title, [term])]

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

            user["watch"] = [term for term in terms if term not in finished]

            for term in finished:
                seen.discard(term)
                missing.pop(term, None)

            lang = user.get("lang", "en")

            names = ", ".join(f"\"{html.escape(term)}\"" for term in finished)

            text = t(lang, "finished_one" if len(finished) == 1 else "finished_many", names=names)

            if user["watch"]:
                still = ", ".join(html.escape(term) for term in user["watch"])
                text += "\n\n" + t(lang, "still_watching", names=still)
            else:
                text += "\n\n" + t(lang, "watchlist_now_empty")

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
