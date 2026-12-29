"""Sources that bring less than they should without anybody noticing (audit of 29 December 2026)."""
import datetime as dt

import httpx
import pytest

from tradebot import collectors, db, filings, health, notices, papers, pulse, sources

NOW = dt.datetime(2026, 12, 16, 12)       # a Wednesday


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/s.db")
    for name in ("_kept", "_gb_past"):
        monkeypatch.setattr(notices, name, {})


def item(n, source="news/a", **k):
    return dict(source=source, source_tier=2, external_id=n, title="Plant burns - Paper", text="", published_at=db.utcnow()) | k


def rows():
    with db.session() as s:
        return s.scalars(db.select(db.Item).order_by(db.Item.id)).all()


@pytest.mark.parametrize("code,body", [(429, b"<html>sorry</html>"), (200, b"<html><body>unusual traffic</body></html>"), (503, b"")])
def test_a_refusal_is_not_taken_for_a_feed_without_news(monkeypatch, caplog, code, body):
    asked = []
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: asked.append(url) or httpx.Response(code, content=body))
    assert collectors.rss([{"name": f"f{i}", "url": f"https://one.example/{i}"} for i in range(9)]) == 0
    assert len(asked) == 3 and "is no feed" in caplog.text


def test_an_empty_feed_is_no_failure(monkeypatch, caplog):
    monkeypatch.setattr(sources, "safe_get", lambda *a, **k: httpx.Response(200, content=b'<rss version="2.0"><channel><title>x</title></channel></rss>'))
    assert collectors.rss([{"name": "f", "url": "https://one.example/"}]) == 0 and "is no feed" not in caplog.text


def test_searches_ask_for_the_last_week_unless_they_say_otherwise():
    assert "when%3A3d" in sources.news_query_url("oil OR gas") and "when%3A3d" not in sources.news_query_url("oil when:1d")


def test_taiwan_is_judged_by_the_headline_only():
    assert not notices._dull("本公司資通安全事故之說明 | 1.董事會決議日期:115/12/27") and notices._dull("公告本公司董事會決議 | 1.事實發生日")


def test_all_pages_of_london_are_read_and_a_past_day_only_once(monkeypatch):
    asked = []
    line = '<tr><td>29 Dec 2026 07:00 AM</td><td>RNS</td><td>Firm (AB)</td><td><a class="announcement-link" href="https://x.example/{0}">Contract {0}</a></td></tr>'

    def get(url, **k):
        asked.append(url)
        n = int(url.split("page=")[1]) if "page=" in url else 1
        return httpx.Response(200, text="".join(line.format(f"{n}-{i}") for i in range(50 if n < 3 else 7)))
    monkeypatch.setattr(pulse, "_get", get)
    assert len(notices._britain(2)) == 214 and len(asked) == 6
    assert len(notices._britain(2)) == 214 and len(asked) == 9


def test_a_loud_notice_that_cannot_be_opened_survives_a_restart_and_the_end_of_the_list(monkeypatch):
    monkeypatch.setattr(papers, "text", lambda url: (_ for _ in ()).throw(ValueError("no")))
    monkeypatch.setattr(notices.time, "sleep", lambda s: None)
    lists = [[("2026-12-28T08:37", "Firm X.OL", "Contract terminated", "https://x.example/1")], [], []]
    monkeypatch.setitem(notices.BOARDS, "NO", lambda days: lists.pop(0))
    made = []
    for _ in range(3):
        notices._kept.clear()                  # a new process, a new list
        made.append(notices._board("NO"))
    assert made == [0, 0, 1] and rows()[0].title.endswith("Contract terminated")


def test_metrics_of_its_own_do_not_hide_that_the_news_stopped():
    h = lambda n: NOW - dt.timedelta(hours=n)
    last = {"roblox/top-earning": h(0), "news/oil": h(7), "news/fda": h(9), "sec/8-K": h(2), "notices/JP": h(49), "notices/KR": h(51)}
    assert set(health.silent(last, NOW)) == {"silent news/", "silent notices/KR"}
    assert not health.silent({"sec/8-K": dt.datetime(2026, 12, 12, 2), "notices/HK": dt.datetime(2026, 12, 11, 15)}, dt.datetime(2026, 12, 14, 11))     # a weekend


def test_the_status_names_sources_that_never_brought_anything():
    sources.add("news_query", "x", "dead"); sources.add("news_query", "y", "a"); sources.add("subreddit", "stocks", "stocks")
    collectors.store([item("1")])
    with db.session() as s:
        for x in s.scalars(db.select(db.Source)):
            x.created_at -= dt.timedelta(days=30)
    assert health.never() == {"news/dead": "never", "reddit/stocks": "never: reddit_client_id is missing"}


def test_the_first_pass_after_a_start_reads_all_pages_of_the_sec(monkeypatch):
    """A restart forgets the filings that wait for a price. After 21:00 UTC they leave the first page within the hour."""
    from test_filings import ENTRY, FEED
    asked = []

    def get(url):
        asked.append(url)
        page = int(url.split("start=")[1].split("&")[0]) // 100
        return FEED.format("".join(ENTRY.format(form="8-K/A", name="X", cik=f"{page * 100 + i:010}", items="") for i in range(100)))
    monkeypatch.setattr(filings, "_get", get)
    monkeypatch.setattr(filings, "_passes", [0])
    monkeypatch.setattr(filings, "load_yaml", lambda name: {"filings": {"forms": ["8-K"], "pages": 3}})
    monkeypatch.setattr(filings, "_done", dict.fromkeys(e.id for p in (0, 1, 2) for e in filings.feedparser.parse(get(f"start={p * 100}&")).entries[:50]))
    asked.clear()
    filings.collect(); assert len(asked) == 3
    filings.collect(); assert len(asked) == 4


def test_what_the_australian_exchange_marks_as_price_sensitive_is_opened(monkeypatch):
    monkeypatch.setattr(papers, "text", lambda url: "the paper")
    monkeypatch.setattr(notices.time, "sleep", lambda s: None)
    monkeypatch.setitem(notices.BOARDS, "AU", lambda days: [("29/12/2026 9:30 AM", "ROG.AX", "price sensitive: Yarrow Program Mobilising", "https://x.example/1"), ("29/12/2026 9:31 AM", "ABC.AX", "Change of Registry", "https://x.example/2")])
    assert notices._board("AU") == 2 and [i.text for i in rows()] == ["the paper", ""]
