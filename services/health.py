"""
Tracks failing runs in a row and alerts the owner once, then again when
things recover. State lives in data/health.json so it survives between
GitHub Actions runs.
"""

import html
import json
from pathlib import Path

from config import redact
from services.discord import send_text as send_discord_text
from services.telegram import send_admin

HEALTH_FILE = Path("data/health.json")

# At one run every 2 minutes, 5 failures is about 10 minutes of trouble.
ALERT_AFTER = 5

DEFAULT = {"failures": 0, "alerted": False, "last_error": ""}


def load_health():

    if not HEALTH_FILE.exists():
        return dict(DEFAULT)

    with open(HEALTH_FILE, "r", encoding="utf-8") as f:
        return {**DEFAULT, **json.load(f)}


def save_health(state):

    HEALTH_FILE.parent.mkdir(exist_ok=True)

    with open(HEALTH_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=4, ensure_ascii=False)


def _alert(text):
    """text is Telegram HTML; Discord gets the same text as markdown."""

    discord_text = html.unescape(text.replace("<b>", "**").replace("</b>", "**"))

    for send, message in ((send_admin, text), (send_discord_text, discord_text)):

        try:
            send(message)
        except Exception as e:
            print(f"Health alert failed: {redact(e)}")


def record(problems):
    """
    problems: list of strings describing what went wrong this run;
    empty means the run was healthy.
    """

    state = load_health()

    before = dict(state)

    if problems:

        state["failures"] += 1
        state["last_error"] = redact("; ".join(problems))[:500]

        print(f"Health: failure {state['failures']} in a row: {state['last_error']}")

        if state["failures"] >= ALERT_AFTER and not state["alerted"]:

            _alert(
                "⚠️ <b>VOX tracker needs attention</b>\n\n"
                f"The last {state['failures']} runs failed.\n"
                f"Latest problem: {html.escape(state['last_error'])}\n\n"
                "New showtimes may be missed until it's fixed. "
                "You'll get a message when it recovers."
            )

            state["alerted"] = True

    else:

        if state["alerted"]:
            _alert("✅ <b>VOX tracker recovered</b>\n\nScans are working again.")

        state = dict(DEFAULT)

    # Only write when something changed, to avoid a commit every run.
    if state != before:
        save_health(state)
