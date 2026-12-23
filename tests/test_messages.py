from services.messages import (
    details,
    minutes_after_midnight,
    pretty_date,
    render_day,
    render_discord,
    render_telegram,
)


def movie_event(day, slug="dune-part-three", dates=("2026-12-25",), new_on_date=False):

    movie = day[slug]

    showtimes = [{"id": k, **v} for k, v in movie["showtimes"].items()]

    return {
        "kind": "movie",
        "slug": slug,
        "title": movie["title"],
        "info": movie["info"],
        "dates": [{"date": d, "new_on_date": new_on_date, "showtimes": showtimes} for d in dates],
    }


def test_pretty_date():

    assert pretty_date("2026-12-26") == "Sat 26 Dec"


def test_details_line():

    assert details({"rating": "12+", "language": "English", "duration": "150 min"}) == "12+ · English · 150 min"
    assert details({"rating": None, "language": "Arabic"}) == "Arabic"
    assert details(None) == ""


def test_telegram_movie_alert(day):

    text, buttons, image = render_telegram([movie_event(day)])[0]

    assert "<b>Dune: Part Three</b>" in text
    assert "<i>12+ · English · 150 min</i>" in text
    assert "<b>Fri 25 Dec</b>" in text
    assert "IMAX: " in text
    assert buttons == [[{"text": "Open in VOX app",
                         "url": "https://egy.voxcinemas.com/movies/dune-part-three"}]]
    assert image.startswith("https://assets.voxcinemas.com/")


def test_unavailable_times_are_marked(day):

    text, _, _ = render_telegram([movie_event(day, "avengers-doomsday-infinity-vision")])[0]

    assert "6:45pm (unavailable)" in text


def test_titles_are_escaped():

    event = {"kind": "movie", "slug": "x", "title": "Fast & <Furious>", "info": {},
             "dates": [{"date": "2026-12-25", "new_on_date": True,
                        "showtimes": [{"id": "1", "format": "4DX", "time": "1:00pm", "url": "u"}]}]}

    text, _, image = render_telegram([event])[0]

    assert "Fast &amp; &lt;Furious&gt;" in text and "(newly added)" in text
    assert image is None


def test_long_alerts_stay_under_telegram_limit(day):

    event = movie_event(day, "avengers-doomsday", dates=[f"2027-01-{i:02d}" for i in range(1, 29)])

    text, _, _ = render_telegram([event])[0]

    assert len(text) <= 4096


def test_new_date_alert():

    text, buttons, image = render_telegram(
        [{"kind": "new_date", "date": "2026-12-31", "titles": ["Dune: Part Three", "Hexed"]}]
    )[0]

    assert "Booking opened: Thu 31 Dec" in text and "2 movies" in text
    assert buttons[0][0]["url"].endswith("d=20261231")
    assert image is None


def test_discord_links_each_time(day):

    message = render_discord([movie_event(day)])[0]

    assert "**Dune: Part Three**" in message
    assert "(<https://egy.voxcinemas.com/booking/" in message
    assert "*12+ · English · 150 min*" in message


def test_minutes_after_midnight():

    assert minutes_after_midnight("11:15am") == 675
    assert minutes_after_midnight("12:30pm") == 750
    assert minutes_after_midnight("9:45pm") == 1305
    assert minutes_after_midnight("12:00am") == 1440   # after midnight, sorts last
    assert minutes_after_midnight("1:30am") == 1530


def test_day_listing(day):

    text, buttons = render_day(day, "2026-12-24", "Tomorrow")

    assert text.startswith("🎬 <b>Tomorrow, Thu 24 Dec</b>")
    assert text.count("\n<b>") == 11
    assert buttons[0][0]["url"].endswith("d=20261224")


def test_day_listing_hides_past_times_and_applies_watchlist(day):

    text, _ = render_day(day, "2026-12-24", "Today",
                         matches_watch=lambda title: "Dune" in title,
                         after_minutes=minutes_after_midnight("7:00pm"))

    assert "Dune: Part Three" in text and "Hexed" not in text
    assert "12:30pm" not in text and "7:30pm" in text


def test_day_listing_with_nothing_left(day):

    text, _ = render_day(day, "2026-12-24", "Today", after_minutes=minutes_after_midnight("11:59pm"))

    assert text is None
