"""
Subscriber list, stored encrypted because data/ is committed to a public
repo. The key comes from the SUBSCRIBERS_KEY secret (a Fernet key).

Each user: {"chat_id", "username", "first_name", "cinemas": [slugs],
            "watch": [terms], "formats": [formats], "new_movies": bool,
            "lang": "en" | "ar"}
See services/watchlist.py for what each setting means; missing settings
mean the defaults (every movie, every format, new movies on).
"""

import json
from pathlib import Path

from cryptography.fernet import Fernet

from config import CINEMA_SLUGS, SUBSCRIBERS_KEY

USERS_FILE = Path("data/telegram_users.enc")

# The old plain-text file. Converted to the encrypted file on first load.
LEGACY_FILE = Path("data/telegram_users.json")


def _fernet():

    if not SUBSCRIBERS_KEY:
        raise RuntimeError("SUBSCRIBERS_KEY is not set; cannot read subscribers")

    return Fernet(SUBSCRIBERS_KEY.encode())


def save_users(users):

    USERS_FILE.parent.mkdir(exist_ok=True)

    data = json.dumps(users, ensure_ascii=False).encode("utf-8")

    USERS_FILE.write_bytes(_fernet().encrypt(data))

    if LEGACY_FILE.exists():
        LEGACY_FILE.unlink()


def load_users():

    if USERS_FILE.exists():

        data = _fernet().decrypt(USERS_FILE.read_bytes())

        return json.loads(data.decode("utf-8"))

    if LEGACY_FILE.exists():

        with open(LEGACY_FILE, "r", encoding="utf-8") as f:
            users = json.load(f)

        # Encrypt it now and remove the plain-text copy.
        save_users(users)

        return users

    return []


def get_user(chat_id):

    for user in load_users():
        if user["chat_id"] == chat_id:
            return user

    return None


def add_user(chat_id, username, first_name, lang="en"):
    """New subscribers follow every cinema until they choose with /cinemas."""

    users = load_users()

    for user in users:

        if user["chat_id"] == chat_id:
            return

    users.append(
        {
            "chat_id": chat_id,
            "username": username,
            "first_name": first_name,
            "cinemas": list(CINEMA_SLUGS),
            "lang": lang,
            "watch": [],
        }
    )

    save_users(users)


def remove_user(chat_id):

    users = load_users()

    users = [
        user
        for user in users
        if user["chat_id"] != chat_id
    ]

    save_users(users)


def set_setting(chat_id, key, value):
    """Sets one subscriber setting. Returns False if not subscribed."""

    users = load_users()

    for user in users:

        if user["chat_id"] == chat_id:

            user[key] = value
            save_users(users)
            return True

    return False


def set_watch(chat_id, terms):
    """Replaces a subscriber's watchlist. Returns False if not subscribed."""

    return set_setting(chat_id, "watch", terms)
