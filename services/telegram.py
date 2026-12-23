import html

import requests

from config import TELEGRAM_API
from services.telegram_users import load_users, remove_user

# Telegram rejects messages over 4096 characters.
MAX_LENGTH = 4000

HEADER = "🎬 <b>VOX Booking Update</b>\n\n"


def build_messages(changes):

    messages = []

    current = HEADER

    for change in changes:

        # HTML mode: escape movie titles so characters like < or & can't
        # break the message (Markdown failed on _ and * in titles).
        line = html.escape(change) + "\n"

        if len(current) + len(line) > MAX_LENGTH and current != HEADER:

            messages.append(current)

            current = HEADER

        current += line

    if current != HEADER:
        messages.append(current)

    return messages


def send_notification(changes):

    if not changes:
        return

    users = load_users()

    if not users:
        return

    messages = build_messages(changes)

    for user in users:

        chat_id = user["chat_id"]

        for message in messages:

            try:

                response = requests.post(
                    f"{TELEGRAM_API}/sendMessage",
                    json={
                        "chat_id": chat_id,
                        "text": message,
                        "parse_mode": "HTML",
                    },
                    timeout=30,
                )

            except requests.RequestException as e:

                print(f"Telegram send failed for {chat_id}: {e}")
                break

            if response.status_code == 403:

                # The user blocked the bot or deleted their account.
                print(f"Removing {chat_id}: {response.text}")
                remove_user(chat_id)
                break

            if not response.ok:

                print(
                    f"Telegram send failed for {chat_id}: "
                    f"{response.status_code} {response.text}"
                )
                break
