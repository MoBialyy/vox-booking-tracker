import html
import json
from datetime import datetime, timedelta
from pathlib import Path

import requests

from config import TELEGRAM_API, CINEMA, TELEGRAM_ADMIN_CHAT_ID
from services import health
from services.messages import pretty_date, render_day
from services.stats import load_stats
from services.snapshot import CAIRO
from services.storage import load_snapshot
from services.telegram_users import add_user, remove_user, get_user, set_watch, set_setting, load_users
from services.watchlist import format_ok, matches, normalize

OFFSET_FILE = Path("data/telegram_offset.json")

MAX_WATCH = 20

COMMANDS = (
    "<b>Alerts</b>\n"
    "/start  Turn alerts on\n"
    "/stop  Turn alerts off\n"
    "/status  Your settings\n"
    "\n"
    "<b>Showtimes</b>\n"
    "/today  ·  /tomorrow  Add \"all\" to skip your filters\n"
    "\n"
    "<b>Filters</b>\n"
    "/watch dune  Only alert me about this movie\n"
    "/unwatch dune  Remove it (/unwatch all for every movie)\n"
    "/list  Your watchlist\n"
    "/formats imax 4dx  Only these formats (/formats all to reset)\n"
    "/newmovies on|off  Hear about new movies with a watchlist"
)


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


def current_titles():
    """All movie titles in the latest snapshot."""

    titles = []

    for movies in load_snapshot().values():
        for movie in movies.values():
            if isinstance(movie, dict) and movie["title"] not in titles:
                titles.append(movie["title"])

    return titles


def watchlist_text(terms):

    if not terms:
        return "Watchlist   All movies"

    return "Watchlist   " + ", ".join(html.escape(t) for t in terms)


def card(lines):
    """Lines grouped in one quote block, like an iOS settings group."""

    return "<blockquote>" + "\n".join(lines) + "</blockquote>"


def handle_start(chat_id, chat, arg):

    add_user(
        chat_id=chat_id,
        username=chat.get("username"),
        first_name=chat.get("first_name"),
    )

    reply(
        chat_id,
        "<b>You're in</b>\n"
        f"Alerts for new showtimes at VOX {CINEMA['name']}.\n\n"
        f"{COMMANDS}",
    )


def handle_stop(chat_id, chat, arg):

    remove_user(chat_id)

    reply(
        chat_id,
        "<b>Alerts off</b>\n"
        "Send /start anytime to turn them back on.",
    )


def handle_status(chat_id, chat, arg):

    user = get_user(chat_id)

    if not user:
        reply(chat_id, "<b>Alerts off</b>\nSend /start to turn them on.")
        return

    reply(
        chat_id,
        "<b>Your alerts</b>\n"
        + card([
            "Alerts   On",
            watchlist_text(user.get("watch", [])),
            formats_text(user.get("formats", [])),
            "New movies   " + ("On" if user.get("new_movies", True) else "Off"),
        ])
        + f"\nVOX {CINEMA['name']} · next 14 days",
    )


def formats_text(formats):

    if not formats:
        return "Formats   All"

    return "Formats   " + ", ".join(html.escape(f) for f in formats)


def known_formats():
    """Screen formats seen in the latest snapshot, e.g. ["4DX", "IMAX"]."""

    found = set()

    for movies in load_snapshot().values():
        for movie in movies.values():
            if isinstance(movie, dict):
                found.update(s["format"] for s in movie["showtimes"].values())

    return sorted(found)


def handle_formats(chat_id, chat, arg):

    user = get_user(chat_id)

    if not user:
        reply(chat_id, "Send /start first to subscribe.")
        return

    available = known_formats()

    words = normalize(arg).split()

    if not words:
        reply(
            chat_id,
            "<b>Formats</b>\n"
            + card([formats_text(user.get("formats", [])),
                    "Available   " + ", ".join(html.escape(f) for f in available)])
            + "\nExample: /formats imax 4dx\n/formats all for every format",
        )
        return

    if words == ["all"]:
        set_setting(chat_id, "formats", [])
        reply(chat_id, "<b>Formats</b>\nEvery format again.")
        return

    by_name = {normalize(f): f for f in available}

    chosen = [by_name[w] for w in words if w in by_name]
    unknown = [w for w in words if w not in by_name]

    if unknown:
        reply(
            chat_id,
            f"I don't know: {html.escape(', '.join(unknown))}\n"
            "Available   " + ", ".join(html.escape(f) for f in available),
        )
        return

    chosen = list(dict.fromkeys(chosen))

    set_setting(chat_id, "formats", chosen)

    reply(
        chat_id,
        "<b>Formats</b>\n" + card([formats_text(chosen)])
        + "\nAlerts and /today now only show these formats.",
    )


def handle_newmovies(chat_id, chat, arg):

    user = get_user(chat_id)

    if not user:
        reply(chat_id, "Send /start first to subscribe.")
        return

    choice = normalize(arg)

    if choice not in ("on", "off"):
        state = "on" if user.get("new_movies", True) else "off"
        reply(
            chat_id,
            "<b>New movies</b>\n" + card([f"New movies   {state.capitalize()}"])
            + "\nWhen on, a watchlist doesn't hide brand-new movies or coming-soon "
            "titles.\n/newmovies on or /newmovies off",
        )
        return

    set_setting(chat_id, "new_movies", choice == "on")

    if choice == "on":
        text = "<b>New movies on</b>\nYou'll hear about brand-new movies even with a watchlist."
    else:
        text = "<b>New movies off</b>\nWith a watchlist you'll only hear about watched movies."

    reply(chat_id, text)


def handle_help(chat_id, chat, arg):

    reply(chat_id, f"<b>VOX Booking Tracker</b>\nVOX {CINEMA['name']}\n\n{COMMANDS}")


def handle_watch(chat_id, chat, arg):

    user = get_user(chat_id)

    if not user:
        reply(chat_id, "Send /start first to subscribe.")
        return

    term = " ".join(arg.split())

    if not normalize(term):
        reply(chat_id, "Tell me which movie, for example:\n/watch dune")
        return

    terms = user.get("watch", [])

    if any(normalize(t) == normalize(term) for t in terms):
        reply(chat_id, f"You're already watching \"{html.escape(term)}\".")
        return

    if len(terms) >= MAX_WATCH:
        reply(chat_id, f"Your watchlist is full ({MAX_WATCH}). Use /unwatch first.")
        return

    terms = terms + [term]

    set_watch(chat_id, terms)

    found = [t for t in current_titles() if matches(t, [term])]

    if found:
        set_setting(chat_id, "watch_seen", sorted(set(user.get("watch_seen") or []) | {term}))

    if found:
        now = "Showing now\n" + card([html.escape(t) for t in found])
    else:
        now = "Not showing yet. You'll get an alert as soon as it appears.\n"

    extra = (
        ", plus brand-new movies (/newmovies off to stop)"
        if user.get("new_movies", True) else ""
    )

    reply(
        chat_id,
        f"<b>Watching {html.escape(term)}</b>\n{now}"
        f"Alerts are now for your watchlist only{extra}.\n\n"
        + watchlist_text(terms),
    )


def handle_unwatch(chat_id, chat, arg):

    user = get_user(chat_id)

    if not user:
        reply(chat_id, "Send /start first to subscribe.")
        return

    term = normalize(arg)

    terms = user.get("watch", [])

    if term == "all":
        set_watch(chat_id, [])
        reply(chat_id, "<b>Watchlist cleared</b>\nAlerts for every movie again.")
        return

    if not term:
        reply(chat_id, "Tell me which movie, for example:\n/unwatch dune\nor /unwatch all")
        return

    kept = [t for t in terms if normalize(t) != term]

    if len(kept) == len(terms):
        reply(chat_id, f"\"{html.escape(arg.strip())}\" isn't on your watchlist.\n\n" + watchlist_text(terms))
        return

    set_watch(chat_id, kept)

    reply(chat_id, f"<b>Removed {html.escape(arg.strip())}</b>\n" + watchlist_text(kept))


def handle_list(chat_id, chat, arg):

    user = get_user(chat_id)

    if not user:
        reply(chat_id, "Send /start first to subscribe.")
        return

    terms = user.get("watch", [])

    if not terms:
        reply(chat_id, "<b>Watchlist</b>\nEmpty, so you get alerts for every movie.\nAdd one with /watch dune")
        return

    reply(chat_id, "<b>Watchlist</b>\n" + card([html.escape(t) for t in terms]))


def show_day(chat_id, arg, days_ahead, label):

    now = datetime.now(CAIRO)

    date = (now.date() + timedelta(days=days_ahead)).strftime("%Y-%m-%d")

    movies = load_snapshot().get(date, {})

    user = get_user(chat_id)

    show_all = normalize(arg) == "all"

    terms = user.get("watch", []) if user and not show_all else []

    formats = user.get("formats", []) if user and not show_all else []

    use_watch = bool(terms)

    after = now.hour * 60 + now.minute if days_ahead == 0 else None

    if after is not None and now.hour < 6:
        after += 24 * 60

    text, buttons = render_day(
        movies,
        date,
        label,
        matches_watch=(lambda title: matches(title, terms)) if use_watch else None,
        after_minutes=after,
        format_ok=(lambda f: format_ok(f, formats)) if formats else None,
    )

    if text is None:

        if not movies:
            text = f"No showtimes listed for {label.lower()} yet."
        elif use_watch or formats:
            when = "for the rest of today" if after is not None else label.lower()
            what = "your watchlist movies" if use_watch else "showtimes in your formats"
            text = (
                f"None of {what} are showing {when}.\n"
                f"Send /{label.lower()} all to see everything."
            )
        else:
            text = "No more showtimes today." if after is not None else f"No showtimes {label.lower()}."

        reply(chat_id, text, buttons if movies else None)
        return

    if use_watch or formats:
        what = " and ".join(
            w for w, on in (("watchlist", use_watch), ("formats", formats)) if on
        )
        text += f"\n<i>Your {what} only · /{label.lower()} all for everything</i>"

    reply(chat_id, text, buttons)


def handle_today(chat_id, chat, arg):

    show_day(chat_id, arg, 0, "Today")


def handle_tomorrow(chat_id, chat, arg):

    show_day(chat_id, arg, 1, "Tomorrow")


def is_admin(chat_id):

    return bool(TELEGRAM_ADMIN_CHAT_ID) and str(chat_id) == str(TELEGRAM_ADMIN_CHAT_ID).strip()


def clock(moment):
    """datetime -> "Wed 23 Dec, 10:07 PM" in Cairo time."""

    moment = moment.astimezone(CAIRO)

    return moment.strftime("%a %d %b, ") + moment.strftime("%I:%M %p").lstrip("0")


def handle_stats(chat_id, chat, arg):

    # Owner only; anyone else gets no reply, as if the command didn't exist.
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

    snapshot = load_snapshot()

    dates = sorted(snapshot)

    movies = {slug for day in snapshot.values() for slug in day}

    showtimes = sum(len(m["showtimes"]) for day in snapshot.values() for m in day.values())

    if dates:
        scanning = f"{len(dates)} dates, {pretty_date(dates[0])} to {pretty_date(dates[-1])}"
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
            f"Subscribers: {len(users)} ({len(watchers)} with a watchlist)",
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

    chat = message["chat"]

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
