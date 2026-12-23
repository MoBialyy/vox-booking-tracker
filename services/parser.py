import re

from bs4 import BeautifulSoup


def _info(article):
    """Age rating, language, running time and poster from the movie banner."""

    hero = article.select_one("aside.movie-hero")

    if not hero:
        return {}

    image = hero.select_one("img")
    rating = hero.select_one(".classification")

    language = duration = None

    for tag in hero.select(".tag"):

        text = tag.get_text(strip=True)

        if text.endswith("min"):
            duration = text
        elif not language:
            language = text

    return {
        "rating": rating.get_text(strip=True) if rating else None,
        "language": language,
        "duration": duration,
        "poster": image.get("src") if image else None,
    }


def parse_movies(html: str):
    """
    Returns {slug: {"title", "info", "showtimes": {id: {"format", "time", "url"}}}}

    info is {"rating", "language", "duration", "poster"}; any may be None.

    Each movie on the page is an <article class="movie-compare">. The slug
    is VOX's own id for the movie, so an English and an Arabic-dubbed
    version with the same title stay separate. url is None when VOX shows
    the time without a booking link (sold out or not bookable).
    """

    soup = BeautifulSoup(html, "html.parser")

    movies = {}

    for article in soup.select("article.movie-compare"):

        heading = article.select_one("h2")

        slug = article.get("data-slug")

        if not heading or not slug:
            continue

        title = heading.get_text(strip=True)

        showtimes = {}

        for group in article.select("ol.showtimes > li"):

            label = group.select_one("strong")

            screen_format = label.get_text(strip=True) if label else ""

            for item in group.select("li[data-id]"):

                element = item.select_one(".showtime")

                if not element:
                    continue

                showtimes[item["data-id"]] = {
                    "format": screen_format,
                    "time": element.get_text(strip=True),
                    "url": element.get("href"),
                }

        movies[slug] = {
            "title": title,
            "info": _info(article),
            "showtimes": showtimes,
        }

    # Same title twice (English + Arabic dub): label the dubbed one.
    titles = [movie["title"] for movie in movies.values()]

    for slug, movie in movies.items():

        if titles.count(movie["title"]) > 1 and slug.endswith("-arabic"):
            movie["title"] += " (Arabic)"

    return movies


def parse_date_bar(html: str, page_date: str):
    """
    Bookable dates from the date bar at the top of a showtimes page, as
    "YYYY-MM-DD", in order. The page's own date has no link, so it is
    filled in from page_date. Returns [] if the bar is missing.
    """

    soup = BeautifulSoup(html, "html.parser")

    dates = []

    for item in soup.select("nav.date-filter li"):

        link = item.select_one("a[href]")

        if not link:
            dates.append(page_date)
            continue

        match = re.search(r"[?&]d=(\d{8})", link["href"])

        if match:
            raw = match.group(1)
            dates.append(f"{raw[:4]}-{raw[4:6]}-{raw[6:]}")

    return dates


PLACEHOLDER = "placeholder"


def parse_coming_soon(html: str):
    """
    Returns {slug: {"title", "release", "poster"}} from the coming-soon
    page. release is text like "07 January 2027" or None.
    """

    soup = BeautifulSoup(html, "html.parser")

    movies = {}

    for article in soup.select("article.movie-summary[data-slug]"):

        title = article.get("data-title")

        if not title:
            heading = article.select_one("h3")
            title = heading.get_text(" ", strip=True) if heading else None

        if not title:
            continue

        image = article.select_one("img")
        poster = (image.get("src") or image.get("data-src")) if image else None

        if poster and PLACEHOLDER in poster:
            poster = None

        if poster and poster.startswith("/"):
            poster = "https://egy.voxcinemas.com" + poster

        release = re.search(
            r"Release Date:\s*(\d{1,2} [A-Za-z]+ \d{4})",
            article.get_text(" ", strip=True),
        )

        movies[article["data-slug"]] = {
            "title": title.strip(),
            "release": release.group(1) if release else None,
            "poster": poster,
        }

    return movies
