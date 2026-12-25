import json
from datetime import datetime
from pathlib import Path

import pytest

import services.telegram_updates as updates
import services.telegram_users as users
from conftest import ADMIN_CHAT_ID
from services.snapshot import CAIRO

ME = 1039


@pytest.fixture
def replies(monkeypatch):

    sent = []

    monkeypatch.setattr(updates, "reply", lambda chat_id, text, buttons=None: sent.append(
        {"chat_id": chat_id, "text": text, "buttons": buttons}))

    return sent


@pytest.fixture
def snapshot_file(day):

    Path("data/snapshot.json").write_text(
        json.dumps({"2026-12-24": day, "2026-12-25": day}), encoding="utf-8"
    )


def send(text, chat_id=ME):

    updates.handle_update({"message": {"text": text, "chat": {"id": chat_id, "username": "u",
                                                               "first_name": "F"}}})


def last(replies):

    return replies[-1]["text"]


def test_start_stop(replies):

    send("/start")
    assert "You're in" in last(replies) and users.get_user(ME)

    send("/stop")
    assert "Alerts off" in last(replies) and users.get_user(ME) is None


def test_watch_flow(replies, snapshot_file):

    send("/start")

    send("/watch dune")
    assert "Showing now\n<blockquote>Dune: Part Three</blockquote>" in last(replies)

    send("/watch  DUNE ")
    assert "already watching" in last(replies)

    send("/watch@VoxBot spider-man 9")
    assert "Not showing yet" in last(replies)

    send("/list")
    assert "<blockquote>dune\nspider-man 9</blockquote>" in last(replies)

    send("/unwatch dune")
    assert "Removed" in last(replies) and users.get_user(ME)["watch"] == ["spider-man 9"]

    send("/unwatch all")
    assert users.get_user(ME)["watch"] == []

    send("/watch")
    assert "Tell me which movie" in last(replies)


def test_watch_needs_subscription(replies):

    send("/watch dune")

    assert "Send /start first" in last(replies)


def test_unknown_messages_are_ignored(replies):

    send("hello")
    send("/unknown")

    assert replies == []


def fixed_now(monkeypatch, hour, minute=0):

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 24, hour, minute, tzinfo=CAIRO)

    monkeypatch.setattr(updates, "datetime", FixedDatetime)


def test_today_and_tomorrow(replies, snapshot_file, monkeypatch):

    fixed_now(monkeypatch, 19)

    send("/start")
    send("/today")

    today = last(replies)

    assert today.startswith("<b>Today</b>\nThu 24 Dec · Almaza\n")
    assert "12:30 PM" not in today and "7:30 PM" in today         # past times hidden
    assert replies[-1]["buttons"][0][0]["text"] == "Open in VOX"

    send("/tomorrow")
    assert "<b>Tomorrow</b>\nFri 25 Dec · Almaza" in last(replies) and "12:30 PM" in last(replies)


def test_today_respects_watchlist(replies, snapshot_file, monkeypatch):

    fixed_now(monkeypatch, 10)

    send("/start")
    send("/watch dune")
    send("/tomorrow")

    assert "Dune: Part Three" in last(replies) and "Hexed" not in last(replies)
    assert "/tomorrow all" in last(replies)

    send("/tomorrow all")
    assert "Hexed" in last(replies)


def test_stats_is_owner_only(replies, snapshot_file):

    send("/start")
    send("/stats")

    assert all("Bot stats" not in r["text"] for r in replies)


def test_stats_for_owner(replies, snapshot_file):

    users.add_user(1, "a", "A")
    users.add_user(2, "b", "B")
    users.set_watch(2, ["dune"])

    Path("data/stats.json").write_text(json.dumps(
        {"last_change": "2026-12-23T22:07:00+02:00", "last_change_summary": "1 new date"}))

    send("/stats", chat_id=ADMIN_CHAT_ID)

    text = last(replies)

    assert "Subscribers: 2 (1 with a watchlist, 0 in Arabic)" in text
    assert "Following: Almaza 2, Mall of Egypt 2, Alexandria 2" in text
    assert "Watched: dune (1)" in text
    assert "Scanning: 1 cinema, 2 dates, Thu 24 Dec to Fri 25 Dec" in text
    assert "Tracking: 11 movies, 128 showtimes" in text
    assert "Last change: Wed 23 Dec, 10:07 PM (1 new date)" in text
    assert "Health: OK" in text


def test_cinemas_command(replies):

    send("/start")
    assert users.get_user(ME)["cinemas"] == ["city-centre-almaza", "mall-of-egypt", "city-centre-alexandria"]

    send("/cinemas")
    assert "1. City Centre Almaza   selected" in last(replies)

    send("/cinemas mall of egypt, alex")
    assert users.get_user(ME)["cinemas"] == ["mall-of-egypt", "city-centre-alexandria"]
    assert "Cinemas   Mall of Egypt, Alexandria" in last(replies)

    send("/cinemas 1")
    assert users.get_user(ME)["cinemas"] == ["city-centre-almaza"]

    send("/cinemas zamalek")
    assert "I don't know: zamalek" in last(replies)
    assert users.get_user(ME)["cinemas"] == ["city-centre-almaza"]

    send("/cinemas all")
    assert len(users.get_user(ME)["cinemas"]) == 3


def test_old_subscribers_stay_on_almaza(replies):

    users.add_user(ME, "u", "F")
    data = users.load_users()
    del data[0]["cinemas"]                  # saved before multi-cinema support
    users.save_users(data)

    send("/status")
    assert "Cinemas   Almaza\n" in last(replies)


def test_lang_command_and_arabic_replies(replies):

    send("/start")
    send("/lang ar")
    assert users.get_user(ME)["lang"] == "ar"
    assert "العربية" in last(replies)

    send("/status")
    assert "تنبيهاتك" in last(replies)
    assert "السينما   ألماظة، مول مصر، الإسكندرية" in last(replies)

    send("/list")
    assert "قائمة المتابعة" in last(replies)

    send("/lang english")
    assert users.get_user(ME)["lang"] == "en"


def test_arabic_telegram_app_gets_arabic_by_default(replies):

    updates.handle_update({"message": {"text": "/start", "chat": {"id": 7}, "from": {"language_code": "ar"}}})

    assert users.get_user(7)["lang"] == "ar"
    assert "تم الاشتراك" in last(replies)


def test_check_updates_keeps_offset_when_key_missing(monkeypatch):

    users.add_user(1, "a", "A")

    monkeypatch.setattr(users, "SUBSCRIBERS_KEY", None)

    with pytest.raises(RuntimeError):
        updates.check_updates()

    assert not Path("data/telegram_offset.json").exists()
