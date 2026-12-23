from bs4 import BeautifulSoup


def parse_movies(html: str):
    """
    Returns {slug: {"title", "showtimes": {id: {"format", "time", "url"}}}}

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
            "showtimes": showtimes,
        }

    # Same title twice (English + Arabic dub): label the dubbed one.
    titles = [movie["title"] for movie in movies.values()]

    for slug, movie in movies.items():

        if titles.count(movie["title"]) > 1 and slug.endswith("-arabic"):
            movie["title"] += " (Arabic)"

    return movies
