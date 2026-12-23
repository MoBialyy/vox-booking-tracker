"""
Shared test setup.

- Fake secrets are set before any project module is imported, so the real
  values in .env are never used (python-dotenv does not override them).
- Every test runs inside its own temporary folder, so the real data/
  files are never read or changed.
- Real network calls are blocked: a test that forgets to mock one fails.
"""

import os
import sys
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parent.parent

FIXTURES = Path(__file__).resolve().parent / "fixtures"

ADMIN_CHAT_ID = 999

os.environ["TELEGRAM_BOT_TOKEN"] = "123456:TEST-TOKEN"
os.environ["DISCORD_WEBHOOK"] = "https://discord.test/webhook/SECRET"
os.environ["TELEGRAM_ADMIN_CHAT_ID"] = str(ADMIN_CHAT_ID)
os.environ["SUBSCRIBERS_KEY"] = Fernet.generate_key().decode()

sys.path.insert(0, str(ROOT))


class NetworkBlocked(Exception):
    pass


def _blocked(*args, **kwargs):
    raise NetworkBlocked("A test tried to use the real network")


def _real_data_state():

    folder = ROOT / "data"

    return {p.name: p.read_bytes() for p in sorted(folder.glob("*"))} if folder.exists() else {}


@pytest.fixture(autouse=True)
def real_data_untouched():
    """Fails any test that changes the real data/ folder."""

    before = _real_data_state()

    yield

    assert _real_data_state() == before, "A test changed the real data/ folder"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):

    monkeypatch.chdir(tmp_path)

    # On GitHub these are set for the test job too; tests must not see them.
    for name in ("GITHUB_RUN_ID", "GITHUB_REPOSITORY", "GITHUB_TOKEN"):
        monkeypatch.delenv(name, raising=False)

    (tmp_path / "data").mkdir()

    import requests
    from curl_cffi import requests as curl_requests

    monkeypatch.setattr(requests, "get", _blocked)
    monkeypatch.setattr(requests, "post", _blocked)
    monkeypatch.setattr(curl_requests, "get", _blocked)

    yield tmp_path


@pytest.fixture
def page_html():

    return (FIXTURES / "showtimes.html").read_text(encoding="utf-8")


@pytest.fixture
def day(page_html):
    """One day of parsed movies from the saved VOX page."""

    from services.parser import parse_movies

    return parse_movies(page_html)


class FakeResponse:

    def __init__(self, status_code=200, text="", payload=None):
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self.text = text
        self._payload = payload or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if not self.ok:
            raise RuntimeError(f"HTTP {self.status_code}")


@pytest.fixture
def telegram_outbox(monkeypatch):
    """Captures every Telegram/Discord POST instead of sending it."""

    import requests

    sent = []

    def fake_post(url, json=None, timeout=None, **kwargs):
        sent.append({"url": url, **(json or {})})
        return FakeResponse(200)

    monkeypatch.setattr(requests, "post", fake_post)

    return sent
