"""
English and Arabic text for everything the bot writes to subscribers.

t(lang, key, **values) returns the phrase in "en" or "ar" (anything else
means English). Movie titles, screen formats and VOX's own labels
(rating, language) are not translated: they come from VOX as they are.
Commands stay in English (/today, /watch ...); Telegram requires that.
"""

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from config import cinema_info

CAIRO = ZoneInfo("Africa/Cairo")

LANGS = ("en", "ar")

DAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]

MONTHS_AR = [
    "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
    "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
]


def lang_of(value):

    return value if value in LANGS else "en"


TEXT = {
    # ----- alerts -----
    "new_showtimes": ("New showtimes", "مواعيد جديدة"),
    "new_movie": ("New movie", "فيلم جديد"),
    "now_in": ("Now in {formats}", "متاح الآن بنظام {formats}"),
    "just_added": ("just added", "أُضيف الآن"),
    "unavailable": ("unavailable", "غير متاح"),
    "open_in_vox": ("Open in VOX", "افتح في VOX"),
    "view_showtimes": ("View showtimes", "عرض المواعيد"),
    "booking_opened": ("Booking opened", "بدأ الحجز"),
    "more": ("+ {n} more", "+ {n} أخرى"),
    "no_longer_showing": ("No longer showing", "لم يعد معروضًا"),
    "whole_day": ("whole day", "اليوم بالكامل"),
    "coming_soon": ("Coming soon", "قريبًا"),
    "out_on": ("Out {date}", "يُعرض {date}"),
    "not_out_yet": (
        "Showtimes aren't out yet. You'll get an alert when they are.",
        "المواعيد لم تُعلن بعد. ستصلك رسالة فور إعلانها.",
    ),
    "today": ("Today", "اليوم"),
    "tomorrow": ("Tomorrow", "غدًا"),

    # ----- commands -----
    "commands": (
        "<b>Alerts</b>\n"
        "/start  Turn alerts on\n"
        "/stop  Turn alerts off\n"
        "/status  Your settings\n"
        "\n"
        "<b>Showtimes</b>\n"
        "/today  ·  /tomorrow  Add \"all\" to skip your filters\n"
        "\n"
        "<b>Filters</b>\n"
        "/cinemas  Choose your cinemas\n"
        "/watch dune  Only alert me about this movie\n"
        "/unwatch dune  Remove it (/unwatch all for every movie)\n"
        "/list  Your watchlist\n"
        "/formats imax 4dx  Only these formats (/formats all to reset)\n"
        "/newmovies on|off  Hear about new movies with a watchlist\n"
        "\n"
        "<b>Language</b>\n"
        "/lang ar  العربية",

        "<b>التنبيهات</b>\n"
        "/start  تشغيل التنبيهات\n"
        "/stop  إيقاف التنبيهات\n"
        "/status  إعداداتك\n"
        "\n"
        "<b>المواعيد</b>\n"
        "/today  ·  /tomorrow  أضف all لعرض كل شيء\n"
        "\n"
        "<b>الفلاتر</b>\n"
        "/cinemas  اختر السينما\n"
        "/watch dune  تنبيهات لهذا الفيلم فقط\n"
        "/unwatch dune  إزالته (/unwatch all لكل الأفلام)\n"
        "/list  قائمة المتابعة\n"
        "/formats imax 4dx  هذه الأنظمة فقط (/formats all للكل)\n"
        "/newmovies on|off  الأفلام الجديدة مع قائمة المتابعة\n"
        "\n"
        "<b>اللغة</b>\n"
        "/lang en  English",
    ),
    "bot_name": ("VOX Booking Tracker", "VOX Booking Tracker"),
    "cinemas_line": ("VOX Egypt · {cinemas}", "VOX مصر · {cinemas}"),
    "welcome": ("You're in", "تم الاشتراك"),
    "welcome_body": (
        "Alerts for new showtimes at {cinemas}.\nUse /cinemas to choose.",
        "تنبيهات بالمواعيد الجديدة في {cinemas}.\nاستخدم /cinemas للاختيار.",
    ),
    "alerts_off": ("Alerts off", "التنبيهات متوقفة"),
    "alerts_off_body": (
        "Send /start anytime to turn them back on.",
        "أرسل /start في أي وقت لتشغيلها من جديد.",
    ),
    "start_first": ("Send /start first to turn alerts on.", "أرسل /start أولًا لتشغيل التنبيهات."),
    "your_alerts": ("Your alerts", "تنبيهاتك"),
    "row_alerts": ("Alerts   On", "التنبيهات   تعمل"),
    "row_cinemas": ("Cinemas   {value}", "السينما   {value}"),
    "row_watchlist": ("Watchlist   {value}", "قائمة المتابعة   {value}"),
    "row_formats": ("Formats   {value}", "الأنظمة   {value}"),
    "row_new_movies": ("New movies   {value}", "الأفلام الجديدة   {value}"),
    "row_language": ("Language   English", "اللغة   العربية"),
    "row_available": ("Available   {value}", "المتاح   {value}"),
    "all_movies": ("All movies", "كل الأفلام"),
    "all_formats": ("All", "الكل"),
    "on": ("On", "تعمل"),
    "off": ("Off", "متوقفة"),
    "next_14_days": ("next 14 days", "الأيام الـ14 القادمة"),

    "cinemas_title": ("Cinemas", "السينما"),
    "selected": ("selected", "مختارة"),
    "cinemas_help": (
        "Example: /cinemas almaza mall\n/cinemas all for every cinema",
        "مثال: /cinemas almaza mall\n/cinemas all لكل السينمات",
    ),
    "cinemas_saved": ("Alerts and /today now cover these cinemas.", "التنبيهات و/today تشمل الآن هذه السينمات."),
    "cinemas_unknown": ("I don't know: {words}", "لا أعرف: {words}"),

    "formats_title": ("Formats", "الأنظمة"),
    "formats_help": (
        "Example: /formats imax 4dx\n/formats all for every format",
        "مثال: /formats imax 4dx\n/formats all لكل الأنظمة",
    ),
    "formats_all": ("Every format again.", "كل الأنظمة من جديد."),
    "formats_saved": ("Alerts and /today now only show these formats.", "التنبيهات و/today تعرض الآن هذه الأنظمة فقط."),

    "newmovies_title": ("New movies", "الأفلام الجديدة"),
    "newmovies_help": (
        "When on, a watchlist doesn't hide brand-new movies or coming-soon "
        "titles.\n/newmovies on or /newmovies off",
        "عند التشغيل، لا تُخفي قائمة المتابعة الأفلام الجديدة أو القادمة قريبًا.\n"
        "/newmovies on أو /newmovies off",
    ),
    "newmovies_on": (
        "<b>New movies on</b>\nYou'll hear about brand-new movies even with a watchlist.",
        "<b>الأفلام الجديدة تعمل</b>\nستعرف بالأفلام الجديدة حتى مع قائمة المتابعة.",
    ),
    "newmovies_off": (
        "<b>New movies off</b>\nWith a watchlist you'll only hear about watched movies.",
        "<b>الأفلام الجديدة متوقفة</b>\nمع قائمة المتابعة ستصلك تنبيهات أفلامها فقط.",
    ),

    "watch_which": ("Tell me which movie, for example:\n/watch dune", "اكتب اسم الفيلم، مثلًا:\n/watch dune"),
    "watch_already": ("You're already watching \"{term}\".", "أنت تتابع \"{term}\" بالفعل."),
    "watch_full": (
        "Your watchlist is full ({n}). Use /unwatch first.",
        "قائمة المتابعة ممتلئة ({n}). استخدم /unwatch أولًا.",
    ),
    "watching": ("Watching {term}", "تتابع {term}"),
    "showing_now": ("Showing now", "يُعرض الآن"),
    "not_showing_yet": (
        "Not showing yet. You'll get an alert as soon as it appears.",
        "لا يُعرض بعد. ستصلك رسالة فور ظهوره.",
    ),
    "watch_only": ("Alerts are now for your watchlist only{extra}.", "التنبيهات الآن لقائمة المتابعة فقط{extra}."),
    "watch_extra": (
        ", plus brand-new movies (/newmovies off to stop)",
        "، مع الأفلام الجديدة (/newmovies off للإيقاف)",
    ),
    "unwatch_which": (
        "Tell me which movie, for example:\n/unwatch dune\nor /unwatch all",
        "اكتب اسم الفيلم، مثلًا:\n/unwatch dune\nأو /unwatch all",
    ),
    "unwatch_cleared": (
        "<b>Watchlist cleared</b>\nAlerts for every movie again.",
        "<b>تم مسح قائمة المتابعة</b>\nتنبيهات لكل الأفلام من جديد.",
    ),
    "unwatch_missing": ("\"{term}\" isn't on your watchlist.", "\"{term}\" ليس في قائمة المتابعة."),
    "removed_term": ("Removed {term}", "تمت إزالة {term}"),
    "watchlist_title": ("Watchlist", "قائمة المتابعة"),
    "watchlist_empty": (
        "Empty, so you get alerts for every movie.\nAdd one with /watch dune",
        "فارغة، لذلك تصلك تنبيهات كل الأفلام.\nأضف فيلمًا بـ /watch dune",
    ),

    "day_none_listed": ("No showtimes listed for {when} yet.", "لا توجد مواعيد {when} بعد."),
    "day_none_filtered": (
        "None of {what} are showing {when}.\nSend /{command} all to see everything.",
        "لا يوجد عرض لـ{what} {when}.\nأرسل /{command} all لعرض كل شيء.",
    ),
    "day_none_left": ("No more showtimes today.", "لا مزيد من العروض اليوم."),
    "day_none": ("No showtimes {when}.", "لا توجد عروض {when}."),
    "when_today": ("today", "اليوم"),
    "when_tomorrow": ("tomorrow", "غدًا"),
    "when_rest_of_today": ("for the rest of today", "لبقية اليوم"),
    "what_watchlist": ("your watchlist movies", "أفلام قائمة المتابعة"),
    "what_formats": ("showtimes in your formats", "عروض أنظمتك"),
    "only_filters": ("Your {what} only · /{command} all for everything", "{what} فقط · /{command} all لعرض كل شيء"),
    "filter_watchlist": ("watchlist", "قائمة المتابعة"),
    "filter_formats": ("formats", "أنظمتك"),
    "filter_cinemas": ("cinemas", "سينماتك"),
    "and": (" and ", " و"),

    "lang_set": ("<b>Language</b>\nEnglish", "<b>اللغة</b>\nالعربية"),
    "lang_help": ("/lang en or /lang ar", "/lang en أو /lang ar"),

    "finished_one": (
        "{names} has finished showing, so I removed it from your watchlist.",
        "انتهى عرض {names}، لذلك أزلته من قائمة المتابعة.",
    ),
    "finished_many": (
        "{names} have finished showing, so I removed them from your watchlist.",
        "انتهى عرض {names}، لذلك أزلتها من قائمة المتابعة.",
    ),
    "still_watching": ("Still watching: {names}", "ما زلت تتابع: {names}"),
    "watchlist_now_empty": (
        "Your watchlist is empty, so you'll get alerts for every movie again.",
        "قائمة المتابعة فارغة، لذلك ستصلك تنبيهات كل الأفلام من جديد.",
    ),
}


def t(lang, key, **values):

    english, arabic = TEXT[key]

    text = arabic if lang_of(lang) == "ar" else english

    return text.format(**values) if values else text


def pretty_date(date, lang="en"):
    """2026-12-26 -> "Sat 26 Dec" or "السبت 26 ديسمبر"."""

    day = datetime.strptime(date, "%Y-%m-%d")

    if lang_of(lang) == "ar":
        return f"{DAYS_AR[day.weekday()]} {day.day} {MONTHS_AR[day.month - 1]}"

    return day.strftime("%a %d %b")


def day_label(date, lang="en", today=None):
    """"Today · Fri 25 Dec", "Tomorrow · Sat 26 Dec" or just the date."""

    today = today or datetime.now(CAIRO).date()
    day = datetime.strptime(date, "%Y-%m-%d").date()

    if day == today:
        return f"{t(lang, 'today')} · {pretty_date(date, lang)}"

    if day == today + timedelta(days=1):
        return f"{t(lang, 'tomorrow')} · {pretty_date(date, lang)}"

    return pretty_date(date, lang)


def clock_time(time_text, lang="en"):
    """"9:30pm" -> "9:30 PM" or "9:30 م" (VOX's text is kept if it looks different)."""

    match = re.fullmatch(r"(\d{1,2}:\d{2})\s*([ap])m", time_text.strip().lower())

    if not match:
        return time_text

    if lang_of(lang) == "ar":
        return f"{match.group(1)} {'ص' if match.group(2) == 'a' else 'م'}"

    return f"{match.group(1)} {match.group(2).upper()}M"


def duration(text, lang="en"):
    """"150 min" -> "2 hr 30 min" or "2 س 30 د"."""

    match = re.fullmatch(r"(\d+)\s*min", (text or "").strip())

    if not match:
        return text

    hours, minutes = divmod(int(match.group(1)), 60)

    hr, mn = ("س", "د") if lang_of(lang) == "ar" else ("hr", "min")

    if not hours:
        return f"{minutes} {mn}"

    return f"{hours} {hr} {minutes} {mn}" if minutes else f"{hours} {hr}"


def movies_count(n, lang="en"):

    if lang_of(lang) != "ar":
        return f"{n} movie" + ("" if n == 1 else "s")

    if n == 1:
        return "فيلم واحد"

    if n == 2:
        return "فيلمان"

    if 3 <= n <= 10:
        return f"{n} أفلام"

    return f"{n} فيلمًا"


def join_list(items, lang="en"):
    """["a", "b"] -> "a, b" (Arabic uses its own comma)."""

    return ("، " if lang_of(lang) == "ar" else ", ").join(items)


def cinema_name(slug, lang="en", short=True):

    info = cinema_info(slug)

    if lang_of(lang) == "ar":
        return info["short_ar"] if short else info["name_ar"]

    return info["short"] if short else info["name"]
