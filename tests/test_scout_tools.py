"""What four scouts were told wrongly on 28 December 2026: a refused page counted as a paper without the word, a list that had begun anew as a holiday, too many words as no news."""
import datetime as dt

import httpx
import pytest

from tradebot import company, datatools, db, explore, market, notices, papers, simbroker, sources
from tradebot.db import Item, session, utcnow


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    db.init_db(f"sqlite:///{tmp_path}/s.db")


def page(monkeypatch, body, status=200, seen=None):
    def get(url, *a, **k):
        if seen is not None:
            seen.append(url)
        b = body[url] if isinstance(body, dict) else body
        return httpx.Response(status, content=b.encode(), headers={"content-type": "text/html; charset=utf-8"}, request=httpx.Request("GET", url))
    monkeypatch.setattr(sources, "safe_get", get)
    papers._kept.clear()


@pytest.mark.parametrize("find", ["", "tariff"])
@pytest.mark.parametrize("status,why", [(403, "does not let a program read"), (429, "error 429"), (404, "no such page")])
def test_an_error_page_is_no_paper(monkeypatch, find, status, why):
    page(monkeypatch, "<html><h1>Forbidden</h1></html>", status)
    out = explore.fetch_url("https://a.example/x", find=find)
    assert "NOTHING WAS READ" in out and why in out and "0 times" not in out and "says nothing about what is in it" in out
    with pytest.raises(papers.Refused):
        papers.text("https://a.example/x")                    # a notice without its paper is tried again, not stored with the words of the error


def test_an_empty_page_does_not_say_that_a_word_is_missing(monkeypatch):
    page(monkeypatch, "<html><body>Loading</body></html>")
    out = explore.fetch_url("https://a.example/x", find="tariff|Mexico")
    assert "Only 7 characters came" in out and "0 times" not in out


def test_a_page_of_menus_says_that_the_article_is_missing(monkeypatch):
    page(monkeypatch, "<html><body><nav>" + "".join(f"<a href='/{i}'>Menu {i}</a> " for i in range(20)) + "</nav><div id='app'></div></body></html>")
    assert "little more than its menus" in explore.fetch_url("https://a.example/x", find="arbitration")
    page(monkeypatch, "<html><body><article>" + "".join(f"<p>On day {i} the arbitration number {i * 7} was filed in Toronto by lender {i * 13} of the plant, which stands still.</p>" for i in range(12)) + "</article><div>Imprint, arbitration board and privacy</div></body></html>")
    out = explore.fetch_url("https://a.example/y", find="arbitration|privacy")
    assert "menus" not in out and "'arbitration': 12 times" in out and "'privacy'" in out.split("around it: ")[1] and "Imprint" not in out      # the article first
    assert "Imprint, arbitration board and privacy" in explore.fetch_url("https://a.example/y", find="privacy")


def test_msn_shows_the_article_and_the_paper_it_comes_from(monkeypatch):
    at, seen = "https://www.msn.com/en-us/news/money/supplier-files/ar-AA2ko2aP?ocid=x", []
    page(monkeypatch, {at: "<html></html>", "https://assets.msn.com/content/view/v2/Detail/en-us/AA2ko2aP":
                       '{"title": "Supplier files", "abstract": "a", "body": "<p>The jeweller owes <b>eleven</b> creditors money, a court paper shows, and the largest of them is a bank in Florida.</p>", "sourceHref": "https://street.example/1"}'}, seen=seen)
    out = explore.fetch_url(at)
    assert "eleven" in out and "https://street.example/1" in out and len(seen) == 2


def filed(title, text="", board="KR", age=3, who="[KOSPI] Hanbit"):
    with session() as db:
        db.add(Item(source=f"notices/{board}", external_id=title + str(age), url="https://dart.example/9", title=f"{who}: {title}", text=text, published_at=utcnow() - dt.timedelta(days=age),
                    observed_at=utcnow() - dt.timedelta(days=age), meta={"company": who, "exchange": board}))


def test_a_list_that_has_begun_anew_is_filled_up_from_the_desks_own_file(monkeypatch):
    monkeypatch.setattr(notices, "BOARDS", notices.BOARDS | {"KR": lambda days: []})
    notices._kept.clear()
    out = notices.company_notices("KR", days=5)
    assert "no sign that nothing happened" in out and "holiday" not in out
    filed("생산중단")
    filed("공급계약 해지", "상대방: 데브레첸 공장, 금액 1,200억원")
    filed("화재", age=40)
    out = notices.company_notices("KR", days=5)
    assert "2 older ones on the desk's file" in out and "[KOSPI] Hanbit | 생산중단 | https://dart.example/9" in out and "화재" not in out
    out = notices.company_notices("KR", "데브레첸", 5)            # stands in the paper only
    assert "공급계약 해지 [in the paper: ...상대방: 데브레첸 공장, 금액 1,200억원...]" in out and "생산중단" not in out
    assert "nothing with 100% is on file" in notices.company_notices("KR", "100%", 5)          # a sign that means something to the database


def test_what_is_on_the_list_and_on_file_is_shown_once(monkeypatch):
    monkeypatch.setattr(notices, "BOARDS", notices.BOARDS | {"KR": lambda days: [("28 Dec 2026 02:00", "[KOSPI] Hanbit", "생산중단", "https://dart.example/9")]})
    notices._kept.clear()
    filed("생산중단")
    for words in ("", "생산중단"):
        out = notices.company_notices("KR", words, 5)
        assert out.count("dart.example/9") == 1 and "back to 28 Dec 02:00 UTC" in out and "on the desk's file" not in out


def test_a_board_that_is_shut_still_gives_what_is_on_file(monkeypatch):
    monkeypatch.setattr(notices, "BOARDS", notices.BOARDS | {"JP": lambda days: (_ for _ in ()).throw(httpx.ConnectError("x"))})
    notices._kept.clear()
    filed("火災のお知らせ", board="JP", who="瑞光 6279.T")
    out = notices.company_notices("JP", days=5)
    assert "does not answer now" in out and "火災のお知らせ" in out


def test_the_word_search_says_which_phrase_nobody_wrote(monkeypatch):
    n = {'"sole supplier" "ceased"': 0, '"sole supplier"': 3, '"ceased"': 812}
    def get(url):
        import json
        import urllib.parse
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["q"][0]
        return json.dumps({"hits": {"total": {"value": n[q], "relation": "eq"}, "hits": []}}).encode()
    monkeypatch.setattr(datatools.filings, "_get", get)
    out = datatools.sec_search('"sole supplier" "ceased"', 14, ["8-K"])
    assert "of the kinds 8-K" in out and '"sole supplier": 3; "ceased": 812' in out
    n['"sole supplier"'] = 0
    assert "alone" not in datatools.sec_search('"sole supplier"')


def test_too_many_words_are_tried_again_with_fewer(monkeypatch):
    asked = []
    monkeypatch.setattr(explore, "_news", lambda q, at, days, n: asked.append(q) or (["- a | b | c"] if len(q.split()) <= 3 else []))
    out = explore.news_search("工厂 停产 订单 取消 公告", "CN", 5)
    assert asked == ["工厂 停产 订单 取消 公告", "工厂 停产 订单"] and out.startswith("(nothing holds all 5 words; this is what '工厂 停产 订单' brings)")
    asked.clear()
    monkeypatch.setattr(explore, "_news", lambda q, at, days, n: asked.append(q) or [])
    assert "give two or three, and in this country in its own language" in explore.news_search("a b", "KR") and asked == ["a b"]
    asked.clear()
    explore.news_search('"force majeure" plant site:x.example now', "US")
    assert len(asked) == 1                                       # a search with signs in it is somebody's own: not cut up


def test_a_price_that_is_not_there_yet_is_no_standstill(monkeypatch):
    bars = [{"t": dt.datetime(2026, 12, d), "c": 100.0 + d, "v": 1e6, "o": 100.0, "h": 130.0, "l": 100.0} for d in (21, 22, 23, 24)]
    monkeypatch.setattr(market, "bars", lambda *a, **k: bars)
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.0)
    monkeypatch.setattr(company, "_get", lambda path, **k: {"timeseries": {"result": []}, "quotes": []})
    assert "no price yet from 2026-12-26 or later: the last one is of 2026-12-24" in company.company("AAPL", since="2026-12-26")
    assert "(close of 22 Dec to 24 Dec)" in company.company("AAPL", since="2026-12-23")
