"""
Format alerts, coming soon, format filter, quick date check, no sold-out
or unavailable messages, and the /newmovies setting.
"""

import copy
import json
from datetime import datetime
from pathlib import Path

import pytest

import app
import services.coming_soon as coming_soon
import services.snapshot as snapshot_module
import services.telegram_updates as updates
import services.telegram_users as users
from conftest import FIXTURES
from config import CINEMA_SLUGS
from services.comparer import compare_snapshots
from services.messages import render_discord, render_telegram
from services.parser import parse_coming_soon, parse_date_bar
from services.snapshot import CAIRO
from services.watchlist import filter_events

TODAY = "2026-12-24"
D2 = "2026-12-25"

DATE_BAR = """
<nav class="date-filter"><ol>
  <li><span>Today</span></li>
  <li><a href="/showtimes?c=city-centre-almaza&amp;d=20261225">Tomorrow</a></li>
  <li><a href="/showtimes?c=city-centre-almaza&amp;d=20261226">Sat 26 Dec</a></li>
</ol></nav>
"""


# ---------- parsing ----------


def test_date_bar():

    assert parse_date_bar(DATE_BAR, TODAY) == [TODAY, "2026-12-25", "2026-12-26"]
    assert parse_date_bar("<html></html>", TODAY) == []


def test_coming_soon_page():

    movies = parse_coming_soon((FIXTURES / "coming_soon.html").read_text(encoding="utf-8"))

    assert len(movies) == 11
    assert movies["the-beekeeper-2"]["title"] == "The Beekeeper 2"
    assert movies["the-beekeeper-2"]["release"] == "14 January 2027"
    assert movies["the-beekeeper-2"]["poster"].startswith("https://assets.voxcinemas.com/")
    assert movies["artificial"]["poster"] is None          # placeholder image dropped


# ---------- D: new formats, brand-new movies ----------


def two_days(day):

    return {TODAY: copy.deepcopy(day), D2: copy.deepcopy(day)}


def test_new_format_is_flagged(day):

    old = two_days(day)
    new = two_days(day)

    new[D2]["dune-part-three"]["showtimes"]["NEW"] = {"format": "4DX", "time": "9:00pm", "url": "u"}

    event = compare_snapshots(old, new, TODAY)[0]

    assert event["new_formats"] == ["4DX"] and event["brand_new"] is False

    text, _, _ = render_telegram([event])[0]

    assert "\nNow in 4DX · " in text


def test_extra_showtime_in_known_format_is_not_flagged(day):

    new = two_days(day)
    new[D2]["dune-part-three"]["showtimes"]["NEW"] = {"format": "IMAX", "time": "9:00pm", "url": "u"}

    assert compare_snapshots(two_days(day), new, TODAY)[0]["new_formats"] == []


def test_brand_new_movie(day):

    old = two_days(day)

    for date in old:
        del old[date]["hexed"]

    event = compare_snapshots(old, two_days(day), TODAY)[0]

    assert event["brand_new"] is True and event["new_formats"] == []
    assert render_telegram([event])[0][0].startswith("<b>Hexed</b>\nNew movie · ")


# ---------- E: no sold-out or unavailable messages ----------


def test_sold_out_and_back_on_sale_send_nothing(day):

    old = two_days(day)
    new = two_days(day)

    dune = list(new[D2]["dune-part-three"]["showtimes"])
    new[D2]["dune-part-three"]["showtimes"][dune[0]]["url"] = None              # sells out

    assert compare_snapshots(old, new, TODAY) == []
    assert new[D2]["dune-part-three"]["showtimes"][dune[0]]["announced"] is True

    # Back on sale the next run: it was bookable before, so still nothing.
    again = two_days(day)
    assert compare_snapshots(new, again, TODAY) == []


def test_new_unavailable_times_are_left_out(day):

    old = two_days(day)
    new = two_days(day)

    dune = new[D2]["dune-part-three"]["showtimes"]
    dune["new-open"] = {"format": "IMAX", "time": "1:00am", "url": "https://egy.voxcinemas.com/booking/n"}
    dune["new-closed"] = {"format": "IMAX", "time": "2:00am", "url": None}

    events = compare_snapshots(old, new, TODAY)

    assert [s["id"] for s in events[0]["dates"][0]["showtimes"]] == ["new-open"]
    assert "unavailable" not in render_telegram(events)[0][0]


def test_only_unavailable_new_times_send_nothing_until_booking_opens(day):

    old = two_days(day)
    new = two_days(day)
    new[D2]["dune-part-three"]["showtimes"]["later"] = {"format": "IMAX", "time": "2:00am", "url": None}

    assert compare_snapshots(old, new, TODAY) == []
    assert "announced" not in new[D2]["dune-part-three"]["showtimes"]["later"]

    # Booking opens: now it is reported as a new showtime.
    opened = copy.deepcopy(new)
    opened[D2]["dune-part-three"]["showtimes"]["later"]["url"] = "https://egy.voxcinemas.com/booking/l"

    events = compare_snapshots(new, opened, TODAY)

    assert [s["id"] for s in events[0]["dates"][0]["showtimes"]] == ["later"]


def test_started_show_coming_back_is_not_new(day):

    old = two_days(day)
    new = two_days(day)

    dune = old[TODAY]["dune-part-three"]["showtimes"]
    show = next(k for k, v in dune.items() if v["time"] == "7:30pm")
    del dune[show]          # VOX dropped it once it started

    # 8:00 PM: the 7:30 PM show reappears. Not news.
    assert compare_snapshots(old, new, TODAY, now_minutes=20 * 60) == []

    # 5:00 PM: a 7:30 PM time that is really new is still reported.
    assert compare_snapshots(old, new, TODAY, now_minutes=17 * 60)[0]["kind"] == "movie"


def test_yesterday_after_midnight_is_ignored(monkeypatch):

    page = DATE_BAR.replace(
        "<li><span>Today</span></li>",
        '<li><a href="/showtimes?c=city-centre-almaza&amp;d=20261223">Wed 23 Dec</a></li>'
        "<li><span>Today</span></li>",
    )

    monkeypatch.setattr(snapshot_module, "today_cairo", lambda: datetime(2026, 12, 24).date())
    monkeypatch.setattr(snapshot_module, "fetch_html", lambda url: page)

    _, dates = snapshot_module.bookable_dates()

    assert dates == ["2026-12-24", "2026-12-25", "2026-12-26"]


def test_brand_new_movie_with_no_bookable_times_waits(day):

    old = two_days(day)
    new = two_days(day)

    for date in (TODAY, D2):
        del old[date]["dune-part-three"]
    del new[TODAY]["dune-part-three"]
    for showtime in new[D2]["dune-part-three"]["showtimes"].values():
        showtime["url"] = None

    assert compare_snapshots(old, new, TODAY) == []


# ---------- I + /newmovies: per-subscriber filtering ----------


def movie(title, formats, brand_new=False):

    return {
        "kind": "movie", "slug": title.lower(), "title": title, "info": {},
        "brand_new": brand_new, "new_formats": [],
        "dates": [{"date": D2, "new_on_date": False,
                   "showtimes": [{"id": f, "format": f, "time": "9:00pm", "url": "u"} for f in formats]}],
    }


def test_format_filter():

    kept = filter_events([movie("Dune", ["IMAX", "Standard"]), movie("Hexed", ["Standard"])],
                         {"formats": ["imax"]})

    assert len(kept) == 1
    assert [s["format"] for s in kept[0]["dates"][0]["showtimes"]] == ["IMAX"]


def test_brand_new_movies_reach_watchlists_by_default():

    events = [movie("Sonic 4", ["Standard"], brand_new=True), movie("Hexed", ["Standard"])]

    assert [e["title"] for e in filter_events(events, {"watch": ["dune"]})] == ["Sonic 4"]
    assert filter_events(events, {"watch": ["dune"], "new_movies": False}) == []


def test_coming_soon_filtering():

    event = [{"kind": "coming_soon", "slug": "s", "title": "Sonic 4", "release": None, "poster": None}]

    assert filter_events(event, {}) == event
    assert filter_events(event, {"watch": ["dune"]}) == event
    assert filter_events(event, {"watch": ["dune"], "new_movies": False}) == []
    assert filter_events(event, {"watch": ["sonic"], "new_movies": False}) == event


# ---------- T: coming soon ----------


def test_coming_soon_baseline_then_new_titles(monkeypatch):

    page = (FIXTURES / "coming_soon.html").read_text(encoding="utf-8")

    monkeypatch.setattr(coming_soon, "fetch_html", lambda url: page)

    assert coming_soon.check_coming_soon() == []                 # first run: baseline

    saved = json.loads(Path("data/coming_soon.json").read_text(encoding="utf-8"))
    del saved["the-beekeeper-2"]
    del saved["river"]
    Path("data/coming_soon.json").write_text(json.dumps(saved), encoding="utf-8")

    events = coming_soon.check_coming_soon(known_slugs={"river"})   # river already showing

    assert [e["title"] for e in events] == ["The Beekeeper 2"]

    text, buttons, image = render_telegram(events)[0]

    assert text.startswith("<b>The Beekeeper 2</b>\nComing soon · Out 14 January 2027")
    assert buttons[0][0]["url"].endswith("/movies/the-beekeeper-2")
    assert image.startswith("https://assets.voxcinemas.com/")
    assert "Coming soon" in render_discord(events)[0]


def test_coming_soon_empty_page_is_an_error(monkeypatch):

    monkeypatch.setattr(coming_soon, "fetch_html", lambda url: "<html></html>")

    with pytest.raises(RuntimeError):
        coming_soon.check_coming_soon()


# ---------- F: date bar scan and quick check ----------


def test_full_scan_follows_the_date_bar(page_html, monkeypatch):

    fetched = []

    def fake_fetch(url):
        fetched.append(url[-8:])
        return page_html.replace("<body>", "<body>" + DATE_BAR)

    monkeypatch.setattr(snapshot_module, "fetch_html", fake_fetch)
    monkeypatch.setattr(snapshot_module, "today_cairo", lambda: datetime(2026, 12, 24).date())

    snap, failed = snapshot_module.build_snapshot()

    assert fetched == ["20261224", "20261225", "20261226"]       # 3 requests, not 14
    assert sorted(snap) == [TODAY, "2026-12-25", "2026-12-26"] and failed == []


@pytest.fixture
def at_minute(monkeypatch, telegram_outbox):

    monkeypatch.setattr(app, "check_updates", lambda: None)

    def set_minute(minute):
        monkeypatch.setattr(app, "trigger_time",
                            lambda: datetime(2026, 12, 24, 20, minute, tzinfo=CAIRO))

    return set_minute


def test_odd_minute_without_new_date_does_not_scan(day, at_minute, monkeypatch):

    every_cinema = {slug: {TODAY: day} for slug in CINEMA_SLUGS}
    Path("data/snapshot.json").write_text(json.dumps(every_cinema), encoding="utf-8")

    at_minute(3)

    monkeypatch.setattr(app, "bookable_dates", lambda cinema=None: (day, [TODAY]))
    monkeypatch.setattr(app, "build_snapshot", lambda cinema=None: pytest.fail("full scan on a quiet odd minute"))

    app.main()


def test_odd_minute_with_new_date_scans_now(day, at_minute, monkeypatch):

    Path("data/snapshot.json").write_text(json.dumps({TODAY: day}), encoding="utf-8")

    at_minute(3)

    scanned = []

    monkeypatch.setattr(app, "bookable_dates", lambda cinema=None: (day, [TODAY, D2]))
    monkeypatch.setattr(app, "build_snapshot",
                        lambda cinema=None: scanned.append(1) or ({TODAY: day, D2: day}, []))
    monkeypatch.setattr(app, "load_coming_soon", lambda: {})

    app.main()

    assert scanned
    assert D2 in json.loads(Path("data/snapshot.json").read_text(encoding="utf-8"))["city-centre-almaza"]


def test_odd_minute_scans_when_a_cinema_was_never_scanned(day, at_minute, monkeypatch):

    # Old single-cinema file: Mall of Egypt and Alexandria have no data yet.
    Path("data/snapshot.json").write_text(json.dumps({TODAY: day}), encoding="utf-8")

    at_minute(3)

    scanned = []

    monkeypatch.setattr(app, "bookable_dates", lambda cinema=None: (day, [TODAY]))
    monkeypatch.setattr(app, "build_snapshot",
                        lambda cinema=None: scanned.append(cinema) or ({TODAY: copy.deepcopy(day)}, []))
    monkeypatch.setattr(app, "load_coming_soon", lambda: {})

    app.main()

    assert scanned == CINEMA_SLUGS


def test_coming_soon_checked_every_ten_minutes(day, at_minute, monkeypatch):

    Path("data/snapshot.json").write_text(json.dumps({TODAY: day}), encoding="utf-8")

    monkeypatch.setattr(app, "build_snapshot", lambda cinema=None: ({TODAY: copy.deepcopy(day)}, []))
    monkeypatch.setattr(app, "load_coming_soon", lambda: {})

    checks = []

    monkeypatch.setattr(app, "check_coming_soon", lambda showing: checks.append(showing) or [])

    at_minute(2)
    app.main()
    assert checks == []

    at_minute(10)
    app.main()
    assert len(checks) == 1 and "dune-part-three" in checks[0]


# ---------- commands ----------


@pytest.fixture
def replies(monkeypatch, day):

    Path("data/snapshot.json").write_text(json.dumps({TODAY: day, D2: day}), encoding="utf-8")

    sent = []

    monkeypatch.setattr(updates, "reply", lambda chat_id, text, buttons=None: sent.append(text))

    users.add_user(1, "a", "A")

    return sent


def send(text):

    updates.handle_update({"message": {"text": text, "chat": {"id": 1}}})


def test_formats_command(replies):

    send("/formats")
    assert "Formats   All" in replies[-1] and "IMAX" in replies[-1]

    send("/formats imax 4DX")
    assert users.get_user(1)["formats"] == ["IMAX", "4DX"]

    send("/formats laser")
    assert "I don't know: laser" in replies[-1] and users.get_user(1)["formats"] == ["IMAX", "4DX"]

    send("/formats all")
    assert users.get_user(1)["formats"] == []


def test_newmovies_command(replies):

    send("/newmovies")
    assert "New movies   On" in replies[-1]

    send("/newmovies off")
    assert users.get_user(1)["new_movies"] is False

    send("/status")
    assert "New movies   Off" in replies[-1] and "Formats   All" in replies[-1]

    send("/newmovies on")
    assert users.get_user(1)["new_movies"] is True


def test_tomorrow_uses_formats(replies, monkeypatch):

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 24, 12, 0, tzinfo=CAIRO)

    # The saved snapshot has fixed dates, so pin "today" to match it.
    monkeypatch.setattr(updates, "datetime", FixedDatetime)

    send("/formats imax")
    send("/tomorrow")

    assert "IMAX   " in replies[-1] and "Standard   " not in replies[-1]
    assert "Your formats only" in replies[-1]

    send("/tomorrow all")
    assert "Standard   " in replies[-1]


# ---------- trigger time (which minute a run belongs to) ----------


def test_trigger_time_comes_from_github(monkeypatch):

    from conftest import FakeResponse

    monkeypatch.setenv("GITHUB_RUN_ID", "42")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_TOKEN", "t")

    asked = []

    def fake_get(url, headers=None, timeout=None):
        asked.append(url)
        return FakeResponse(200, payload={"created_at": "2026-12-23T21:34:01Z"})

    monkeypatch.setattr(app.requests, "get", fake_get)

    started = app.trigger_time()

    assert asked == ["https://api.github.com/repos/owner/repo/actions/runs/42"]
    assert (started.hour, started.minute, started.second) == (23, 34, 1)   # Cairo


def test_trigger_time_unknown_means_full_scan(day, telegram_outbox, monkeypatch):

    # Not on GitHub: conftest removed the GITHUB_* variables.
    assert app.trigger_time() is None

    monkeypatch.setenv("GITHUB_RUN_ID", "42")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_TOKEN", "t")

    def broken(*a, **k):
        raise ConnectionError("api down")

    monkeypatch.setattr(app.requests, "get", broken)

    assert app.trigger_time() is None

    Path("data/snapshot.json").write_text(json.dumps({TODAY: day}), encoding="utf-8")

    monkeypatch.setattr(app, "check_updates", lambda: None)
    monkeypatch.setattr(app, "load_coming_soon", lambda: {})
    monkeypatch.setattr(app, "bookable_dates", lambda cinema=None: pytest.fail("quick check without a trigger time"))

    scanned = []

    monkeypatch.setattr(app, "build_snapshot", lambda cinema=None: scanned.append(1) or ({TODAY: copy.deepcopy(day)}, []))

    app.main()

    assert scanned == [1, 1, 1]          # one full scan per cinema


def test_even_trigger_minute_is_a_full_scan_even_if_script_starts_late(day, at_minute, monkeypatch):
    """The bug this guards against: triggered at :34:01, script starts at :35:xx."""

    Path("data/snapshot.json").write_text(json.dumps({TODAY: day}), encoding="utf-8")

    at_minute(34)

    monkeypatch.setattr(app, "load_coming_soon", lambda: {})
    monkeypatch.setattr(app, "bookable_dates", lambda cinema=None: pytest.fail("quick check on an even trigger minute"))

    scanned = []

    monkeypatch.setattr(app, "build_snapshot", lambda cinema=None: scanned.append(1) or ({TODAY: copy.deepcopy(day)}, []))

    app.main()

    assert scanned == [1, 1, 1]          # one full scan per cinema
