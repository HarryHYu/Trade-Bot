"""The lists of what is moving: a source that refuses says nothing, and one that hangs holds up nobody else."""
import threading
import time

import httpx
import pytest

from tradebot import pulse, sources


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setattr(pulse, "_kept", {})
    monkeypatch.setattr(pulse, "_locks", {})
    monkeypatch.setattr(pulse, "PAUSE", 0)


def reply(code, js=None, text=""):
    return httpx.Response(code, json=js, request=httpx.Request("GET", "https://x.example")) if js is not None else httpx.Response(code, text=text, request=httpx.Request("GET", "https://x.example"))


def test_page_views_against_a_week_before(monkeypatch):
    seen = []

    def get(url, *a, **k):
        seen.append(url)
        if len(seen) == 1:
            return reply(404, {})                                  # yesterday is not counted yet
        return reply(200, {"items": [{"articles": [{"article": "Main_Page", "views": 9_000_000}, {"article": "Glue", "views": 90_000 if len(seen) == 2 else 300}, {"article": "Cat", "views": 500}]}]})
    monkeypatch.setattr(sources, "safe_get", get)
    text = pulse.whats_moving("wikipedia", "DE")
    assert "de.wikipedia" in text and "- Glue: 90,000 (300x)" in text and "Main Page" not in text and len(seen) == 3
    assert pulse.whats_moving("wikipedia", "de") == text and len(seen) == 3                  # kept


def test_a_refusal_is_no_news_and_is_not_asked_again_at_once(monkeypatch):
    seen = []
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: seen.append(url) or reply(429, {}))
    first = pulse.whats_moving("wikipedia", "id")
    assert "not available right now" in first and "says nothing" in first and len(seen) == 2          # once, and once more slowly
    assert pulse.whats_moving("wikipedia", "id") == first and len(seen) == 2
    monkeypatch.setattr(pulse.time, "monotonic", lambda t=time.monotonic() + 400: t)
    pulse.whats_moving("wikipedia", "id")
    assert len(seen) == 4                                                                      # after five minutes it is


def test_a_page_that_keeps_scripts_out_is_not_a_quiet_country(monkeypatch):
    monkeypatch.setattr(sources, "safe_get", lambda *a, **k: reply(200, text="<html>are you a robot?</html>"))
    assert "not available right now" in pulse.whats_moving("searches", "US")


def test_a_slow_list_holds_up_nobody_else(monkeypatch):
    go = threading.Event()
    monkeypatch.setattr(pulse, "LISTS", {"games": lambda w: go.wait(5) and "slow", "bets": lambda w: "fast"})
    t = threading.Thread(target=pulse.whats_moving, args=("games",))
    t.start()
    at = time.monotonic()
    assert pulse.whats_moving("bets") == "fast" and time.monotonic() - at < 1
    go.set()
    t.join()
    assert "unknown list" in pulse.whats_moving("weather")
