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
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from config import BASE_URL, SHOWTIMES_URL

MAX_TEXT = 3800
MAX_LIST = 25

CAIRO = ZoneInfo("Africa/Cairo")


def pretty_date(date):
    """2026-12-26 -> Sat 26 Dec"""

    return datetime.strptime(date, "%Y-%m-%d").strftime("%a %d %b")


def day_label(date, today=None):
    """2026-12-25 -> "Today · Fri 25 Dec", "Tomorrow · Sat 26 Dec" or "Sun 27 Dec"."""

    today = today or datetime.now(CAIRO).date()
    day = datetime.strptime(date, "%Y-%m-%d").date()

    if day == today:
        return f"Today · {pretty_date(date)}"

    if day == today + timedelta(days=1):
        return f"Tomorrow · {pretty_date(date)}"

    return pretty_date(date)


def clock_time(time_text):
    """"9:30pm" -> "9:30 PM" (VOX's own text is kept if it looks different)."""

    match = re.fullmatch(r"(\d{1,2}:\d{2})\s*([ap])m", time_text.strip().lower())

    if not match:
        return time_text

    return f"{match.group(1)} {match.group(2).upper()}M"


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


def _duration(text):
    """"150 min" -> "2 hr 30 min"."""

    match = re.fullmatch(r"(\d+)\s*min", (text or "").strip())

    if not match:
        return text

    hours, minutes = divmod(int(match.group(1)), 60)

    if not hours:
        return f"{minutes} min"

    return f"{hours} hr {minutes} min" if minutes else f"{hours} hr"


def details(info):
    """{"rating": "12+", "language": "English", "duration": "150 min"}
    -> "12+ · English · 2 hr 30 min" """

    info = info or {}

    parts = [info.get("rating"), info.get("language"), _duration(info.get("duration"))]

    return " · ".join(p for p in parts if p)


def _clip(text):

    if len(text) <= MAX_TEXT:
        return text

    # Never cut inside a tag: close an open quote block.
    text = text[:MAX_TEXT].rsplit("\n", 1)[0]

    if text.count("<blockquote>") > text.count("</blockquote>"):
        text += "</blockquote>"

    return text + "\n…"


def _times(showtimes, esc=html.escape):
    """"9:30 PM · 11:59 PM", unavailable ones marked."""

    return "  ·  ".join(
        esc(clock_time(s["time"])) if s.get("url") else f"{esc(clock_time(s['time']))} (unavailable)"
        for s in showtimes
    )


def _format_lines(showtimes):

    esc = html.escape

    return [
        f"{esc(screen_format)}   {_times(group)}"
        for screen_format, group in _by_format(showtimes)
    ]


# ---------- Telegram ----------
#
# Layout (Telegram HTML): the title in bold as the first line, so phone
# notifications read well; a quiet subtitle; then one card (quote block)
# per day. No emoji, times as "9:30 PM".


def _telegram_movie(event, today=None):

    esc = html.escape

    if event.get("brand_new"):
        kind = "New movie"
    elif event.get("new_formats"):
        kind = f"Now in {', '.join(event['new_formats'])}"
    else:
        kind = "New showtimes"

    subtitle = " · ".join(p for p in (kind, details(event.get("info"))) if p)

    lines = [f"<b>{esc(event['title'])}</b>", esc(subtitle)]

    for day in event["dates"]:

        heading = f"<b>{day_label(day['date'], today)}</b>"

        if day["new_on_date"]:
            heading += "  ·  just added"

        card = [heading] + _format_lines(day["showtimes"])

        lines.append("<blockquote>" + "\n".join(card) + "</blockquote>")

    # VOX's app claims /movies/* links, so on a phone with the app
    # installed this opens the movie in the app (booking links don't).
    button = {"text": "Open in VOX", "url": movie_url(event["slug"])}

    poster = (event.get("info") or {}).get("poster")

    return _clip("\n".join(lines)), [[button]], poster


def _telegram_new_date(event, today=None):

    titles = event["titles"]

    shown = "\n".join(html.escape(t) for t in titles[:MAX_LIST])

    if len(titles) > MAX_LIST:
        shown += f"\n+ {len(titles) - MAX_LIST} more"

    count = f"{len(titles)} movie" + ("" if len(titles) == 1 else "s")

    text = (
        "<b>Booking opened</b>\n"
        f"{day_label(event['date'], today)} · {count}\n"
        f"<blockquote>{shown}</blockquote>"
    )

    button = {"text": "View showtimes", "url": date_url(event["date"])}

    return _clip(text), [[button]], None


def _telegram_removed(event, today=None):

    lines = [pretty_date(date) + " · whole day" for date in event["dates"]]

    lines += [f"{html.escape(title)} · {pretty_date(date)}" for title, date in event["items"]]

    text = "<b>No longer showing</b>\n<blockquote>" + "\n".join(lines) + "</blockquote>"

    return _clip(text), [], None


def _telegram_coming_soon(event, today=None):

    esc = html.escape

    subtitle = "Coming soon"

    if event.get("release"):
        subtitle += f" · Out {esc(event['release'])}"

    text = (
        f"<b>{esc(event['title'])}</b>\n{subtitle}\n\n"
        "Showtimes aren't out yet. You'll get an alert when they are."
    )

    button = {"text": "Open in VOX", "url": movie_url(event["slug"])}

    return _clip(text), [[button]], event.get("poster")


def render_telegram(events, today=None):
    """today: optional date for the Today/Tomorrow labels (tests)."""

    renderers = {
        "new_date": _telegram_new_date,
        "movie": _telegram_movie,
        "coming_soon": _telegram_coming_soon,
        "removed": _telegram_removed,
    }

    return [renderers[event["kind"]](event, today) for event in events]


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
            titles += f" + {len(event['titles']) - MAX_LIST} more"

        return (
            f"**Booking opened** · [{day_label(event['date'])}](<{date_url(event['date'])}>)\n"
            f"{titles}"
        )

    if event["kind"] == "removed":

        parts = [f"{pretty_date(d)} (whole day)" for d in event["dates"]]
        parts += [f"{_md(t)} · {pretty_date(d)}" for t, d in event["items"]]

        return "**No longer showing**\n" + "\n".join(parts)

    if event["kind"] == "coming_soon":

        release = f" · Out {event['release']}" if event.get("release") else ""

        return f"**[{_md(event['title'])}](<{movie_url(event['slug'])}>)**\nComing soon{release}"

    if event.get("brand_new"):
        kind = "New movie"
    elif event.get("new_formats"):
        kind = f"Now in {', '.join(event['new_formats'])}"
    else:
        kind = "New showtimes"

    subtitle = " · ".join(p for p in (kind, details(event.get("info"))) if p)

    lines = [f"**{_md(event['title'])}**", _md(subtitle)]

    for day in event["dates"]:

        new = " · just added" if day["new_on_date"] else ""

        lines.append(f"> **{day_label(day['date'])}**{new}")

        for screen_format, showtimes in _by_format(day["showtimes"]):

            times = "  ·  ".join(
                f"[{clock_time(s['time'])}](<{s['url']}>)" if s["url"]
                else f"{clock_time(s['time'])} (unavailable)"
                for s in showtimes
            )

            lines.append(f"> {_md(screen_format)}   {times}")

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

    heading = f"<b>{label}</b>\n{pretty_date(date)}"

    button = [[{"text": "Open in VOX", "url": date_url(date)}]]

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

        showtimes.sort(key=lambda s: minutes_after_midnight(s["time"]))

        card = [f"<b>{html.escape(movie['title'])}</b>"] + _format_lines(showtimes)

        blocks.append("<blockquote>" + "\n".join(card) + "</blockquote>")

    if not blocks:
        return None, button

    return _clip(heading + "\n" + "\n".join(blocks)), button
