import time

import requests

from config import TELEGRAM_API, TELEGRAM_ADMIN_CHAT_ID, redact
from services.messages import render_telegram
from services.telegram_users import load_users, remove_user
from services.watchlist import filter_events


def _send(chat_id, text, buttons=None, image=None):
    """
    Sends one message. Returns the response, or None on a network error.
    image: optional picture URL shown large above the text (as a link
    preview, so the 4096-character text limit still applies).
    """

    if image:
        preview = {"url": image, "prefer_large_media": True, "show_above_text": True}
    else:
        preview = {"is_disabled": True}

    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "link_preview_options": preview,
    }

    if buttons:
        payload["reply_markup"] = {"inline_keyboard": buttons}

    try:

        return requests.post(
            f"{TELEGRAM_API}/sendMessage",
            json=payload,
            timeout=30,
        )

    except requests.RequestException as e:

        print(f"Telegram send failed for {chat_id}: {redact(e)}")
        return None


def send_notification(events):

    if not events:
        return

    users = load_users()

    if not users:
        return

    for user in users:

        chat_id = user["chat_id"]

        # Only this subscriber's cinemas, watchlist and formats, in their language.
        messages = render_telegram(filter_events(events, user), lang=user.get("lang", "en"))

        for text, buttons, image in messages:

            response = _send(chat_id, text, buttons, image)

            if response is None:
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

            # Stay well under Telegram's rate limits.
            time.sleep(0.05)


def send_admin(text):
    """Sends a plain-HTML message to the bot owner only, if configured."""

    if not TELEGRAM_ADMIN_CHAT_ID:
        return

    response = _send(TELEGRAM_ADMIN_CHAT_ID, text)

    if response is not None and not response.ok:
        print(f"Admin alert failed: {response.status_code} {response.text}")
