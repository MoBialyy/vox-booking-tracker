import html
import json
from datetime import datetime, timedelta
from pathlib import Path

import requests

from config import CINEMAS, CINEMA_SLUGS, TELEGRAM_ADMIN_CHAT_ID, TELEGRAM_API
from services import health
from services.i18n import cinema_name, join_list, lang_of, pretty_date, t
from services.messages import render_day
from services.snapshot import CAIRO
from services.stats import load_stats
from services.storage import all_days, load_snapshot
from services.telegram_users import add_user, get_user, load_users, remove_user, set_setting, set_watch
from services.watchlist import format_ok, matches, normalize, user_cinemas

OFFSET_FILE = Path("data/telegram_offset.json")

MAX_WATCH = 20


def load_offset():

    if not OFFSET_FILE.exists():
        return 0

    with open(OFFSET_FILE, "r", encoding="utf-8") as f:
        return json.load(f)["offset"]


def save_offset(offset):

    with open(OFFSET_FILE, "w", encoding="utf-8") as f:
        json.dump({"offset": offset}, f, indent=4)


def reply(chat_id, text, buttons=None):

    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }

    if buttons:
        payload["reply_markup"] = {"inline_keyboard": buttons}

    requests.post(
        f"{TELEGRAM_API}/sendMessage",
        json=payload,
        timeout=30,
    )


def lang_for(chat_id, chat):
    """The subscriber's language, or their Telegram app's language if not subscribed."""

    user = get_user(chat_id)

    if user and user.get("lang"):
        return lang_of(user["lang"])

    return "ar" if str(chat.get("language_code") or "").startswith("ar") else "en"


def card(lines):
    """Lines grouped in one quote block, like an iOS settings group."""

    return "<blockquote>" + "\n".join(lines) + "</blockquote>"


def current_titles():
    """All movie titles in the latest snapshot, every cinema."""

    titles = []

    for _, _, movies in all_days(load_snapshot()):
        for movie in movies.values():
            if isinstance(movie, dict) and movie["title"] not in titles:
                titles.append(movie["title"])

    return titles


def known_formats():
    """Screen formats seen in the latest snapshot, e.g. ["4DX", "IMAX"]."""

    found = set()

    for _, _, movies in all_days(load_snapshot()):
        for movie in movies.values():
            if isinstance(movie, dict):
                found.update(s["format"] for s in movie["showtimes"].values())

    return sorted(found)


def watchlist_text(terms, lang):

    value = join_list([html.escape(term) for term in terms], lang) if terms else t(lang, "all_movies")

    return t(lang, "row_watchlist", value=value)


def formats_text(formats, lang):

    value = join_list([html.escape(f) for f in formats], lang) if formats else t(lang, "all_formats")

    return t(lang, "row_formats", value=value)


def cinemas_text(slugs, lang):

    return t(lang, "row_cinemas", value=join_list([cinema_name(s, lang) for s in slugs], lang))


def all_cinema_names(lang):

    return join_list([cinema_name(s, lang, short=False) for s in CINEMA_SLUGS], lang)


def handle_start(chat_id, chat, arg):

    lang = lang_for(chat_id, chat)

    add_user(
        chat_id=chat_id,
        username=chat.get("username"),
        first_name=chat.get("first_name"),
        lang=lang,
    )

    names = join_list([cinema_name(s, lang) for s in user_cinemas(get_user(chat_id))], lang)

    reply(
        chat_id,
        f"<b>{t(lang, 'welcome')}</b>\n"
        f"{html.escape(t(lang, 'welcome_body', cinemas=names))}\n\n"
        f"{t(lang, 'commands')}",
    )


def handle_stop(chat_id, chat, arg):

    lang = lang_for(chat_id, chat)

    remove_user(chat_id)

    reply(chat_id, f"<b>{t(lang, 'alerts_off')}</b>\n{t(lang, 'alerts_off_body')}")


def handle_status(chat_id, chat, arg):

    lang = lang_for(chat_id, chat)

    user = get_user(chat_id)

    if not user:
        reply(chat_id, f"<b>{t(lang, 'alerts_off')}</b>\n{t(lang, 'start_first')}")
        return

    reply(
        chat_id,
        f"<b>{t(lang, 'your_alerts')}</b>\n"
        + card([
            t(lang, "row_alerts"),
            cinemas_text(user_cinemas(user), lang),
            watchlist_text(user.get("watch", []), lang),
            formats_text(user.get("formats", []), lang),
            t(lang, "row_new_movies", value=t(lang, "on" if user.get("new_movies", True) else "off")),
            t(lang, "row_language"),
        ])
        + "\n" + t(lang, "next_14_days"),
    )


def choose_cinemas(text):
    """
    "almaza mall" -> (["city-centre-almaza", "mall-of-egypt"], []).
    Multi-word names ("mall of egypt") are matched first; anything left
    over is returned as unknown words.
    """

    rest = f" {normalize(text)} "

    chosen = []

    aliases = sorted(
        ((normalize(alias), cinema["slug"]) for cinema in CINEMAS for alias in cinema["aliases"]),
        key=lambda pair: -len(pair[0]),
    )

    for alias, slug in aliases:
        if alias and f" {alias} " in rest:
            rest = rest.replace(f" {alias} ", " ")
            if slug not in chosen:
                chosen.append(slug)

    return [s for s in CINEMA_SLUGS if s in chosen], rest.split()


def handle_cinemas(chat_id, chat, arg):

    lang = lang_for(chat_id, chat)

    user = get_user(chat_id)

    if not user:
        reply(chat_id, t(lang, "start_first"))
        return

    words = normalize(arg).split()

    if not words:

        options = [
            f"{n}. {html.escape(cinema_name(c['slug'], lang, short=False))}"
            + (f"   {t(lang, 'selected')}" if c["slug"] in user_cinemas(user) else "")
            for n, c in enumerate(CINEMAS, start=1)
        ]

        reply(
            chat_id,
            f"<b>{t(lang, 'cinemas_title')}</b>\n"
            + card(options)
            + "\n" + t(lang, "cinemas_help"),
        )
        return

    if words in (["all"], ["الكل"]):
        chosen, unknown = list(CINEMA_SLUGS), []
    else:
        chosen, unknown = choose_cinemas(arg)

    if unknown or not chosen:
        reply(
            chat_id,
            t(lang, "cinemas_unknown", words=html.escape(", ".join(unknown) or arg.strip()))
            + "\n" + t(lang, "cinemas_help"),
        )
        return

    set_setting(chat_id, "cinemas", chosen)

    reply(
        chat_id,
        f"<b>{t(lang, 'cinemas_title')}</b>\n"
        + card([cinemas_text(chosen, lang)])
        + "\n" + t(lang, "cinemas_saved"),
    )


def handle_formats(chat_id, chat, arg):

    lang = lang_for(chat_id, chat)

    user = get_user(chat_id)

    if not user:
        reply(chat_id, t(lang, "start_first"))
        return

    available = known_formats()

    available_text = t(lang, "row_available", value=", ".join(html.escape(f) for f in available))

    words = normalize(arg).split()

    if not words:
        reply(
            chat_id,
            f"<b>{t(lang, 'formats_title')}</b>\n"
            + card([formats_text(user.get("formats", []), lang), available_text])
            + "\n" + t(lang, "formats_help"),
        )
        return

    if words in (["all"], ["الكل"]):
        set_setting(chat_id, "formats", [])
        reply(chat_id, f"<b>{t(lang, 'formats_title')}</b>\n{t(lang, 'formats_all')}")
        return

    by_name = {normalize(f): f for f in available}

    chosen = [by_name[w] for w in words if w in by_name]
    unknown = [w for w in words if w not in by_name]

    if unknown:
        reply(
            chat_id,
            t(lang, "cinemas_unknown", words=html.escape(", ".join(unknown))) + "\n" + available_text,
        )
        return

    chosen = list(dict.fromkeys(chosen))

    set_setting(chat_id, "formats", chosen)

    reply(
        chat_id,
        f"<b>{t(lang, 'formats_title')}</b>\n"
        + card([formats_text(chosen, lang)])
        + "\n" + t(lang, "formats_saved"),
    )


def handle_newmovies(chat_id, chat, arg):

    lang = lang_for(chat_id, chat)

    user = get_user(chat_id)

    if not user:
        reply(chat_id, t(lang, "start_first"))
        return

    choice = normalize(arg)

    if choice not in ("on", "off"):
        state = t(lang, "on" if user.get("new_movies", True) else "off")
        reply(
            chat_id,
            f"<b>{t(lang, 'newmovies_title')}</b>\n"
            + card([t(lang, "row_new_movies", value=state)])
            + "\n" + t(lang, "newmovies_help"),
        )
        return

    set_setting(chat_id, "new_movies", choice == "on")

    reply(chat_id, t(lang, "newmovies_on" if choice == "on" else "newmovies_off"))


def handle_lang(chat_id, chat, arg):

    lang = lang_for(chat_id, chat)

    choice = normalize(arg)

    aliases = {
        "en": "en", "english": "en", "انجليزي": "en", "الإنجليزية": "en",
        "ar": "ar", "arabic": "ar", "عربي": "ar", "العربية": "ar",
    }

    if choice not in aliases:
        reply(chat_id, t(lang, "lang_help"))
        return

    lang = aliases[choice]

    if get_user(chat_id):
        set_setting(chat_id, "lang", lang)
        reply(chat_id, t(lang, "lang_set"))
    else:
        reply(chat_id, t(lang, "lang_set") + "\n\n" + t(lang, "start_first"))


def handle_help(chat_id, chat, arg):

    lang = lang_for(chat_id, chat)

    reply(
        chat_id,
        f"<b>{t(lang, 'bot_name')}</b>\n"
        f"{html.escape(t(lang, 'cinemas_line', cinemas=all_cinema_names(lang)))}\n\n"
        f"{t(lang, 'commands')}",
    )


def handle_watch(chat_id, chat, arg):

    lang = lang_for(chat_id, chat)

    user = get_user(chat_id)

    if not user:
        reply(chat_id, t(lang, "start_first"))
        return

    term = " ".join(arg.split())

    if not normalize(term):
        reply(chat_id, t(lang, "watch_which"))
        return

    terms = user.get("watch", [])

    if any(normalize(existing) == normalize(term) for existing in terms):
        reply(chat_id, t(lang, "watch_already", term=html.escape(term)))
        return

    if len(terms) >= MAX_WATCH:
        reply(chat_id, t(lang, "watch_full", n=MAX_WATCH))
        return

    terms = terms + [term]

    set_watch(chat_id, terms)

    found = [title for title in current_titles() if matches(title, [term])]

    if found:
        set_setting(chat_id, "watch_seen", sorted(set(user.get("watch_seen") or []) | {term}))
        now = t(lang, "showing_now") + "\n" + card([html.escape(title) for title in found])
    else:
        now = t(lang, "not_showing_yet") + "\n"

    extra = t(lang, "watch_extra") if user.get("new_movies", True) else ""

    reply(
        chat_id,
        f"<b>{t(lang, 'watching', term=html.escape(term))}</b>\n{now}"
        + t(lang, "watch_only", extra=extra) + "\n\n"
        + watchlist_text(terms, lang),
    )


def handle_unwatch(chat_id, chat, arg):

    lang = lang_for(chat_id, chat)

    user = get_user(chat_id)

    if not user:
        reply(chat_id, t(lang, "start_first"))
        return

    term = normalize(arg)

    terms = user.get("watch", [])

    if term in ("all", "الكل"):
        set_watch(chat_id, [])
        reply(chat_id, t(lang, "unwatch_cleared"))
        return

    if not term:
        reply(chat_id, t(lang, "unwatch_which"))
        return

    kept = [existing for existing in terms if normalize(existing) != term]

    if len(kept) == len(terms):
        reply(
            chat_id,
            t(lang, "unwatch_missing", term=html.escape(arg.strip())) + "\n\n" + watchlist_text(terms, lang),
        )
        return

    set_watch(chat_id, kept)

    reply(
        chat_id,
        f"<b>{t(lang, 'removed_term', term=html.escape(arg.strip()))}</b>\n" + watchlist_text(kept, lang),
    )


def handle_list(chat_id, chat, arg):

    lang = lang_for(chat_id, chat)

    user = get_user(chat_id)

    if not user:
        reply(chat_id, t(lang, "start_first"))
        return

    terms = user.get("watch", [])

    if not terms:
        reply(chat_id, f"<b>{t(lang, 'watchlist_title')}</b>\n{t(lang, 'watchlist_empty')}")
        return

    reply(chat_id, f"<b>{t(lang, 'watchlist_title')}</b>\n" + card([html.escape(term) for term in terms]))


def show_day(chat_id, chat, arg, days_ahead):
    """/today and /tomorrow: one message per followed cinema."""

    lang = lang_for(chat_id, chat)

    command = "today" if days_ahead == 0 else "tomorrow"

    label = t(lang, command)

    now = datetime.now(CAIRO)

    date = (now.date() + timedelta(days=days_ahead)).strftime("%Y-%m-%d")

    snapshot = load_snapshot()

    user = get_user(chat_id)

    show_all = normalize(arg) in ("all", "الكل")

    terms = user.get("watch", []) if user and not show_all else []

    formats = user.get("formats", []) if user and not show_all else []

    # Not subscribed, or "all": every cinema.
    cinemas = user_cinemas(user) if user and not show_all else list(CINEMA_SLUGS)

    use_watch = bool(terms)

    after = now.hour * 60 + now.minute if days_ahead == 0 else None

    if after is not None and now.hour < 6:
        after += 24 * 60

    sent = 0

    for cinema in cinemas:

        movies = snapshot.get(cinema, {}).get(date, {})

        text, buttons = render_day(
            movies,
            date,
            label,
            matches_watch=(lambda title: matches(title, terms)) if use_watch else None,
            after_minutes=after,
            format_ok=(lambda f: format_ok(f, formats)) if formats else None,
            lang=lang,
            cinema=cinema,
        )

        if text is None:
            continue

        if use_watch or formats:
            what = t(lang, "and").join(
                t(lang, key) for key, on in (("filter_watchlist", use_watch), ("filter_formats", formats)) if on
            )
            text += "\n<i>" + t(lang, "only_filters", what=what, command=command) + "</i>"

        reply(chat_id, text, buttons)

        sent += 1

    if sent:
        return

    # Nothing to show in any followed cinema: one short explanation.
    listed = any(snapshot.get(cinema, {}).get(date) for cinema in cinemas)

    when = t(lang, "when_today" if days_ahead == 0 else "when_tomorrow")

    if not listed:
        text = t(lang, "day_none_listed", when=when)
    elif use_watch or formats:
        what = t(lang, "what_watchlist" if use_watch else "what_formats")
        when_filtered = t(lang, "when_rest_of_today") if after is not None else when
        text = t(lang, "day_none_filtered", what=what, when=when_filtered, command=command)
    else:
        text = t(lang, "day_none_left") if after is not None else t(lang, "day_none", when=when)

    reply(chat_id, text)


def handle_today(chat_id, chat, arg):

    show_day(chat_id, chat, arg, 0)


def handle_tomorrow(chat_id, chat, arg):

    show_day(chat_id, chat, arg, 1)


def is_admin(chat_id):

    return bool(TELEGRAM_ADMIN_CHAT_ID) and str(chat_id) == str(TELEGRAM_ADMIN_CHAT_ID).strip()


def clock(moment):
    """datetime -> "Wed 23 Dec, 10:07 PM" in Cairo time."""

    moment = moment.astimezone(CAIRO)

    return moment.strftime("%a %d %b, ") + moment.strftime("%I:%M %p").lstrip("0")


def handle_stats(chat_id, chat, arg):

    # Owner only (English); anyone else gets no reply, as if the command didn't exist.
    if not is_admin(chat_id):
        return

    esc = html.escape

    users = load_users()

    watchers = [u for u in users if u.get("watch")]

    counts = {}

    for user in watchers:
        for term in user["watch"]:
            key = normalize(term)
            counts[key] = counts.get(key, 0) + 1

    watched = ", ".join(
        f"{esc(term)} ({n})" for term, n in sorted(counts.items(), key=lambda x: -x[1])[:10]
    ) or "nothing"

    per_cinema = ", ".join(
        f"{cinema_name(slug)} {sum(1 for u in users if slug in user_cinemas(u))}"
        for slug in CINEMA_SLUGS
    )

    arabic = sum(1 for u in users if u.get("lang") == "ar")

    snapshot = load_snapshot()

    dates = sorted({date for _, date, _ in all_days(snapshot)})

    movies = {slug for _, _, day in all_days(snapshot) for slug in day}

    showtimes = sum(len(m["showtimes"]) for _, _, day in all_days(snapshot) for m in day.values())

    if dates:
        scanning = (
            f"{len(snapshot)} cinema{'' if len(snapshot) == 1 else 's'}, {len(dates)} dates, "
            f"{pretty_date(dates[0])} to {pretty_date(dates[-1])}"
        )
    else:
        scanning = "no dates"

    stats = load_stats()

    if stats.get("last_change"):
        last_change = (
            clock(datetime.fromisoformat(stats["last_change"]))
            + f" ({esc(stats.get('last_change_summary', ''))})"
        )
    else:
        last_change = "none recorded yet"

    state = health.load_health()

    if state["failures"]:
        status = f"{state['failures']} failed run(s) in a row: {esc(state['last_error'])}"
    else:
        status = "OK"

    reply(
        chat_id,
        "<b>Bot stats</b>\n"
        + card([
            f"Subscribers: {len(users)} ({len(watchers)} with a watchlist, {arabic} in Arabic)",
            f"Following: {per_cinema}",
            f"Watched: {watched}",
        ])
        + card([
            f"Scanning: {scanning}",
            f"Tracking: {len(movies)} movies, {showtimes} showtimes",
            f"Last change: {last_change}",
        ])
        + card([
            f"Health: {status}",
            f"This run: {clock(datetime.now(CAIRO))}",
        ]),
    )


HANDLERS = {
    "/start": handle_start,
    "/stop": handle_stop,
    "/status": handle_status,
    "/help": handle_help,
    "/watch": handle_watch,
    "/unwatch": handle_unwatch,
    "/list": handle_list,
    "/watchlist": handle_list,
    "/today": handle_today,
    "/tomorrow": handle_tomorrow,
    "/stats": handle_stats,
    "/formats": handle_formats,
    "/newmovies": handle_newmovies,
    "/cinemas": handle_cinemas,
    "/lang": handle_lang,
}


def handle_update(update):

    message = update.get("message")

    if not message:
        return

    text = message.get("text", "").strip()

    if not text.startswith("/"):
        return

    command, _, arg = text.partition(" ")

    # "/watch@VoxBot dune" in group chats
    command = command.split("@")[0].lower()

    handler = HANDLERS.get(command)

    if not handler:
        return

    # The sender's Telegram app language picks the reply language for
    # people who haven't chosen one with /lang.
    chat = {**message["chat"], "language_code": (message.get("from") or {}).get("language_code")}

    handler(chat["id"], chat, arg)


def check_updates():

    # Fail the whole step (and keep the offset) if subscribers can't be
    # read, e.g. a missing key, instead of silently skipping every command.
    load_users()

    offset = load_offset()

    response = requests.get(
        f"{TELEGRAM_API}/getUpdates",
        params={
            "offset": offset,
            "timeout": 0,
        },
        timeout=30,
    )

    response.raise_for_status()

    updates = response.json()["result"]

    highest_offset = offset

    for update in updates:

        try:
            handle_update(update)
        except Exception as e:
            # One bad command must not block the rest or repeat forever.
            print(f"Command failed: {type(e).__name__}")

        highest_offset = max(
            highest_offset,
            update["update_id"] + 1,
        )

    save_offset(highest_offset)
