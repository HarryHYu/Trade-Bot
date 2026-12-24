"""One failed request must not cost a trade, a stop, or the daily report."""
import httpx
import pytest

from tradebot import db, execution, main, market, simbroker


class R:
    def __init__(self, body=None, code=200):
        self.body, self.status_code = body, code

    def json(self):
        if self.body is None:
            raise ValueError("not json")
        return self.body


GOOD = {"chart": {"result": [{"meta": {"currency": "USD", "regularMarketPrice": 5.0}}]}}


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(market.time, "sleep", lambda s: None)
    monkeypatch.setattr(market, "_down", [0, 0.0])


def _serve(monkeypatch, *answers):
    asked = []

    def get(url, **k):
        asked.append(url.split("/")[2])
        a = answers[min(len(asked), len(answers)) - 1]
        if isinstance(a, Exception):
            raise a
        return a
    monkeypatch.setattr(market.httpx, "get", get)
    return asked


def test_a_hiccup_is_asked_again_on_the_other_server(monkeypatch):
    asked = _serve(monkeypatch, httpx.ReadTimeout("x"), R({"chart": {"result": None}}), R(GOOD))
    assert market.chart("XYZ")["meta"]["regularMarketPrice"] == 5 and [a[:6] for a in asked] == ["query1", "query2", "query1"]


def test_an_unknown_symbol_is_asked_once_and_an_outage_not_hammered(monkeypatch):
    asked = _serve(monkeypatch, R({"chart": {"result": None}}, 404))
    with pytest.raises(LookupError, match="unknown symbol"):
        market.chart("NOPE")
    assert len(asked) == 1
    asked = _serve(monkeypatch, R(None, 500))
    for _ in range(7):
        with pytest.raises(LookupError):
            market.chart("XYZ")
    assert len(asked) == 5 * 3 + 2


def test_holdings_without_a_price_keep_their_last_one_and_are_not_traded(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/m.db")
    with db.session() as s:
        s.add_all([simbroker.SimPosition(symbol="AAA", qty=10, avg_price=20.0), simbroker.SimPosition(symbol="BBB", qty=-10, avg_price=30.0)])
        db.kv_set(s, "sim_splits", '{"AAA": {"day": "", "px": 22.0, "split": ""}}')
    monkeypatch.setattr(simbroker, "market_open", lambda *a, **k: True)
    prices = {"BBB": 25.0}
    monkeypatch.setattr(simbroker, "quote", lambda s: prices[s])
    br = simbroker.SimBroker()
    px = {p["symbol"]: float(p["current_price"]) for p in br.positions()}
    assert px == {"AAA": 22.0, "BBB": 25.0} and not br.clock("AAA")["is_open"] and br.clock("BBB")["is_open"]
    prices["AAA"] = 23.0
    br.positions()
    assert br.clock("AAA")["is_open"]


def test_stops_are_looked_at_even_when_new_orders_fail(monkeypatch):
    done = []

    class Br:
        def charge_borrowing(self):
            done.append("fees")
    monkeypatch.setattr(main, "get_broker", Br)
    monkeypatch.setattr(execution, "execute_approved", lambda: 1 / 0)
    monkeypatch.setattr(execution, "sync_fills", lambda: done.append("fills"))
    monkeypatch.setattr(execution, "manage_exits", lambda: done.append("stops"))
    monkeypatch.setattr(main.hedge, "rebalance", lambda: 1 / 0)
    main.trade_cycle()
    assert done == ["fills", "stops", "fees"]


def test_a_trade_without_prices_is_tried_again_with_the_rules(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/m.db")
    monkeypatch.setattr(execution, "propose_for_thesis", lambda tid: 1 / 0)
    main._propose(7)
    with db.session() as s:
        assert db.rules_todo(s) == {"7": 1}


def test_a_report_lives_with_missing_prices(tmp_path, monkeypatch):
    import time

    from tradebot import ledger
    monkeypatch.setattr(ledger, "_fetch_history", lambda s: 1 / 0)
    monkeypatch.setattr(ledger, "_hist_cache", {"AAA": (time.time() - 7200, (("2026-12-22", 1, 1, 1, 1),)), "OLD": (time.time() - 90000, ())})
    assert ledger.last_close("AAA") == ("2026-12-22", 1)
    with pytest.raises(ZeroDivisionError):
        ledger.history("OLD")
    monkeypatch.setattr(ledger, "load", lambda name: [dict(stance="rejected", ticker="NEW", implied="long", stage="opus", flagged="2026-12-01", idea="x")])
    assert "opus" not in ledger.rejection_summary("2026-12-23")
