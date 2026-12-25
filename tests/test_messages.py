from datetime import date

from services.i18n import movies_count
from services.messages import (
    clock_time,
    day_label,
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

    assert details({"rating": "12+", "language": "English", "duration": "150 min"}) == "12+ · English · 2 hr 30 min"
    assert details({"duration": "120 min"}) == "2 hr"
    assert details({"duration": "45 min"}) == "45 min"
    assert details({"rating": None, "language": "Arabic"}) == "Arabic"
    assert details(None) == ""


def test_telegram_movie_alert(day):

    text, buttons, image = render_telegram([movie_event(day)], today=date(2026, 12, 24))[0]

    assert text.startswith("<b>Dune: Part Three</b>\nNew showtimes · 12+ · English · 2 hr 30 min\n")
    assert "<blockquote><b>Tomorrow · Fri 25 Dec</b>\nIMAX   12:30 PM  ·  4:00 PM" in text
    assert buttons == [[{"text": "Open in VOX",
                         "url": "https://egy.voxcinemas.com/movies/dune-part-three"}]]
    assert image.startswith("https://assets.voxcinemas.com/")


def test_unavailable_times_are_marked(day):

    text, _, _ = render_telegram([movie_event(day, "avengers-doomsday-infinity-vision")])[0]

    assert "6:45 PM (unavailable)" in text


def test_titles_are_escaped():

    event = {"kind": "movie", "slug": "x", "title": "Fast & <Furious>", "info": {},
             "dates": [{"date": "2026-12-25", "new_on_date": True,
                        "showtimes": [{"id": "1", "format": "4DX", "time": "1:00pm", "url": "u"}]}]}

    text, _, image = render_telegram([event], today=date(2026, 12, 20))[0]

    assert "<b>Fast &amp; &lt;Furious&gt;</b>" in text
    assert "<b>Fri 25 Dec</b>  ·  just added" in text
    assert image is None


def test_long_alerts_stay_under_telegram_limit(day):

    event = movie_event(day, "avengers-doomsday", dates=[f"2027-01-{i:02d}" for i in range(1, 29)])

    text, _, _ = render_telegram([event])[0]

    assert len(text) <= 4096


def test_new_date_alert():

    text, buttons, image = render_telegram(
        [{"kind": "new_date", "date": "2026-12-31", "titles": ["Dune: Part Three", "Hexed"]}],
        today=date(2026, 12, 24),
    )[0]

    assert text == "<b>Booking opened</b>\nThu 31 Dec · 2 movies\n<blockquote>Dune: Part Three\nHexed</blockquote>"
    assert buttons[0][0]["text"] == "View showtimes"
    assert buttons[0][0]["url"].endswith("d=20261231")
    assert image is None


def test_discord_links_each_time(day):

    message = render_discord([movie_event(day)])[0]

    assert "**Dune: Part Three**" in message
    assert "(<https://egy.voxcinemas.com/booking/" in message
    assert "New showtimes · 12+ · English · 2 hr 30 min" in message
    assert "[12:30 PM](<https://egy.voxcinemas.com/booking/" in message


def test_clock_time_and_day_label():

    assert clock_time("9:30pm") == "9:30 PM"
    assert clock_time("12:00am") == "12:00 AM"
    assert clock_time("odd") == "odd"
    assert day_label("2026-12-24", "en", date(2026, 12, 24)) == "Today · Thu 24 Dec"
    assert day_label("2026-12-25", "en", date(2026, 12, 24)) == "Tomorrow · Fri 25 Dec"
    assert day_label("2026-12-26", "en", date(2026, 12, 24)) == "Sat 26 Dec"


def test_arabic_formatting():

    assert pretty_date("2026-12-26", "ar") == "السبت 26 ديسمبر"
    assert day_label("2026-12-25", "ar", date(2026, 12, 24)) == "غدًا · الجمعة 25 ديسمبر"
    assert clock_time("9:30pm", "ar") == "9:30 م" and clock_time("11:15am", "ar") == "11:15 ص"
    assert details({"rating": "12+", "duration": "150 min"}, "ar") == "12+ · 2 س 30 د"
    assert [movies_count(n, "ar") for n in (1, 2, 5, 13)] == ["فيلم واحد", "فيلمان", "5 أفلام", "13 فيلمًا"]


def test_arabic_movie_alert(day):

    event = {**movie_event(day), "cinema": "mall-of-egypt"}

    text, buttons, _ = render_telegram([event], lang="ar", today=date(2026, 12, 24))[0]

    assert text.startswith("<b>Dune: Part Three</b>\nمواعيد جديدة · مول مصر · 12+ · English · 2 س 30 د\n")
    assert "<b>غدًا · الجمعة 25 ديسمبر</b>" in text and "12:30 م" in text
    assert buttons[0][0]["text"] == "افتح في VOX"


def test_long_alert_keeps_quote_blocks_closed(day):

    event = movie_event(day, "avengers-doomsday", dates=[f"2027-01-{i:02d}" for i in range(1, 29)])

    text, _, _ = render_telegram([event])[0]

    assert text.count("<blockquote>") == text.count("</blockquote>")


def test_minutes_after_midnight():

    assert minutes_after_midnight("11:15am") == 675
    assert minutes_after_midnight("12:30pm") == 750
    assert minutes_after_midnight("9:45pm") == 1305
    assert minutes_after_midnight("12:00am") == 1440   # after midnight, sorts last
    assert minutes_after_midnight("1:30am") == 1530


def test_day_listing(day):

    text, buttons = render_day(day, "2026-12-24", "Tomorrow")

    assert text.startswith("<b>Tomorrow</b>\nThu 24 Dec\n<blockquote>")
    assert text.count("<blockquote><b>") == 11
    assert buttons[0][0]["url"].endswith("d=20261224")


def test_day_listing_hides_past_times_and_applies_watchlist(day):

    text, _ = render_day(day, "2026-12-24", "Today",
                         matches_watch=lambda title: "Dune" in title,
                         after_minutes=minutes_after_midnight("7:00pm"))

    assert "Dune: Part Three" in text and "Hexed" not in text
    assert "12:30 PM" not in text and "7:30 PM" in text


def test_day_listing_with_nothing_left(day):

    text, _ = render_day(day, "2026-12-24", "Today", after_minutes=minutes_after_midnight("11:59pm"))

    assert text is None
