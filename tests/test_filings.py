import datetime as dt

import pytest

from tradebot import db, filings, market

REAL_VALUE = filings.traded_value
FEED = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">{}</feed>"""
ENTRY = """<entry><title>{form} - {name} ({cik}) (Filer)</title><link rel="alternate" href="https://www.sec.gov/Archives/{cik}-index.htm"/>
<summary type="html">Filed: 2026-12-09 {items}</summary><updated>2026-12-09T07:05:00-05:00</updated><id>acc-{form}-{cik}</id></entry>"""
INDEX = """<tr><td scope="row">1</td><td scope="row"><a href="/ix?doc=/Archives/main.htm">main.htm</a> iXBRL</td><td scope="row">8-K</td></tr>
<tr><td scope="row">2</td><td scope="row"><a href="/Archives/ex991.htm">ex991.htm</a></td><td scope="row">EX-99.1</td></tr>"""


@pytest.fixture
def sec(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/f.db")
    calls = []

    def get(url):
        calls.append(url)
        if "getcurrent" in url:
            if "type=8-K" not in url:
                return FEED.format("")
            e = [("8-K", "Chewy, Inc.", "0000000001", "Item 2.02: Results"), ("8-K", "Tiny Co", "0000000002", "Item 8.01: Other"),
                 ("8-K/A", "Chewy, Inc.", "0000000001", "Item 2.02"), ("8-K", "Chewy, Inc.", "0000000003", "Item 9.01: Exhibits")]
            return FEED.format("".join(ENTRY.format(form=f, name=n, cik=c, items=i) for f, n, c, i in e))
        if url.endswith("-index.htm"):
            return INDEX
        return "<p>Net sales rose 8.3 percent.</p>" + "<p>filler</p>" * 700 + "<p>Outlook: we raise our full year guidance.</p>"
    monkeypatch.setattr(filings, "_get", get)
    monkeypatch.setattr(filings, "ticker_for", lambda cik: {"1": "CHWY", "2": "TINY", "3": "CHWY"}[str(int(cik))])
    monkeypatch.setattr(filings, "traded_value", lambda tk: 1e8 if tk == "CHWY" else 1e5)
    for x in (filings._done, filings._waiting, filings._liquid, filings._refused):
        x.clear()
    return calls


@pytest.fixture
def yahoo(sec, monkeypatch):
    """What Yahoo does when asked for a price, by stock, and who was asked for."""
    from types import SimpleNamespace
    y = SimpleNamespace(says={"CHWY": 429, "TINY": 429, "SPY": 429}, asked=[], sec=sec)

    def get(url, **k):
        s = url.rsplit("/", 1)[-1]
        y.asked.append(s)
        v = y.says[s]
        res = {"timestamp": [1766500000], "indicators": {"quote": [{k: [10.0] for k in ("open", "high", "low", "close")} | {"volume": [v / 10]}]}}
        return SimpleNamespace(status_code=404 if v == 404 else 200, json=lambda: 1 / 0 if v == 429 else {"chart": {"result": [res]}})
    monkeypatch.setattr(market.httpx, "get", get)
    monkeypatch.setattr(market.time, "sleep", lambda s: None)
    monkeypatch.setattr(filings, "traded_value", REAL_VALUE)
    y.clock = [1000.0]
    monkeypatch.setattr(filings.time, "monotonic", lambda: y.clock[0])
    return y


def test_filings_are_opened_and_only_for_tradable_companies(sec):
    assert filings.collect() == 1
    with db.session() as s:
        it = s.scalars(db.select(db.Item)).one()
        assert it.meta["ticker"] == "CHWY" and it.published_at == dt.datetime(2026, 12, 9, 12, 5)
        assert "Net sales rose 8.3 percent" in it.text and "raise our full year guidance" in it.text   # contents, not a cover line
    n = len([u for u in sec if u.endswith("-index.htm")])
    assert filings.collect() == 0 and len([u for u in sec if u.endswith("-index.htm")]) == n            # nothing is opened twice


def test_only_real_insider_buying_counts():
    tx = """<nonDerivativeTransaction><transactionCode>{c}</transactionCode><transactionShares><value>{n}</value></transactionShares>
    <transactionPricePerShare><value>{p}</value></transactionPricePerShare></nonDerivativeTransaction>"""
    x = "<officerTitle>CEO</officerTitle>"
    assert "$500,000 in total" in filings.insider_buys(x + tx.format(c="P", n=50000, p=10), 1e5)
    assert filings.insider_buys(x + tx.format(c="A", n=50000, p=10), 1e5) is None    # a grant
    assert filings.insider_buys(x + tx.format(c="P", n=100, p=10), 1e5) is None      # too small


def test_a_watched_company_has_no_size_floor(sec):
    from tradebot import sources
    sources.add("sec_ticker", "tiny")
    assert filings.collect() == 2            # Chewy, and Tiny although it hardly trades


def test_a_refused_price_is_no_verdict_and_the_filing_waits_even_after_it_left_the_list(yahoo, monkeypatch):
    assert filings.collect() == 0 and not filings._liquid and len(filings._waiting) == 2      # the routine one needs no price
    get = filings._get
    monkeypatch.setattr(filings, "_get", lambda u: FEED.format("") if "getcurrent" in u else get(u))
    yahoo.says |= {"CHWY": 1e8, "TINY": 1e5}
    yahoo.clock[0] += 600
    assert filings.collect() == 1 and not filings._waiting and len(filings._done) == 2
    yahoo.asked.clear()
    assert filings.collect() == 0 and yahoo.asked == []


def test_an_unknown_symbol_is_remembered(yahoo):
    yahoo.says |= {"CHWY": 1e8, "TINY": 404}
    assert filings.collect() == 1 and filings.traded_value("TINY") == 0 and yahoo.asked.count("TINY") == 1


def test_while_yahoo_is_away_one_question_a_pass_is_enough(yahoo, monkeypatch):
    many = "".join(ENTRY.format(form="8-K", name="X", cik=f"{i:010d}", items="Item 2.02") for i in range(90))
    monkeypatch.setattr(filings, "_get", lambda u: FEED.format(many if "type=8-K" in u else ""))
    monkeypatch.setattr(filings, "ticker_for", lambda cik: f"T{int(cik)}")
    yahoo.says |= {f"T{i}": 429 for i in range(90)}
    filings.collect()
    assert len(set(yahoo.asked)) < 15 and len(filings._waiting) == 90
    for _ in range(3):
        yahoo.asked.clear()
        market._down[1] -= 240                 # four minutes later
        yahoo.clock[0] += 240
        assert filings.collect() == 0 and set(yahoo.asked) == {"SPY"} and len(yahoo.asked) <= 3


def test_a_price_refused_for_one_stock_is_asked_for_less_and_less_often(yahoo):
    yahoo.says |= {"CHWY": 1e8}
    n = []
    for _ in range(15):                        # an hour
        market._down[0] = 0
        yahoo.asked.clear()
        filings.collect()
        n.append(bool(yahoo.asked.count("TINY")))
        yahoo.clock[0] += 240
    assert n[:4] == [True, True, False, True] and sum(n) == 5


def test_small_companies_listing_notices_and_resale_prospectuses_are_kept_for_the_rule_only(sec, monkeypatch):
    from tradebot import newshares
    value = [3e6]
    monkeypatch.setattr(filings, "traded_value", lambda tk: value[0])
    one = lambda form, items="": filings._one(form, {"id": "a", "link": "a-index.htm", "summary": items}, "Tiny Co", "2", {"min_dollar_volume_usd": 5e6})[1]
    for form, items in (("424B3", ""), ("8-K", "Item 2.02: x Item 3.01: y")):
        it = one(form, items)
        assert it["triaged"] and it["meta"]["rule_only"] and it["source"] != "sec/8-K" and newshares.what(it["meta"]["form"], it["meta"]["items"])
    assert not one("S-1") and not one("8-K", "Item 2.02: x") and not one("8-K", "Item 3.02: x") and not sec      # tested from $20M a day; nothing was opened
    value[0] = 1e6
    assert not one("424B3") and not one("8-K", "Item 3.01: y")
    value[0] = 6e6
    assert "rule_only" not in one("424B3")["meta"] and one("8-K", "Item 3.01: y")["source"] == "sec/8-K"


def test_the_terms_in_the_report_stand_beside_the_press_release(monkeypatch):
    """28 December 2026: the only "release" of XPLR's sale was a voting agreement; that the company is being bought stood in the report alone, which nobody saw."""
    pages = {"m": "<p>cover page</p> Item 1.01. Entry into a Material Definitive Agreement. Agreement and Plan of Merger " + "terms " * 900,
             "x": "<p>EX-99.1 2 a.htm EX-99.1 VOTING AND SUPPORT AGREEMENT " + "whereas " * 900 + "</p>", "y": "Second exhibit " + "more " * 900}
    monkeypatch.setattr(filings, "_get", lambda u: pages[u])
    docs = [("8-K", "m"), ("EX-99.1", "x"), ("EX-99.2", "y")]
    new, old = filings.body("8-K", docs, ["1.01", "9.01"]), filings.body("8-K", docs, ["2.02", "9.01"])
    assert "Agreement and Plan of Merger" in new and new.index("VOTING") < new.index("THE REPORT ITSELF: Item 1.01") < new.index("Second exhibit") and len(new) <= 6000
    assert "THE REPORT ITSELF" not in old and "Second exhibit" in old                 # results: the release has the numbers, the report only points to it
    assert filings.body("8-K", docs[:1], ["8.01"]).startswith("Item 1.01")


@pytest.mark.parametrize("page, says", [
    ("Filed Pursuant to Rule 424(b)(3) Registration No. 333-290001 PROSPECTUS Acme Corp. 12,345,678 Shares of Common Stock This prospectus relates to the resale by the selling stockholders", "12,345,678 Shares of Common Stock"),
    ("PROSPECTUS SUPPLEMENT NO. 7 Acme Corp. This prospectus supplement is being filed to update the prospectus with our report on Form 8-K, which says the loan was called", "This prospectus supplement is being filed to update"),
    ("nothing that anybody could use", "")])
def test_a_prospectus_says_on_its_first_page_who_sells_what(monkeypatch, page, says):
    monkeypatch.setattr(filings, "documents", lambda url: [("EX-5.1", "x"), ("424B3", "y")])
    monkeypatch.setattr(filings, "_get", lambda url: {"y": f"<html><p>{page}</p></html>"}[url])
    got = filings.cover("https://index")
    assert says in got and bool(got) == bool(says) and len(got) <= 500


def test_a_prospectus_that_does_not_open_is_still_kept_for_the_rule(monkeypatch):
    monkeypatch.setattr(filings, "ticker_for", lambda cik: "ACME")
    monkeypatch.setattr(filings, "traded_value", lambda tk: 9e7)
    monkeypatch.setattr(filings, "documents", lambda url: 1 / 0)
    got = filings._one("424B3", {"id": "1", "link": "https://index", "summary": ""}, "Acme", "1", {})[1]
    assert got["source"] == "sec/424B3" and got["triaged"] and "Not opened" in got["text"]
    monkeypatch.setattr(filings, "cover", lambda url: "12,345,678 Shares of Common Stock")
    assert filings._one("424B3", {"id": "1", "link": "https://index", "summary": ""}, "Acme", "1", {})[1]["text"] == "resale prospectus. 12,345,678 Shares of Common Stock"
