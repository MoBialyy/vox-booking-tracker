"""
Turns comparer events into messages.

render_telegram -> list of (html_text, buttons) where buttons is a list
                   of rows of {"text", "url"} for an inline keyboard.
                   Buttons use links VOX's app claims (/movies/*, /showtimes),
                   so they open the app when it's installed.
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


def _clip(text):

    if len(text) <= MAX_TEXT:
        return text

    return text[:MAX_TEXT].rsplit("\n", 1)[0] + "\n…"


# ---------- Telegram ----------


def _telegram_movie(event):

    esc = html.escape

    lines = [f"🎬 <b>{esc(event['title'])}</b> — new showtimes"]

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

    return _clip("\n".join(lines)), [[button]]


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

    return _clip(text), [[button]]


def _telegram_removed(event):

    lines = ["🔴 <b>Removed</b>"]

    for date in event["dates"]:
        lines.append(f"Booking date {pretty_date(date)}")

    for title, date in event["items"]:
        lines.append(f"{html.escape(title)} from {pretty_date(date)}")

    return _clip("\n".join(lines)), []


def render_telegram(events):

    renderers = {
        "new_date": _telegram_new_date,
        "movie": _telegram_movie,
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

    lines = [f"🎬 **{_md(event['title'])}** — new showtimes"]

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
