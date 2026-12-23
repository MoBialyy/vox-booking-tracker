"""
Turns comparer events into messages.

render_telegram -> list of (html_text, buttons, image) where buttons is a list
                   of rows of {"text", "url"} for an inline keyboard.
                   Buttons use links VOX's app claims (/movies/*, /showtimes),
                   so they open the app when it's installed. image is a
                   poster URL to show above the text, or None.
render_discord  -> list of markdown strings.
"""

import html
from datetime import datetime

from config import BASE_URL, SHOWTIMES_URL

MAX_TEXT = 3800
MAX_LIST = 25


def pretty_date(date):
    """2026-12-26 -> Sat 26 Dec"""

    return datetime.strptime(date, "%Y-%m-%d").strftime("%a %d %b")


def date_url(date):

    return f"{SHOWTIMES_URL}&d={date.replace('-', '')}"


def movie_url(slug):

    return f"{BASE_URL}/movies/{slug}"


def _by_format(showtimes):
    """[(format, [showtime, ...]), ...] keeping VOX's order."""

    groups = {}

    for showtime in showtimes:
        groups.setdefault(showtime["format"], []).append(showtime)

    return list(groups.items())


def details(info):
    """{"rating": "12+", "language": "English", ...} -> "12+ · English · 150 min" """

    info = info or {}

    parts = [info.get(key) for key in ("rating", "language", "duration")]

    return " · ".join(p for p in parts if p)


def _clip(text):

    if len(text) <= MAX_TEXT:
        return text

    return text[:MAX_TEXT].rsplit("\n", 1)[0] + "\n…"


# ---------- Telegram ----------


def _telegram_movie(event):

    esc = html.escape

    if event.get("brand_new"):
        lines = [f"🆕 <b>{esc(event['title'])}</b> — new movie"]
    else:
        lines = [f"🎬 <b>{esc(event['title'])}</b> — new showtimes"]

    if details(event.get("info")):
        lines.append(f"<i>{esc(details(event.get('info')))}</i>")

    if event.get("new_formats"):
        lines.append(f"✨ <b>Now in {esc(', '.join(event['new_formats']))}</b>")

    for day in event["dates"]:

        heading = f"\n<b>{pretty_date(day['date'])}</b>"

        if day["new_on_date"]:
            heading += " (newly added)"

        lines.append(heading)

        for screen_format, showtimes in _by_format(day["showtimes"]):

            times = ", ".join(
                esc(s["time"]) if s["url"] else f"{esc(s['time'])} (unavailable)"
                for s in showtimes
            )

            lines.append(f"{esc(screen_format)}: {times}")

    # VOX's app claims /movies/* links, so on a phone with the app
    # installed this opens the movie in the app (booking links don't).
    button = {"text": "Open in VOX app", "url": movie_url(event["slug"])}

    poster = (event.get("info") or {}).get("poster")

    return _clip("\n".join(lines)), [[button]], poster


def _telegram_new_date(event):

    titles = event["titles"]

    shown = "\n".join(f"• {html.escape(t)}" for t in titles[:MAX_LIST])

    if len(titles) > MAX_LIST:
        shown += f"\n… and {len(titles) - MAX_LIST} more"

    text = (
        f"🟢 <b>Booking opened: {pretty_date(event['date'])}</b>\n"
        f"{len(titles)} movies:\n{shown}"
    )

    button = {
        "text": f"View {pretty_date(event['date'])} showtimes",
        "url": date_url(event["date"]),
    }

    return _clip(text), [[button]], None


def _telegram_removed(event):

    lines = ["🔴 <b>Removed</b>"]

    for date in event["dates"]:
        lines.append(f"Booking date {pretty_date(date)}")

    for title, date in event["items"]:
        lines.append(f"{html.escape(title)} from {pretty_date(date)}")

    return _clip("\n".join(lines)), [], None


def _telegram_coming_soon(event):

    esc = html.escape

    lines = [f"🔜 <b>Coming soon: {esc(event['title'])}</b>"]

    if event.get("release"):
        lines.append(f"Release date: {esc(event['release'])}")

    lines.append("Showtimes aren't out yet. You'll get an alert when they are.")

    button = {"text": "Open in VOX app", "url": movie_url(event["slug"])}

    return _clip("\n".join(lines)), [[button]], event.get("poster")


STATUS_TEXT = {"sold_out": "sold out", "back": "back on sale"}


def _telegram_availability(event):

    esc = html.escape

    lines = [f"🎟️ <b>{esc(event['title'])}</b> — availability"]

    for change in event["changes"]:
        lines.append(
            f"{pretty_date(change['date'])} · {esc(change['format'])} "
            f"{esc(change['time'])}: <b>{STATUS_TEXT[change['status']]}</b>"
        )

    button = {"text": "Open in VOX app", "url": movie_url(event["slug"])}

    return _clip("\n".join(lines)), [[button]], None


def render_telegram(events):

    renderers = {
        "new_date": _telegram_new_date,
        "movie": _telegram_movie,
        "coming_soon": _telegram_coming_soon,
        "availability": _telegram_availability,
        "removed": _telegram_removed,
    }

    return [renderers[event["kind"]](event) for event in events]


# ---------- Discord ----------


def _md(text):
    """Escape Discord markdown characters in movie titles."""

    for char in "\\*_~`|[]":
        text = text.replace(char, "\\" + char)

    return text


def _discord_event(event):

    if event["kind"] == "new_date":

        titles = ", ".join(_md(t) for t in event["titles"][:MAX_LIST])

        if len(event["titles"]) > MAX_LIST:
            titles += f" … and {len(event['titles']) - MAX_LIST} more"

        return (
            f"🟢 **Booking opened: [{pretty_date(event['date'])}]"
            f"(<{date_url(event['date'])}>)**\n{titles}"
        )

    if event["kind"] == "removed":

        parts = [f"Booking date {pretty_date(d)}" for d in event["dates"]]
        parts += [f"{_md(t)} from {pretty_date(d)}" for t, d in event["items"]]

        return "🔴 **Removed:** " + "; ".join(parts)

    if event["kind"] == "coming_soon":

        release = f" (release: {event['release']})" if event.get("release") else ""

        return (
            f"🔜 **Coming soon: [{_md(event['title'])}](<{movie_url(event['slug'])}>)**"
            f"{release}"
        )

    if event["kind"] == "availability":

        changes = "; ".join(
            f"{pretty_date(c['date'])} {_md(c['format'])} {c['time']}: {STATUS_TEXT[c['status']]}"
            for c in event["changes"]
        )

        return f"🎟️ **{_md(event['title'])}**: {changes}"

    if event.get("brand_new"):
        lines = [f"🆕 **{_md(event['title'])}** — new movie"]
    else:
        lines = [f"🎬 **{_md(event['title'])}** — new showtimes"]

    if details(event.get("info")):
        lines.append(f"*{_md(details(event.get('info')))}*")

    if event.get("new_formats"):
        lines.append(f"✨ **Now in {_md(', '.join(event['new_formats']))}**")

    for day in event["dates"]:

        new = " (newly added)" if day["new_on_date"] else ""

        lines.append(f"**{pretty_date(day['date'])}**{new}")

        for screen_format, showtimes in _by_format(day["showtimes"]):

            times = ", ".join(
                f"[{s['time']}](<{s['url']}>)" if s["url"]
                else f"{s['time']} (unavailable)"
                for s in showtimes
            )

            lines.append(f"{_md(screen_format)}: {times}")

    return "\n".join(lines)


def render_discord(events):

    return [_discord_event(event) for event in events]


# ---------- /today and /tomorrow ----------


def minutes_after_midnight(time_text):
    """"9:30pm" -> 1290. Times before 6am count as after midnight
    (late shows), so they sort last and are not treated as past."""

    clock, period = time_text[:-2], time_text[-2:].lower()

    hours, _, minutes = clock.partition(":")

    hours = int(hours) % 12 + (12 if period == "pm" else 0)

    total = hours * 60 + int(minutes or 0)

    if total < 6 * 60:
        total += 24 * 60

    return total


def render_day(movies, date, label, matches_watch=None, after_minutes=None, format_ok=None):
    """
    movies: one day of the snapshot ({slug: {"title", "showtimes"}}).
    matches_watch: optional function(title) -> bool to apply a watchlist.
    after_minutes: hide showtimes at or before this time (for today).
    format_ok: optional function(format) -> bool to apply a format filter.
    Returns (html_text, buttons).
    """

    esc = html.escape

    heading = f"🎬 <b>{label}, {pretty_date(date)}</b>"

    button = [[{"text": "Open in VOX app", "url": date_url(date)}]]

    blocks = []

    for movie in movies.values():

        if matches_watch and not matches_watch(movie["title"]):
            continue

        showtimes = [
            {"id": showtime_id, **showtime}
            for showtime_id, showtime in movie["showtimes"].items()
            if (after_minutes is None
                or minutes_after_midnight(showtime["time"]) > after_minutes)
            and (format_ok is None or format_ok(showtime["format"]))
        ]

        if not showtimes:
            continue

        lines = [f"<b>{esc(movie['title'])}</b>"]

        for screen_format, group in _by_format(showtimes):

            group = sorted(group, key=lambda s: minutes_after_midnight(s["time"]))

            times = ", ".join(
                esc(s["time"]) if s["url"] else f"{esc(s['time'])} (unavailable)"
                for s in group
            )

            lines.append(f"{esc(screen_format)}: {times}")

        blocks.append("\n".join(lines))

    if not blocks:
        return None, button

    return _clip(heading + "\n\n" + "\n\n".join(blocks)), button
