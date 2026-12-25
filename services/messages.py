"""
Turns comparer events into messages.

render_telegram -> list of (html_text, buttons, image) where buttons is a list
                   of rows of {"text", "url"} for an inline keyboard.
                   Buttons use links VOX's app claims (/movies/*, /showtimes),
                   so they open the app when it's installed. image is a
                   poster URL to show above the text, or None.
render_discord  -> list of markdown strings (English).

Events carry the cinema slug ("cinema"); coming-soon events don't, since
that page covers the whole country.
"""

import html

from config import BASE_URL, DEFAULT_CINEMA, showtimes_url
from services.i18n import (
    cinema_name,
    clock_time,
    day_label,
    duration,
    movies_count,
    pretty_date,
    t,
)

MAX_TEXT = 3800
MAX_LIST = 25


def date_url(date, cinema=DEFAULT_CINEMA):

    return f"{showtimes_url(cinema)}&d={date.replace('-', '')}"


def movie_url(slug):

    return f"{BASE_URL}/movies/{slug}"


def _by_format(showtimes):
    """[(format, [showtime, ...]), ...] keeping VOX's order."""

    groups = {}

    for showtime in showtimes:
        groups.setdefault(showtime["format"], []).append(showtime)

    return list(groups.items())


def details(info, lang="en"):
    """{"rating": "12+", "language": "English", "duration": "150 min"}
    -> "12+ · English · 2 hr 30 min" """

    info = info or {}

    parts = [info.get("rating"), info.get("language"), duration(info.get("duration"), lang)]

    return " · ".join(p for p in parts if p)


def _clip(text):

    if len(text) <= MAX_TEXT:
        return text

    # Never cut inside a tag: close an open quote block.
    text = text[:MAX_TEXT].rsplit("\n", 1)[0]

    if text.count("<blockquote>") > text.count("</blockquote>"):
        text += "</blockquote>"

    return text + "\n…"


def _times(showtimes, lang):
    """"9:30 PM  ·  11:59 PM", unavailable ones marked."""

    esc = html.escape

    return "  ·  ".join(
        esc(clock_time(s["time"], lang)) if s.get("url")
        else f"{esc(clock_time(s['time'], lang))} ({t(lang, 'unavailable')})"
        for s in showtimes
    )


def _format_lines(showtimes, lang):

    return [
        f"{html.escape(screen_format)}   {_times(group, lang)}"
        for screen_format, group in _by_format(showtimes)
    ]


def _movie_kind(event, lang):

    if event.get("brand_new"):
        return t(lang, "new_movie")

    if event.get("new_formats"):
        return t(lang, "now_in", formats=", ".join(event["new_formats"]))

    return t(lang, "new_showtimes")


def _subtitle(event, lang):
    """"New showtimes · Mall of Egypt · 12+ · English · 2 hr 30 min" """

    parts = [_movie_kind(event, lang)]

    if event.get("cinema"):
        parts.append(cinema_name(event["cinema"], lang))

    parts.append(details(event.get("info"), lang))

    return " · ".join(p for p in parts if p)


# ---------- Telegram ----------
#
# Layout (Telegram HTML): the title in bold as the first line, so phone
# notifications read well; a quiet subtitle; then one card (quote block)
# per day. No emoji.


def _telegram_movie(event, lang, today):

    lines = [f"<b>{html.escape(event['title'])}</b>", html.escape(_subtitle(event, lang))]

    for day in event["dates"]:

        heading = f"<b>{day_label(day['date'], lang, today)}</b>"

        if day["new_on_date"]:
            heading += f"  ·  {t(lang, 'just_added')}"

        card = [heading] + _format_lines(day["showtimes"], lang)

        lines.append("<blockquote>" + "\n".join(card) + "</blockquote>")

    # VOX's app claims /movies/* links, so on a phone with the app
    # installed this opens the movie in the app (booking links don't).
    button = {"text": t(lang, "open_in_vox"), "url": movie_url(event["slug"])}

    poster = (event.get("info") or {}).get("poster")

    return _clip("\n".join(lines)), [[button]], poster


def _telegram_new_date(event, lang, today):

    titles = event["titles"]

    shown = "\n".join(html.escape(title) for title in titles[:MAX_LIST])

    if len(titles) > MAX_LIST:
        shown += "\n" + t(lang, "more", n=len(titles) - MAX_LIST)

    parts = [day_label(event["date"], lang, today)]

    if event.get("cinema"):
        parts.append(cinema_name(event["cinema"], lang))

    parts.append(movies_count(len(titles), lang))

    text = (
        f"<b>{t(lang, 'booking_opened')}</b>\n"
        f"{html.escape(' · '.join(parts))}\n"
        f"<blockquote>{shown}</blockquote>"
    )

    cinema = event.get("cinema") or DEFAULT_CINEMA

    button = {"text": t(lang, "view_showtimes"), "url": date_url(event["date"], cinema)}

    return _clip(text), [[button]], None


def _telegram_removed(event, lang, today):

    lines = [f"{pretty_date(date, lang)} · {t(lang, 'whole_day')}" for date in event["dates"]]

    lines += [f"{html.escape(title)} · {pretty_date(date, lang)}" for title, date in event["items"]]

    heading = t(lang, "no_longer_showing")

    if event.get("cinema"):
        heading += " · " + cinema_name(event["cinema"], lang)

    text = f"<b>{html.escape(heading)}</b>\n<blockquote>" + "\n".join(lines) + "</blockquote>"

    return _clip(text), [], None


def _telegram_coming_soon(event, lang, today):

    esc = html.escape

    subtitle = t(lang, "coming_soon")

    if event.get("release"):
        subtitle += " · " + t(lang, "out_on", date=event["release"])

    text = f"<b>{esc(event['title'])}</b>\n{esc(subtitle)}\n\n{t(lang, 'not_out_yet')}"

    button = {"text": t(lang, "open_in_vox"), "url": movie_url(event["slug"])}

    return _clip(text), [[button]], event.get("poster")


def render_telegram(events, lang="en", today=None):
    """lang: "en" or "ar". today: optional date for Today/Tomorrow labels (tests)."""

    renderers = {
        "new_date": _telegram_new_date,
        "movie": _telegram_movie,
        "coming_soon": _telegram_coming_soon,
        "removed": _telegram_removed,
    }

    return [renderers[event["kind"]](event, lang, today) for event in events]


# ---------- Discord ----------


def _md(text):
    """Escape Discord markdown characters in movie titles."""

    for char in "\\*_~`|[]":
        text = text.replace(char, "\\" + char)

    return text


def _discord_event(event):

    cinema = event.get("cinema")
    where = f" · {cinema_name(cinema)}" if cinema else ""

    if event["kind"] == "new_date":

        titles = ", ".join(_md(title) for title in event["titles"][:MAX_LIST])

        if len(event["titles"]) > MAX_LIST:
            titles += f" + {len(event['titles']) - MAX_LIST} more"

        url = date_url(event["date"], cinema or DEFAULT_CINEMA)

        return f"**Booking opened** · [{day_label(event['date'])}](<{url}>){where}\n{titles}"

    if event["kind"] == "removed":

        parts = [f"{pretty_date(d)} (whole day)" for d in event["dates"]]
        parts += [f"{_md(title)} · {pretty_date(d)}" for title, d in event["items"]]

        return f"**No longer showing**{where}\n" + "\n".join(parts)

    if event["kind"] == "coming_soon":

        release = f" · Out {event['release']}" if event.get("release") else ""

        return f"**[{_md(event['title'])}](<{movie_url(event['slug'])}>)**\nComing soon{release}"

    lines = [f"**{_md(event['title'])}**", _md(_subtitle(event, "en"))]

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


def render_day(movies, date, label, matches_watch=None, after_minutes=None,
               format_ok=None, lang="en", cinema=None):
    """
    movies: one day of one cinema ({slug: {"title", "showtimes"}}).
    label: "Today" or "Tomorrow" (already translated).
    matches_watch: optional function(title) -> bool to apply a watchlist.
    after_minutes: hide showtimes at or before this time (for today).
    format_ok: optional function(format) -> bool to apply a format filter.
    cinema: slug, shown next to the date and used for the button.
    Returns (html_text, buttons); html_text is None when nothing is left.
    """

    when = pretty_date(date, lang)

    if cinema:
        when += " · " + cinema_name(cinema, lang)

    heading = f"<b>{label}</b>\n{html.escape(when)}"

    button = [[{"text": t(lang, "open_in_vox"), "url": date_url(date, cinema or DEFAULT_CINEMA)}]]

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

        card = [f"<b>{html.escape(movie['title'])}</b>"] + _format_lines(showtimes, lang)

        blocks.append("<blockquote>" + "\n".join(card) + "</blockquote>")

    if not blocks:
        return None, button

    return _clip(heading + "\n" + "\n".join(blocks)), button
