import datetime as dt

import pytest

from tradebot import db, filings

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
    filings._done.clear()
    return calls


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
