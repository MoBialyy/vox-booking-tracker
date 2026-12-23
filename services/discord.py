import requests

from config import DISCORD_WEBHOOK
from services.messages import render_discord

MAX_LENGTH = 1900

HEADER = "🎬 **VOX Booking Update**\n\n"


def _post(content):

    if not DISCORD_WEBHOOK:
        return

    response = requests.post(
        DISCORD_WEBHOOK,
        json={"content": content},
        timeout=30,
    )

    if not response.ok:
        print(f"Discord send failed: {response.status_code} {response.text}")


def _lines(blocks):
    """Splits blocks into lines short enough for one Discord message."""

    for block in blocks:

        for line in block.split("\n"):
            yield line[: MAX_LENGTH - len(HEADER)]

        yield ""


def send_notification(events):

    if not events:
        return

    current = HEADER

    for line in _lines(render_discord(events)):

        if len(current) + len(line) + 1 > MAX_LENGTH:

            _post(current)

            current = HEADER

        current += line + "\n"

    if current.strip() != HEADER.strip():
        _post(current)


def send_text(text):
    """Sends a plain message, used for health alerts."""

    _post(text[:MAX_LENGTH])
