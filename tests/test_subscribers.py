import json
from pathlib import Path

import pytest

import services.telegram_users as users
from services.watchlist import filter_events, matches


def test_watchlist_matching():

    assert matches("Dune: Part Three", ["dune"])
    assert matches("Dune: Part Three", ["DUNE part"])
    assert matches("Avengers: Doomsday (Infinity Vision)", ["avengers"])
    assert not matches("Hexed", ["dune"])
    assert matches("Hexed", [])           # empty watchlist = everything


def test_filter_events():

    events = [
        {"kind": "new_date", "date": "d", "titles": ["Dune: Part Three", "Hexed"]},
        {"kind": "movie", "title": "Dune: Part Three"},
        {"kind": "movie", "title": "Hexed"},
        {"kind": "removed", "items": [("Hexed", "d")], "dates": ["d2"]},
    ]

    kept = filter_events(events, {"watch": ["dune"]})

    assert [e["kind"] for e in kept] == ["new_date", "movie"]
    assert kept[0]["titles"] == ["Dune: Part Three"]
    assert events[0]["titles"] == ["Dune: Part Three", "Hexed"]    # original untouched
    assert filter_events(events, {}) == events


def test_file_is_encrypted():

    users.add_user(1039, "someone", "Mo")

    raw = Path("data/telegram_users.enc").read_bytes()

    assert b"someone" not in raw and b"1039" not in raw
    assert users.load_users() == [{"chat_id": 1039, "username": "someone", "first_name": "Mo",
                                   "cinemas": ["city-centre-almaza", "mall-of-egypt",
                                               "city-centre-alexandria"],
                                   "lang": "en", "watch": []}]


def test_plain_text_file_is_converted():

    legacy = [{"chat_id": 1, "username": "a", "first_name": "A"}]

    Path("data/telegram_users.json").write_text(json.dumps(legacy), encoding="utf-8")

    assert users.load_users() == legacy
    assert not Path("data/telegram_users.json").exists()
    assert Path("data/telegram_users.enc").exists()
    assert users.load_users() == legacy


def test_missing_key_fails_clearly(monkeypatch):

    users.add_user(1, "a", "A")

    monkeypatch.setattr(users, "SUBSCRIBERS_KEY", None)

    with pytest.raises(RuntimeError, match="SUBSCRIBERS_KEY"):
        users.load_users()


def test_add_remove_and_watch():

    users.add_user(1, "a", "A")
    users.add_user(1, "a", "A")          # no duplicate
    users.add_user(2, "b", "B")

    assert users.set_watch(1, ["dune"])
    assert not users.set_watch(3, ["dune"])
    assert users.get_user(1)["watch"] == ["dune"]

    users.remove_user(1)

    assert [u["chat_id"] for u in users.load_users()] == [2]
