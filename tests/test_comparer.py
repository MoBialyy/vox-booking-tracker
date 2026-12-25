import copy

from services.comparer import MISSING_SCANS, compare_snapshots, is_legacy

TODAY = "2026-12-24"
D1, D2, D3 = "2026-12-24", "2026-12-25", "2026-12-26"


def snapshot(day, *dates):

    return {date: copy.deepcopy(day) for date in dates}


def test_no_changes(day):

    assert compare_snapshots(snapshot(day, D1, D2), snapshot(day, D1, D2), TODAY) == []


def test_new_showtime(day):

    old = snapshot(day, D1, D2)
    new = snapshot(day, D1, D2)

    new[D2]["dune-part-three"]["showtimes"]["NEW-1"] = {
        "format": "IMAX", "time": "11:59pm", "url": "https://egy.voxcinemas.com/booking/NEW-1"
    }

    events = compare_snapshots(old, new, TODAY)

    assert len(events) == 1

    event = events[0]

    assert event["kind"] == "movie"
    assert event["title"] == "Dune: Part Three"
    assert event["info"]["rating"] == "12+"
    assert event["dates"] == [
        {
            "date": D2,
            "new_on_date": False,
            "showtimes": [{"id": "NEW-1", "format": "IMAX", "time": "11:59pm",
                           "url": "https://egy.voxcinemas.com/booking/NEW-1"}],
        }
    ]


def test_movie_added_to_a_date(day):

    old = snapshot(day, D1, D2)
    del old[D2]["hexed"]

    events = compare_snapshots(old, snapshot(day, D1, D2), TODAY)

    assert [e["title"] for e in events] == ["Hexed"]
    assert events[0]["dates"][0]["new_on_date"] is True
    assert len(events[0]["dates"][0]["showtimes"]) == 3


def test_new_booking_date(day):

    events = compare_snapshots(snapshot(day, D1), snapshot(day, D1, D2), TODAY)

    assert [e["kind"] for e in events] == ["new_date"]
    assert events[0]["date"] == D2
    assert len(events[0]["titles"]) == 11


def scans_without(day, remove, count):
    """Runs count scans in a row where remove(new) deletes something."""

    saved = snapshot(day, D1, D2, D3)
    results = []

    for _ in range(count):
        new = snapshot(day, D1, D2, D3)
        remove(new)
        results.append(compare_snapshots(saved, new, TODAY))
        saved = new

    return results, saved


def test_removed_from_future_date_is_reported_after_5_scans(day):

    def remove(new):
        del new[D2]["hadoota-arabic"]

    results, saved = scans_without(day, remove, MISSING_SCANS)

    assert results[:-1] == [[]] * (MISSING_SCANS - 1)
    assert results[-1] == [{"kind": "removed", "items": [("Hadoota", D2)], "dates": []}]
    assert "hadoota-arabic" not in saved[D2]


def test_removed_date_is_reported_after_5_scans(day):

    results, saved = scans_without(day, lambda new: new.pop(D3), MISSING_SCANS)

    assert results[-1] == [{"kind": "removed", "items": [], "dates": [D3]}]
    assert D3 not in saved


def test_movie_or_date_flapping_back_is_not_news(day):

    # VOX served an old page: a movie and a whole date vanish for 2 scans.
    def remove(new):
        del new[D2]["hadoota-arabic"]
        new.pop(D3)

    results, saved = scans_without(day, remove, 2)

    assert results == [[], []]
    assert compare_snapshots(saved, snapshot(day, D1, D2, D3), TODAY) == []


def test_nothing_reported_for_today_or_the_past(day):

    old = snapshot(day, "2026-12-23", D1)
    new = snapshot(day, D1)
    del new[D1]["dune-part-three"]                       # removed from today
    for showtime_id in list(new[D1]["hexed"]["showtimes"])[:2]:
        del new[D1]["hexed"]["showtimes"][showtime_id]   # times that passed

    assert compare_snapshots(old, new, TODAY) == []


def test_legacy_snapshot_detection(day):

    assert is_legacy({D1: {"Dune": 1}})
    assert not is_legacy(snapshot(day, D1))
    assert not is_legacy({})
