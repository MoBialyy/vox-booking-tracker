# VOX Booking Tracker

A Python bot that watches the VOX Cinemas Egypt website for new showtimes at
all three VOX cinemas in Egypt (City Centre Almaza, Mall of Egypt and City
Centre Alexandria) and alerts subscribers on Telegram and Discord, usually
within two minutes of VOX posting them.

It runs on GitHub Actions, so no server or computer needs to stay on.

---

## Features

- Tracks every individual showtime at all three VOX Egypt cinemas for the
  next 14 days: movie, screen format (Standard, IMAX, MAX, 4DX, GOLD, Kids)
  and time
- Each subscriber picks their cinemas with `/cinemas`; alerts name the cinema
- English and Arabic: `/lang ar` switches every reply and alert to Arabic
  (people whose Telegram app is in Arabic get Arabic from the start)
- Alerts when a booking date opens, a movie is added to a date, or new
  showtimes appear; reports movies removed from future dates
- Highlights brand-new movies and new screen formats ("Now in IMAX")
- Announces new titles on VOX's coming-soon page, before they have showtimes
- Alerts show the movie's banner image and its age rating, language and
  running time
- Telegram alerts include an **Open in VOX** button (opens the VOX app on
  phones that have it, otherwise the website)
- Discord alerts link each time straight to its booking page
- Personal cinema choice, watchlists and screen-format filters per subscriber
- `/today` and `/tomorrow` list the day's showtimes on demand
- Health alert to the owner if scans keep failing, and a message when they
  recover
- Subscriber list is stored encrypted, so the public repo shows no names or
  chat IDs
- `/stats` for the owner: subscribers, watchlists, what is being tracked,
  last change and health
- Automated tests run on GitHub on every code change

---

## How it works

An external scheduler ([cron-job.org](https://cron-job.org)) starts the
GitHub Actions workflow every 1 or 2 minutes through GitHub's API. An hourly
GitHub schedule runs as a backup. GitHub's own scheduler alone is not
reliable at short intervals and can run hours apart.

Each run reads new Telegram commands and replies, then:

- **Even minutes: full scan.** For each cinema, downloads today's showtimes
  page, reads its date bar (which lists every bookable date) and downloads
  those dates only (about 20 pages in all, roughly 15 seconds). A cinema
  scanned for the first time is saved silently as a starting point. Compares every showtime with the previous snapshot, sends alerts
  filtered for each subscriber, and saves the snapshot. Every 10 minutes it
  also checks the coming-soon page.
- **Odd minutes: quick check.** Downloads only today's page and checks its
  date bar for a date the snapshot doesn't have. If a new booking date has
  opened, it runs a full scan straight away; otherwise it stops.

With the scheduler at every 2 minutes, every run is a full scan. At every
minute, new booking dates are caught within about a minute while VOX gets
about the same number of requests.

The `data/` folder is committed only when something changed.

Safeguards:

- A page that fails to download keeps its previous data, so a network blip
  is not reported as every movie being removed
- If VOX cannot be reached at all, the run changes nothing
- Past dates and today's removals are ignored, so showtimes passing during
  the day don't trigger alerts
- Only times you can book are announced. A new time listed without a
  booking link is reported once booking opens, and times selling out or
  coming back on sale send nothing
- Runs never overlap; a run waits until the previous one has finished

---

## Telegram commands

These also appear in Telegram's command menu when you type `/`.

| Command | Description |
|---------|-------------|
| `/start` | Subscribe to alerts (all three cinemas until you choose) |
| `/cinemas` | Show the cinemas and which ones you follow |
| `/cinemas almaza mall` | Only these cinemas (also `alex`, numbers `1 2 3`, or `all`) |
| `/lang ar`, `/lang en` | Replies and alerts in Arabic or English |
| `/watch <movie>` | Only alert me about this movie, e.g. `/watch dune` |
| `/unwatch <movie>` | Remove a movie from the watchlist |
| `/unwatch all` | Clear the watchlist and get every alert again |
| `/list` | Show my watchlist |
| `/today` | Today's remaining showtimes, one message per cinema you follow |
| `/tomorrow` | Tomorrow's showtimes, one message per cinema you follow |
| `/today all`, `/tomorrow all` | Every cinema, movie and format, ignoring your filters |
| `/formats imax 4dx` | Only these screen formats in alerts and listings |
| `/formats all` | Every format again (`/formats` alone shows your setting) |
| `/newmovies on` / `off` | With a watchlist, still hear about brand-new movies and coming-soon titles (on by default) |
| `/status` | Your settings: cinemas, watchlist, formats, language |
| `/stop` | Unsubscribe |
| `/help` | Show all commands |

The owner (the chat in `TELEGRAM_ADMIN_CHAT_ID`) can also send `/stats`:
subscriber and watchlist counts, dates and showtimes being tracked, when the
showtimes last changed, and health. Anyone else gets no reply to it.

Watchlist matching ignores case and punctuation, and every word must appear
in the title: `dune` matches "Dune: Part Three", and `avengers` matches every
Avengers version.

What each subscriber receives:

| Alert | No watchlist | With a watchlist |
|-------|--------------|------------------|
| New showtimes, new formats | Every movie | Watched movies |
| Brand-new movie | Yes | Yes, unless `/newmovies off` |
| Coming-soon title | Yes | Yes, unless `/newmovies off` (always for watched titles) |
| Booking date opened | Yes | Only if a watched movie is on it |

Your cinema choice (`/cinemas`) and format filter (`/formats`) apply on top
of all of these. Coming-soon titles are for the whole country, so they reach
everyone regardless of cinema. Subscribers from before multi-cinema support
stay on City Centre Almaza until they choose.

When a watched movie finishes its run (it was showing, and has been gone
from every bookable date and the coming-soon page for 24 hours), it is
removed from the watchlist and the subscriber is told. An empty watchlist
means every alert again. Movies that haven't come out yet are never removed.

Replies arrive on the next run, within about 2 minutes.

---

## Example alert

```
[banner image]
Dune: Part Three
New showtimes · Mall of Egypt · 12+ · English · 2 hr 30 min

| Tomorrow · Fri 25 Dec
| IMAX   9:30 PM  ·  11:59 PM
| Standard   4:00 PM

[ Open in VOX ]
```

Each day is a quote block, times use the 12-hour clock, and the title is
the first line so phone notifications read well.

In `/today` and `/tomorrow`, "(unavailable)" means VOX lists the time
without a booking link: usually sold out, or booking closed because the
show is about to start.

---

## Health alerts

If 5 runs in a row fail (about 10 minutes), the bot sends one alert to the
owner's Telegram chat and to Discord with the latest problem, then one more
message when scans work again. A run counts as failed when VOX cannot be
reached, no movies are found on any page (which usually means VOX changed its
site), Telegram commands cannot be read, sending alerts raises an error, or
the code crashes. A single subscriber who can't be reached (for example, one
who blocked the bot) does not count; blocked subscribers are removed.

Failure state is kept in `data/health.json`. Error text is scrubbed of the bot
token and webhook before it is printed or saved.

If the external scheduler stops, no runs happen and the bot cannot alert
about it; cron-job.org's own failure emails cover that case.

---

## Configuration

GitHub Actions secrets (Settings, Secrets and variables, Actions):

| Secret | Purpose |
|--------|---------|
| `TELEGRAM_BOT_TOKEN` | Telegram bot token from @BotFather |
| `DISCORD_WEBHOOK` | Discord channel webhook URL |
| `TELEGRAM_ADMIN_CHAT_ID` | Owner's Telegram chat ID, for health alerts (optional) |
| `SUBSCRIBERS_KEY` | Key that encrypts `data/telegram_users.enc` (required) |

Generate a `SUBSCRIBERS_KEY` with:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep a copy: without it the subscriber list cannot be read.

For local runs, put the same values in a `.env` file (it is git-ignored):

```env
TELEGRAM_BOT_TOKEN=...
DISCORD_WEBHOOK=...
TELEGRAM_ADMIN_CHAT_ID=...
SUBSCRIBERS_KEY=...
```

### External trigger (cron-job.org)

- URL: `https://api.github.com/repos/<owner>/vox-booking-tracker/actions/workflows/vox.yml/dispatches`
- Method: POST, every 2 minutes
- Headers: `Authorization: Bearer <fine-grained token>`,
  `Accept: application/vnd.github+json`,
  `X-GitHub-Api-Version: 2022-11-28`, `Content-Type: application/json`
- Body: `{"ref":"main"}`
- The token only needs **Actions: Read and write** on this repository.
- A working call returns `204 No Content`.

GitHub has marked API version `2022-11-28` as deprecated, with a sunset date
of 10 March 2028; update the header before then.

The repository must stay public: private repositories get a limited number of
free Actions minutes, which runs every 2 minutes would use up in days.

---

## Running locally

```bash
pip install -r requirements.txt
python app.py
```

A local run sends real alerts to subscribers and consumes pending Telegram
commands, just like a scheduled run.

---

## Tests

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q tests
```

The tests use a saved copy of a VOX showtimes page
(`tests/fixtures/showtimes.html`), fake secrets and a temporary folder, and
block all network access, so they never send anything or touch `data/`.
GitHub runs them on every push that changes code (`.github/workflows/tests.yml`).

If VOX redesigns its website, the parser tests are the first to fail: save a
fresh showtimes page over the fixture and update `services/parser.py`.

---

## Project structure

```
.
├── app.py                      Entry point: one full run
├── config.py                   Cinemas, URLs, secrets, error scrubbing
├── data/
│   ├── snapshot.json           Last seen showtimes, per cinema
│   ├── telegram_offset.json    Last Telegram update handled
│   ├── telegram_users.enc      Subscribers and watchlists (encrypted)
│   ├── health.json             Failure count (created when needed)
│   ├── stats.json              Last change, for /stats (created when needed)
│   └── coming_soon.json        Last seen coming-soon titles
├── services/
│   ├── fetcher.py              Downloads pages
│   ├── parser.py               Reads movies and showtimes from a page
│   ├── snapshot.py             Full scan and quick date check
│   ├── coming_soon.py          Coming-soon announcements
│   ├── comparer.py             Finds what changed
│   ├── messages.py             Formats alerts for Telegram and Discord
│   ├── i18n.py                 English and Arabic text, dates and times
│   ├── telegram.py             Sends Telegram alerts
│   ├── discord.py              Sends Discord alerts
│   ├── telegram_updates.py     Handles Telegram commands
│   ├── telegram_users.py       Encrypted subscriber storage
│   ├── watchlist.py            Per-subscriber filtering
│   ├── watch_cleanup.py        Removes finished movies from watchlists
│   ├── health.py               Health alerts
│   ├── stats.py                Last-change record for /stats
│   └── storage.py              Snapshot file
├── tests/                      Automated tests and the saved VOX page
└── .github/workflows/
    ├── vox.yml                 The bot itself
    └── tests.yml               Runs the tests
```

---

## Tech stack

Python 3.11, curl_cffi, BeautifulSoup, Requests, cryptography (Fernet),
GitHub Actions, cron-job.org, Telegram Bot API, Discord webhooks.

---

## Ideas for later

- Daily digest mode
- `/date 31` for any bookable day
- `/remind` before a chosen showtime

---

## License

MIT License. See [LICENSE](LICENSE).
