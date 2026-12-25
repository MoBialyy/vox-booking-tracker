from dotenv import load_dotenv
import os

load_dotenv()

BASE_URL = "https://egy.voxcinemas.com"

# VOX's cinemas in Egypt. slug is VOX's own id (used in its URLs).
# aliases: what subscribers can type after /cinemas.
CINEMAS = [
    {
        "slug": "city-centre-almaza",
        "name": "City Centre Almaza",
        "short": "Almaza",
        "name_ar": "سيتي سنتر ألماظة",
        "short_ar": "ألماظة",
        "aliases": ["1", "almaza", "city centre almaza", "city center almaza", "ألماظة", "الماظة"],
    },
    {
        "slug": "mall-of-egypt",
        "name": "Mall of Egypt",
        "short": "Mall of Egypt",
        "name_ar": "مول مصر",
        "short_ar": "مول مصر",
        "aliases": ["2", "mall", "moe", "mall of egypt", "مول مصر", "مول"],
    },
    {
        "slug": "city-centre-alexandria",
        "name": "City Centre Alexandria",
        "short": "Alexandria",
        "name_ar": "سيتي سنتر الإسكندرية",
        "short_ar": "الإسكندرية",
        "aliases": ["3", "alex", "alexandria", "city centre alexandria",
                    "city center alexandria", "الإسكندرية", "الاسكندرية", "اسكندرية"],
    },
]

CINEMA_SLUGS = [c["slug"] for c in CINEMAS]

# Subscribers from before multi-cinema support stay on this one.
DEFAULT_CINEMA = "city-centre-almaza"


def cinema_info(slug):

    for cinema in CINEMAS:
        if cinema["slug"] == slug:
            return cinema

    return {"slug": slug, "name": slug, "short": slug, "name_ar": slug, "short_ar": slug, "aliases": []}


def showtimes_url(slug=DEFAULT_CINEMA):

    return f"{BASE_URL}/showtimes?c={slug}"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/138.0.0.0 Safari/537.36"
    )
}

DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

# Your own Telegram chat ID: health alerts go here (optional).
TELEGRAM_ADMIN_CHAT_ID = os.getenv("TELEGRAM_ADMIN_CHAT_ID")

# Fernet key that encrypts data/telegram_users.enc (required).
SUBSCRIBERS_KEY = os.getenv("SUBSCRIBERS_KEY")

TELEGRAM_API = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"


def redact(text):
    """Hides the bot token and Discord webhook in error text before it is
    printed or saved (data/ is committed to a public repo)."""

    text = str(text)

    for secret in (TELEGRAM_BOT_TOKEN, DISCORD_WEBHOOK):
        if secret:
            text = text.replace(secret, "<hidden>")

    return text
