import copy
import json
from datetime import datetime, timedelta
from pathlib import Path

import app
import services.telegram_updates as updates
import services.telegram_users as users
from services.snapshot import CAIRO
from services.watch_cleanup import GRACE, cleanup

NOW = datetime(2026, 12, 24, 20, 0, tzinfo=CAIRO)


def without(day, *slugs):

    day = copy.deepcopy(day)

    for slug in slugs:
        day.pop(slug, None)

    return {"city-centre-almaza": {"2026-12-24": day}}


def watching(*terms):

    users.add_user(1, "a", "A")
    users.set_watch(1, list(terms))


def test_finished_movie_is_removed_after_grace(day):

    watching("dune", "hexed")

    assert cleanup({"city-centre-almaza": {"2026-12-24": day}}, {}, NOW) == []          # both showing: marked seen

    gone = without(day, "dune-part-three")

    assert cleanup(gone, {}, NOW) == []                          # just disappeared
    assert cleanup(gone, {}, NOW + GRACE - timedelta(minutes=1)) == []

    notices = cleanup(gone, {}, NOW + GRACE)

    assert len(notices) == 1 and notices[0][0] == 1
    assert "\"dune\" has finished showing" in notices[0][1]
    assert "Still watching: hexed" in notices[0][1]
    assert users.get_user(1)["watch"] == ["hexed"]


def test_movie_that_returns_is_kept(day):

    watching("dune")

    cleanup({"city-centre-almaza": {"2026-12-24": day}}, {}, NOW)
    cleanup(without(day, "dune-part-three"), {}, NOW)

    assert cleanup({"city-centre-almaza": {"2026-12-24": day}}, {}, NOW + timedelta(hours=2)) == []
    assert cleanup(without(day, "dune-part-three"), {}, NOW + GRACE) == []   # timer restarted
    assert users.get_user(1)["watch"] == ["dune"]


def test_unreleased_movie_is_never_removed(day):

    watching("spider-man 9")

    for hours in (0, 48, 500):
        assert cleanup({"city-centre-almaza": {"2026-12-24": day}}, {}, NOW + timedelta(hours=hours)) == []

    assert users.get_user(1)["watch"] == ["spider-man 9"]


def test_coming_soon_counts_as_still_around(day):

    watching("dune")

    cleanup({"city-centre-almaza": {"2026-12-24": day}}, {}, NOW)

    soon = {"dune-part-three": {"title": "Dune: Part Three", "release": None, "poster": None}}

    assert cleanup(without(day, "dune-part-three"), soon, NOW + 2 * GRACE) == []


def test_empty_watchlist_means_every_alert_again(day):

    watching("dune")

    cleanup({"city-centre-almaza": {"2026-12-24": day}}, {}, NOW)
    cleanup(without(day, "dune-part-three"), {}, NOW)

    notices = cleanup(without(day, "dune-part-three"), {}, NOW + GRACE)

    assert "alerts for every movie again" in notices[0][1]
    assert users.get_user(1)["watch"] == []


def test_watch_command_marks_showing_movie_as_seen(day, monkeypatch):

    Path("data/snapshot.json").write_text(json.dumps({"2026-12-24": day}), encoding="utf-8")

    monkeypatch.setattr(updates, "reply", lambda *a, **k: None)

    users.add_user(1, "a", "A")

    updates.handle_update({"message": {"text": "/watch dune", "chat": {"id": 1}}})
    updates.handle_update({"message": {"text": "/watch spider-man 9", "chat": {"id": 1}}})

    assert users.get_user(1)["watch_seen"] == ["dune"]


def test_full_run_skips_cleanup_after_failed_page(day, monkeypatch, telegram_outbox):

    watching("dune")

    Path("data/snapshot.json").write_text(json.dumps({"2026-12-24": day}), encoding="utf-8")

    monkeypatch.setattr(app, "check_updates", lambda: None)
    monkeypatch.setattr(app, "trigger_time", lambda: datetime(2026, 12, 24, 20, 2, tzinfo=CAIRO))
    monkeypatch.setattr(app, "load_coming_soon", lambda: {})

    called = []

    monkeypatch.setattr(app, "cleanup_watchlists", lambda *a: called.append(1) or [])

    monkeypatch.setattr(app, "build_snapshot", lambda cinema=None: (copy.deepcopy({"2026-12-24": day}), ["2026-12-25"]))
    app.main()
    assert called == []

    monkeypatch.setattr(app, "build_snapshot", lambda cinema=None: (copy.deepcopy({"2026-12-24": day}), []))
    app.main()
    assert called == [1]
