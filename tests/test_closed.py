"""Addresses whose owners do not want programs (config/sources.yaml, `closed`): nothing asks them, and nobody takes that for "nothing happened"."""
import datetime as dt
from types import SimpleNamespace

import pytest
from conftest import REAL_CLOSED

from tradebot import collectors, earnings, health, notices, papers, pulse, sources


@pytest.fixture(autouse=True)
def real_list(monkeypatch, every_door_open):
    monkeypatch.setattr(sources, "closed", REAL_CLOSED)
    monkeypatch.setattr(notices, "_kept", {})


@pytest.mark.parametrize("url, shut", [
    ("https://www.asx.com.au/asx/v2/statistics/todayAnns.do", True), ("https://announcements.asx.com.au/asxpdf/1.pdf", True), ("https://notasx.com.au/x", False),
    ("https://dart.fss.or.kr/api/todayRSS.xml", False), ("https://dart.fss.or.kr/dsaf001/main.do?rcpNo=1", True), ("https://dart.fss.or.kr/report/viewer.do?rcpNo=1", True),
    ("https://newsweb.oslobors.no/message/1", True), ("https://api3.oslo.oslobors.no/v1/newsreader/list", True), ("https://www.release.tdnet.info/inbs/1.pdf", True),
    ("https://webapi.yanoshin.jp/webapi/tdnet/list/20261228.json", False), ("https://openapi.twse.com.tw/v1/opendata/t187ap04_L", False), ("https://WWW.INVESTEGATE.CO.UK/x", True)])
def test_which_doors_are_shut(url, shut):
    assert bool(sources.closed(url)) is shut


def test_nothing_is_asked_there(monkeypatch):
    monkeypatch.setattr(sources.httpx, "stream", lambda *a, **k: pytest.fail("asked"))
    monkeypatch.setattr(sources, "_addresses", lambda h, p: ["93.184.216.34"])
    with pytest.raises(sources.Closed):
        sources.safe_get("https://www.asx.com.au/x")
    with pytest.raises(papers.Refused, match="closed to programs"):
        papers.fetch("https://www.release.tdnet.info/inbs/1.pdf")
    monkeypatch.setattr(earnings.httpx, "get", lambda *a, **k: pytest.fail("asked"))
    assert earnings.implied_move("X", dt.date(2027, 1, 10)) is None
    assert collectors._safe_page(SimpleNamespace(id=1, key="https://investor.nvidia.com/news/default.aspx")) is None
    assert sources.add("web_page", "https://www.asx.com.au/x").startswith("Not watched")


def test_a_board_that_is_shut_is_left_out_and_a_scout_is_told(monkeypatch):
    monkeypatch.setattr(pulse, "_get", lambda url, **k: pytest.fail(f"asked {url}"))
    monkeypatch.setattr(notices, "_filed", lambda *a: [])
    said = notices.company_notices("AU")
    assert "does not let programs read its list" in said and "news_search" in said
    monkeypatch.setattr(notices, "_board", lambda b: 0)
    assert set(notices.BOARDS) - set(notices.collect()) == {"AU", "NO", "GB"}
    long_ago = dt.datetime(2026, 11, 1)
    assert set(health.silent({"notices/AU": long_ago, "notices/JP": long_ago}, dt.datetime(2026, 12, 29))) == {"silent notices/JP"}


def test_counts_kept_once_an_hour_are_asked_once_an_hour(monkeypatch):
    monkeypatch.setattr(collectors, "_asked_in", {})
    assert collectors._once_an_hour("x", "https://apis.roblox.com/") and not collectors._once_an_hour("x", "https://apis.roblox.com/")


def test_a_doubtful_source_can_be_shut_with_one_line(monkeypatch):
    """The lines with a # in config/sources.yaml: each works once the # is gone."""
    from tradebot import explore
    monkeypatch.setattr(sources, "closed", lambda url: "" if "google" in url else "the owner decided so")
    for m in (collectors, earnings, explore):
        monkeypatch.setattr(m.httpx, "get", lambda url, **k: pytest.fail(f"asked {url}") if "google" not in url else SimpleNamespace(text="", raise_for_status=lambda: None))
    assert "the owner decided so" in explore.steam_players(1) and explore._news("a", "US", 0, 5) == []
    assert collectors.roblox_charts() == 0 == collectors.steam_players([{"appid": 1, "name": "x"}])
