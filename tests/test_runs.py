"""Sending, health alerts and full runs of app.main()."""

import copy
import json
from datetime import datetime
from pathlib import Path

import pytest

import app
from config import CINEMA_SLUGS
import services.health as health
import services.telegram as telegram
import services.telegram_users as users
from config import redact
from conftest import ADMIN_CHAT_ID, FakeResponse
from services.snapshot import CAIRO


def test_redact_hides_secrets():

    text = redact("POST https://api.telegram.org/bot123456:TEST-TOKEN/sendMessage https://discord.test/webhook/SECRET")

    assert "TEST-TOKEN" not in text and "SECRET" not in text
    assert text.count("<hidden>") == 2


def test_alerts_follow_watchlists(day, telegram_outbox):

    users.add_user(1, "all", "All")
    users.add_user(2, "fan", "Fan")
    users.set_watch(2, ["dune"])

    events = [
        {"kind": "movie", "slug": "dune-part-three", "title": "Dune: Part Three", "info": {},
         "dates": [{"date": "2026-12-25", "new_on_date": False,
                    "showtimes": [{"id": "1", "format": "IMAX", "time": "9:00pm", "url": "u"}]}]},
        {"kind": "movie", "slug": "hexed", "title": "Hexed", "info": {},
         "dates": [{"date": "2026-12-25", "new_on_date": False,
                    "showtimes": [{"id": "2", "format": "Standard", "time": "1:00pm", "url": "u"}]}]},
    ]

    telegram.send_notification(events)

    to = lambda chat: [m["text"] for m in telegram_outbox if m.get("chat_id") == chat]

    assert len(to(1)) == 2
    assert len(to(2)) == 1 and "Dune" in to(2)[0]
    assert telegram_outbox[0]["reply_markup"]["inline_keyboard"][0][0]["text"] == "Open in VOX"


def test_blocked_user_is_removed(monkeypatch):

    users.add_user(1, "blocked", "B")
    users.add_user(2, "ok", "O")

    monkeypatch.setattr(telegram.requests, "post", lambda url, json=None, timeout=None:
                        FakeResponse(403 if json["chat_id"] == 1 else 200))

    telegram.send_notification([{"kind": "removed", "items": [("X", "2099-01-02")], "dates": []}])

    assert [u["chat_id"] for u in users.load_users()] == [2]


def test_poster_is_shown_above_alert(telegram_outbox):

    users.add_user(1, "a", "A")

    telegram.send_notification([{"kind": "movie", "slug": "x", "title": "X",
                                 "info": {"poster": "https://assets.voxcinemas.com/p.jpg"},
                                 "dates": [{"date": "2026-12-25", "new_on_date": True,
                                            "showtimes": [{"id": "1", "format": "IMAX",
                                                           "time": "9:00pm", "url": "u"}]}]}])

    assert telegram_outbox[0]["link_preview_options"] == {
        "url": "https://assets.voxcinemas.com/p.jpg", "prefer_large_media": True,
        "show_above_text": True}


def test_health_alerts_once_then_recovers(telegram_outbox):

    for _ in range(health.ALERT_AFTER - 1):
        health.record(["VOX unreachable"])

    assert telegram_outbox == []

    health.record(["VOX unreachable"])
    health.record(["VOX unreachable"])

    admin = [m for m in telegram_outbox if m.get("chat_id") == str(ADMIN_CHAT_ID)]
    discord = [m for m in telegram_outbox if "discord" in m["url"]]

    assert len(admin) == 1 and "needs attention" in admin[0]["text"]
    assert len(discord) == 1 and "**VOX tracker needs attention**" in discord[0]["content"]

    health.record([])

    assert "recovered" in telegram_outbox[-2]["text"] + telegram_outbox[-1].get("content", "")
    assert health.load_health()["failures"] == 0


def test_health_never_saves_secrets():

    health.record(["Telegram commands could not be read (/bot123456:TEST-TOKEN/getUpdates)"])

    saved = Path("data/health.json").read_text()

    assert "TEST-TOKEN" not in saved and "<hidden>" in saved


@pytest.fixture
def quiet_run(monkeypatch, telegram_outbox):
    """app.main() with Telegram commands skipped and VOX replaced by stubs."""

    monkeypatch.setattr(app, "check_updates", lambda: None)

    # An even minute that is not a coming-soon minute: a plain full scan.
    monkeypatch.setattr(app, "trigger_time", lambda: datetime(2026, 12, 24, 20, 2, tzinfo=CAIRO))
    monkeypatch.setattr(app, "load_coming_soon", lambda: {})

    return telegram_outbox


def write_snapshot(data):

    Path("data/snapshot.json").write_text(json.dumps(data), encoding="utf-8")


def saved():

    return json.loads(Path("data/snapshot.json").read_text(encoding="utf-8"))


ALMAZA = "city-centre-almaza"


def test_full_run_sends_alert_and_records_change(day, quiet_run, monkeypatch):

    users.add_user(1, "a", "A")

    old = {"2099-01-01": copy.deepcopy(day)}
    new = copy.deepcopy(old)
    new["2099-01-01"]["dune-part-three"]["showtimes"]["NEW"] = {
        "format": "IMAX", "time": "11:59pm", "url": "https://egy.voxcinemas.com/booking/NEW"}

    write_snapshot(old)

    monkeypatch.setattr(app, "build_snapshot", lambda cinema=None: (copy.deepcopy(new), []))

    app.main()

    telegram_alerts = [m for m in quiet_run if m.get("chat_id") == 1]

    # Only Almaza had saved data; the other two cinemas get a silent baseline.
    assert len(telegram_alerts) == 1 and "11:59 PM" in telegram_alerts[0]["text"]
    assert "· Almaza ·" in telegram_alerts[0]["text"]
    assert saved()[ALMAZA] == new
    assert set(saved()) == {ALMAZA, "mall-of-egypt", "city-centre-alexandria"}
    assert "1 movie with new showtimes" in Path("data/stats.json").read_text()


def test_old_snapshot_format_saves_baseline_quietly(day, quiet_run, monkeypatch):

    users.add_user(1, "a", "A")

    write_snapshot({"2099-01-01": {"Dune": 1}})

    monkeypatch.setattr(app, "build_snapshot", lambda cinema=None: ({"2099-01-01": day}, []))

    app.main()

    assert quiet_run == []
    assert saved() == {slug: {"2099-01-01": day} for slug in CINEMA_SLUGS}


def test_site_down_changes_nothing(day, quiet_run, monkeypatch):

    write_snapshot({"2099-01-01": day})

    monkeypatch.setattr(app, "build_snapshot", lambda cinema=None: ({}, ["2099-01-01"] * 14))

    app.main()

    assert json.loads(Path("data/snapshot.json").read_text()) == {"2099-01-01": day}
    assert health.load_health()["failures"] == 1


def test_failed_page_keeps_old_data(day, quiet_run, monkeypatch):

    users.add_user(1, "a", "A")

    old = {"2099-01-01": day, "2099-01-02": day}

    write_snapshot(old)

    monkeypatch.setattr(app, "build_snapshot", lambda cinema=None: ({"2099-01-01": copy.deepcopy(day)}, ["2099-01-02"]))

    app.main()

    assert quiet_run == []
    assert saved()[ALMAZA] == old


def test_each_cinema_alerts_only_its_followers(day, quiet_run, monkeypatch):

    users.add_user(1, "a", "A")                       # new: every cinema
    users.add_user(2, "b", "B")
    users.set_setting(2, "cinemas", [ALMAZA])         # Almaza only
    users.add_user(3, "c", "C")
    users.set_setting(3, "lang", "ar")

    old = {slug: {"2099-01-01": copy.deepcopy(day)} for slug in CINEMA_SLUGS}
    write_snapshot(old)

    def scan(cinema=None):
        days = copy.deepcopy(old[cinema])
        if cinema == "mall-of-egypt":
            days["2099-01-01"]["dune-part-three"]["showtimes"]["MOE"] = {
                "format": "IMAX", "time": "11:59pm", "url": "https://egy.voxcinemas.com/booking/MOE"}
        return days, []

    monkeypatch.setattr(app, "build_snapshot", scan)

    app.main()

    to = lambda chat: [m["text"] for m in quiet_run if m.get("chat_id") == chat]

    assert len(to(1)) == 1 and "· Mall of Egypt ·" in to(1)[0]
    assert to(2) == []
    assert "مواعيد جديدة · مول مصر" in to(3)[0] and "11:59 م" in to(3)[0]


def test_crash_is_recorded_and_fails_the_run(quiet_run, monkeypatch):

    def boom(cinema=None):
        raise ValueError("boom")

    monkeypatch.setattr(app, "build_snapshot", boom)

    with pytest.raises(SystemExit) as exit_info:
        app.main()

    assert exit_info.value.code == 1
    assert "Crash: ValueError: boom" in health.load_health()["last_error"]
