"""
If these fail after VOX changes its website, the parser needs updating:
save a fresh showtimes page into tests/fixtures/ and adjust parser.py.
"""

from services.parser import parse_movies


def test_finds_every_movie_and_showtime(day):

    assert len(day) == 11
    assert sum(len(movie["showtimes"]) for movie in day.values()) == 64


def test_ignores_page_headings_that_are_not_movies(page_html):

    html = page_html.replace("</section>", "<h2>Help &amp; Support</h2></section>")

    assert "Help & Support" not in [m["title"] for m in parse_movies(html).values()]


def test_showtime_fields(day):

    showtime = next(iter(day["dune-part-three"]["showtimes"].values()))

    assert set(showtime) == {"format", "time", "url"}
    assert showtime["format"] == "IMAX"
    assert showtime["time"].endswith(("am", "pm"))
    assert showtime["url"].startswith("https://egy.voxcinemas.com/booking/")


def test_unbookable_times_have_no_link(day):

    showtimes = day["avengers-doomsday-infinity-vision"]["showtimes"].values()

    unavailable = [s["time"] for s in showtimes if s["url"] is None]

    assert "6:45pm" in unavailable


def test_arabic_dub_is_labelled_only_when_title_is_shared(day):

    assert day["the-angry-birds-movie-3"]["title"] == "The Angry Birds Movie 3"
    assert day["the-angry-birds-movie-3-arabic"]["title"] == "The Angry Birds Movie 3 (Arabic)"
    assert day["hadoota-arabic"]["title"] == "Hadoota"


def test_movie_details(day):

    info = day["hexed"]["info"]

    assert info["rating"] == "PG"
    assert info["language"] == "English"
    assert info["duration"] == "110 min"
    assert info["poster"].startswith("https://assets.voxcinemas.com/")


def test_empty_page():

    assert parse_movies("<html><body><h2>About</h2></body></html>") == {}
