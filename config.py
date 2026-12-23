from dotenv import load_dotenv
import os

load_dotenv()

BASE_URL = "https://egy.voxcinemas.com"

CINEMA = {
    "name": "City Centre Almaza",
    "slug": "city-centre-almaza"
}

SHOWTIMES_URL = (
    f"{BASE_URL}/showtimes?c={CINEMA['slug']}"
)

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
