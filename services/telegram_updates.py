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
    "▶️ /start - Subscribe to notifications\n"
    "⏹️ /stop - Unsubscribe from notifications\n"
    "👀 /watch &lt;movie&gt; - Only alert me about this movie\n"
    "🚫 /unwatch &lt;movie&gt; - Remove it (/unwatch all = every movie again)\n"
    "📋 /list - Show my watchlist\n"
    "📅 /today, /tomorrow - Showtimes (add \"all\" to skip your filters)\n"
    "🎞️ /formats imax 4dx - Only these screen formats (/formats all = every format)\n"
    "🆕 /newmovies on|off - With a watchlist, still hear about brand-new movies\n"
    "📊 /status - Show your subscription status\n"
    "❓ /help - Show this message"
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
        return "Watchlist: <b>all movies</b> (you get every alert)"

    lines = "\n".join(f"• {html.escape(t)}" for t in terms)

    return f"Watchlist (only these movies):\n{lines}"


def handle_start(chat_id, chat, arg):

    add_user(
        chat_id=chat_id,
        username=chat.get("username"),
        first_name=chat.get("first_name"),
    )

    reply(
        chat_id,
        "🎬 Welcome to VOX Booking Tracker!\n\n"
        "You are now subscribed to every new showtime. "
        "Use /watch to only follow specific movies.\n\n"
        f"Available commands:\n\n{COMMANDS}",
    )


def handle_stop(chat_id, chat, arg):

    remove_user(chat_id)

    reply(
        chat_id,
        "👋 You have been unsubscribed.\n\n"
        "Send /start anytime to subscribe again.",
    )


def handle_status(chat_id, chat, arg):

    user = get_user(chat_id)

    status = "✅ Active" if user else "❌ Not subscribed"

    text = (
        "🎬 <b>VOX Booking Tracker</b>\n\n"
        f"📍 Cinema: {CINEMA['name']}\n"
        "📅 Scanning: next 14 days\n\n"
        f"Subscription: {status}"
    )

    if user:
        text += "\n" + watchlist_text(user.get("watch", []))
        text += "\n" + formats_text(user.get("formats", []))
        text += "\nNew movies: " + ("on" if user.get("new_movies", True) else "off")

    reply(chat_id, text)


def formats_text(formats):

    if not formats:
        return "Formats: <b>all</b>"

    return "Formats: " + ", ".join(html.escape(f) for f in formats)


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
            "🎞️ " + formats_text(user.get("formats", []))
            + "\n\nAvailable: " + ", ".join(html.escape(f) for f in available)
            + "\n\nExample: /formats imax 4dx\n/formats all = every format",
        )
        return

    if words == ["all"]:
        set_setting(chat_id, "formats", [])
        reply(chat_id, "🎞️ You'll get every screen format again.")
        return

    by_name = {normalize(f): f for f in available}

    chosen = [by_name[w] for w in words if w in by_name]
    unknown = [w for w in words if w not in by_name]

    if unknown:
        reply(
            chat_id,
            f"I don't know: {html.escape(', '.join(unknown))}\n"
            "Available: " + ", ".join(html.escape(f) for f in available),
        )
        return

    chosen = list(dict.fromkeys(chosen))

    set_setting(chat_id, "formats", chosen)

    reply(
        chat_id,
        "🎞️ " + formats_text(chosen)
        + "\n\nAlerts and /today now only show these formats.",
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
            f"🆕 New movies: <b>{state}</b>\n\n"
            "When on, a watchlist doesn't hide brand-new movies or coming-soon "
            "announcements.\n/newmovies on or /newmovies off",
        )
        return

    set_setting(chat_id, "new_movies", choice == "on")

    if choice == "on":
        text = "🆕 You'll hear about brand-new movies even with a watchlist."
    else:
        text = "🆕 Off. With a watchlist you'll only hear about your watched movies."

    reply(chat_id, text)


def handle_help(chat_id, chat, arg):

    reply(chat_id, f"🤖 <b>VOX Booking Tracker</b>\n\nAvailable commands:\n\n{COMMANDS}")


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
        now = "Showing now:\n" + "\n".join(f"• {html.escape(t)}" for t in found)
    else:
        now = "Not showing right now. You'll get an alert as soon as it appears."

    reply(
        chat_id,
        f"👀 Watching \"{html.escape(term)}\".\n\n{now}\n\n"
        "You'll now get full alerts only for your watchlist"
        + (", plus a heads-up about brand-new movies (/newmovies off to stop).\n"
           if user.get("new_movies", True) else ".\n")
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
        reply(chat_id, "🔔 Watchlist cleared. You'll get alerts for every movie again.")
        return

    if not term:
        reply(chat_id, "Tell me which movie, for example:\n/unwatch dune\nor /unwatch all")
        return

    kept = [t for t in terms if normalize(t) != term]

    if len(kept) == len(terms):
        reply(chat_id, f"\"{html.escape(arg.strip())}\" isn't on your watchlist.\n\n" + watchlist_text(terms))
        return

    set_watch(chat_id, kept)

    reply(chat_id, f"🚫 Removed \"{html.escape(arg.strip())}\".\n\n" + watchlist_text(kept))


def handle_list(chat_id, chat, arg):

    user = get_user(chat_id)

    if not user:
        reply(chat_id, "Send /start first to subscribe.")
        return

    reply(chat_id, "📋 " + watchlist_text(user.get("watch", [])))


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
        text += f"\n\n<i>Your {what} only. /{label.lower()} all shows everything.</i>"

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
        status = f"⚠️ {state['failures']} failed run(s) in a row: {esc(state['last_error'])}"
    else:
        status = "✅ OK"

    reply(
        chat_id,
        "📊 <b>Bot stats</b>\n\n"
        f"Subscribers: {len(users)} ({len(watchers)} with a watchlist)\n"
        f"Watched: {watched}\n\n"
        f"Scanning: {scanning}\n"
        f"Tracking: {len(movies)} movies, {showtimes} showtimes\n"
        f"Last change: {last_change}\n\n"
        f"Health: {status}\n"
        f"This run: {clock(datetime.now(CAIRO))}",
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
