"""A source that answers "OK" with nothing in it, or with half a file, has not answered. Each of these once was taken as a fact."""
import datetime as dt
import json
from types import SimpleNamespace

import pytest
from conftest import REAL_CASH, REAL_SPLITS

from tradebot import borrow, cash, datatools, db, earnings, facts, filings, market, scan, simbroker

DAY = dt.date(2026, 12, 23)


def _yahoo(monkeypatch, res):
    monkeypatch.setattr(market.httpx, "get", lambda *a, **k: SimpleNamespace(status_code=200, json=lambda: {"chart": {"result": [res]}}))


def test_a_chart_without_days_says_nothing_about_the_stock(monkeypatch):
    _yahoo(monkeypatch, {"meta": {"currency": "RUB", "symbol": "SBER.ME"}, "indicators": {"quote": [{}]}})      # as Yahoo sent it on 24 December 2026
    for ask in (market.bars, REAL_SPLITS, market.dividends):
        with pytest.raises(LookupError):
            ask("SBER.ME")
    with pytest.raises(KeyError):
        market.is_fund("SBER.ME")
    assert market.name("SBER.ME") == "SBER.ME"
    _yahoo(monkeypatch, {"meta": {"longName": "Sberbank"}})
    assert market.name("SBER.ME") == "Sberbank"                          # the missing name was not remembered
    _yahoo(monkeypatch, {"meta": {}, "timestamp": [1766500000], "indicators": {"quote": [{k: [None] for k in ("open", "high", "low", "close", "volume")}]}})
    with pytest.raises(LookupError):
        market.bars("X")


def test_a_price_needs_its_currency_and_must_not_be_zero(monkeypatch):
    says = {"005930.KS": {"regularMarketPrice": 71000.0, "currency": "KRW"}, "KRW=X": {"regularMarketPrice": 1337.87}}
    monkeypatch.setattr(simbroker, "_chart", lambda s: {"meta": says[s]})
    clear = lambda: (simbroker._px_cache.clear(), simbroker._fx_cache.clear())
    clear()
    assert simbroker.quote("005930.KS") == pytest.approx(53.07, abs=.01)          # not 49.7, which Yahoo's rounded 0.0007 makes of it
    for sym, key, wrong in (("005930.KS", "currency", None), ("005930.KS", "regularMarketPrice", 0.0), ("KRW=X", "regularMarketPrice", 0.0)):
        clear()
        right = says[sym][key]
        says[sym][key] = wrong
        with pytest.raises(LookupError):
            simbroker.quote("005930.KS")
        says[sym][key] = right
    clear()


def test_a_cut_off_list_of_companies_is_refused(monkeypatch):
    monkeypatch.setattr(filings, "_get", lambda url: "{}")
    monkeypatch.setattr(filings, "_tickers", {})
    with pytest.raises(LookupError):
        filings.ticker_for("1")
    monkeypatch.setattr(datatools.httpx, "get", lambda *a, **k: SimpleNamespace(json=lambda: {}))
    datatools._ticker_map.cache_clear()
    with pytest.raises(LookupError):
        datatools.cik_for("AAPL")                                        # not "files nothing with the SEC"
    monkeypatch.setattr(cash, "_cache", {})
    monkeypatch.setattr(cash, "_down", [0.0])
    monkeypatch.setattr(cash, "look", REAL_CASH)
    assert cash.no_numbers("AAPL") is False                              # that would make a short half as large again
    assert facts.filings("AAPL") == ["could not be looked up just now, so nothing is known about them"]


def test_empty_company_numbers_are_unknown_and_not_missing(monkeypatch):
    monkeypatch.setattr(datatools, "cik_for", lambda tk: 1)
    monkeypatch.setattr(filings, "_get", lambda url: json.dumps({"cik": 1, "facts": {}}))
    monkeypatch.setattr(cash, "_cache", {})
    monkeypatch.setattr(cash, "_down", [0.0])
    monkeypatch.setattr(cash, "_hollow", {})
    monkeypatch.setattr(cash, "look", REAL_CASH)
    with pytest.raises(LookupError):
        cash.plenty("X", 4)                                              # the new-shares rule waits instead of going short
    assert cash.no_numbers("X") is False and cash._down == [0.0] and cash._cache == {}
    for _ in range(3):
        cash.no_numbers("X")
    assert cash.plenty("X", 4) is None and cash.no_numbers("X") is False      # after the sixth time that is all there is: the rule goes on without


def test_half_a_filing_is_opened_again(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/f.db")
    pages = {"index": "", "xml": "<ownershipDocument><nonDerivativeTable>"}
    monkeypatch.setattr(filings, "_get", lambda url: pages["xml" if url.endswith(".xml") else "index"])
    monkeypatch.setattr(filings, "ticker_for", lambda cik: "X")
    monkeypatch.setattr(filings, "traded_value", lambda tk: 1e8)
    e = {"id": "a", "link": "https://www.sec.gov/Archives/1-index.htm", "summary": ""}
    with pytest.raises(LookupError):
        filings._one("4", e, "X Inc", "1", {})
    pages["index"] = '<td scope="row">1</td><td scope="row"><a href="/Archives/form4.xml">form4.xml</a></td><td scope="row">4</td>'
    with pytest.raises(LookupError):
        filings._one("4", e, "X Inc", "1", {})
    pages["xml"] += "</nonDerivativeTable></ownershipDocument>"
    assert filings._one("4", e, "X Inc", "1", {}) == ("nothing to read", None)


def test_a_borrow_list_that_breaks_off_is_not_used(monkeypatch):
    full = "#BOF|2026.12.24|09:00:00\n#SYM|FEERATE|AVAILABLE|\n" + "".join(f"S{i}|1.0|5000|\n" for i in range(3000))
    monkeypatch.setattr(borrow, "_cache", {"at": 0.0, "tried": 0.0, "rows": {}})
    monkeypatch.setattr(borrow, "_download", lambda: full)
    assert borrow.look("LATER") is None                                  # nothing known, instead of "no shares to borrow"
    monkeypatch.setattr(borrow, "_cache", {"at": 0.0, "tried": 0.0, "rows": {}})
    monkeypatch.setattr(borrow, "_download", lambda: full + "#EOF|3000\n")
    assert borrow.look("LATER") == (0.0, 0) and borrow.look("S7") == (1.0, 5000)


def test_a_halt_list_must_be_complete_and_of_the_day(monkeypatch):
    item = "<item><ndaq:HaltDate>{}</ndaq:HaltDate><ndaq:IssueSymbol>{}</ndaq:IssueSymbol><ndaq:ReasonCode>LUDP</ndaq:ReasonCode></item>"
    today, before = item.format("12/23/2026", "AAA"), item.format("12/22/2026", "OLD")
    for n, rows, ok in ((2, today + before, True), (45, today, False), (1, before, False), (0, "", False), (None, today, True)):
        monkeypatch.setattr(scan, "_empty", {})
        text = (f"<ndaq:numItems>{n}</ndaq:numItems>" if n is not None else "") + rows
        monkeypatch.setattr(scan.httpx, "get", lambda *a, **k: SimpleNamespace(text=text, raise_for_status=lambda: None))
        if ok:
            assert scan.halts(DAY) == {"AAA"}
        else:
            with pytest.raises(LookupError):
                scan.halts(DAY)


def test_half_a_straddle_is_no_forecast(monkeypatch):
    opt = lambda side, bid, ask: {"option": f"X270115{side}00100000", "bid": bid, "ask": ask}
    say = lambda *o: monkeypatch.setattr(earnings.httpx, "get", lambda *a, **k: SimpleNamespace(json=lambda: {"data": {"current_price": 100.0, "options": list(o)}}))
    say(opt("C", 5.9, 6.1), opt("P", 5.9, 6.1))
    assert earnings.implied_move("X", dt.date(2027, 1, 10))["implied_move_pct"] == 12
    for legs in ([opt("C", 5.9, 6.1)], [opt("C", 5.9, 6.1), opt("P", 0, 0)]):
        say(*legs)
        assert earnings.implied_move("X", dt.date(2027, 1, 10)) is None
    monkeypatch.setattr(earnings.httpx, "get", lambda *a, **k: 1 / 0)
    assert "error" in json.loads(datatools.options_implied_move("X", "2027-01-10"))
