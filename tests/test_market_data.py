"""One failed request must not cost a trade, a stop, or the daily report."""
import datetime as dt
import time

import httpx
import pytest

from tradebot import db, execution, ledger, main, market, simbroker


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
    assert done == ["fills", "stops", "fills", "fees"]


def test_a_trade_without_prices_is_tried_again_with_the_rules(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/m.db")
    monkeypatch.setattr(execution, "propose_for_thesis", lambda tid: 1 / 0)
    execution.propose(7)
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


def test_a_missing_price_is_not_asked_for_again_and_again(monkeypatch):
    import time

    from tradebot import ledger
    asked = []
    monkeypatch.setattr(ledger, "_fetch_history", lambda s: asked.append(s) or 1 / 0)
    monkeypatch.setattr(ledger, "_hist_cache", {"AAA": (time.time() - 7200, (("2026-12-22", 1, 1, 1, 1),))})
    for _ in range(50):
        assert ledger.last_close("AAA")[1] == 1
        with pytest.raises((ZeroDivisionError, LookupError)):
            ledger.history("NEW")
    assert asked == ["AAA", "NEW"] and ledger.stale("AAA")
    ledger._hist_failed["AAA"] -= 700
    monkeypatch.setattr(ledger, "_fetch_history", lambda s: (("2026-12-23", 2, 2, 2, 2),))
    assert ledger.last_close("AAA")[1] == 2 and not ledger.stale("AAA")


def test_nothing_is_settled_on_old_prices(tmp_path, monkeypatch):
    import time

    from tradebot import ledger
    bars = (("2026-12-21", 100, 100, 100, 100), ("2026-12-22", 100, 101, 99, 100))
    p = dict(id="P1", status="open", made="2026-12-20", resolve_by="2026-12-23", auto=dict(symbol="AAA", op="move_pct_ge", level=4, ref=100))
    settled = []
    monkeypatch.setattr(ledger, "load", lambda name: [p])
    monkeypatch.setattr(ledger, "resolve", lambda *a, **k: settled.append(k["outcome"]))
    monkeypatch.setattr(ledger, "_hist_cache", {"AAA": (time.time() - 7200, bars)})
    monkeypatch.setattr(ledger, "_fetch_history", lambda s: 1 / 0)
    assert ledger.auto_resolve("2026-12-23") == [] and settled == []
    ledger._hist_failed.clear()
    monkeypatch.setattr(ledger, "_fetch_history", lambda s: bars + (("2026-12-23", 100, 106, 100, 106),))
    assert ledger.auto_resolve("2026-12-23") == ["P1"] and settled == ["yes"]


@pytest.fixture
def two_shorts(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/l.db")
    with db.session() as s:
        s.add_all([simbroker.SimPosition(symbol=x, qty=-10, avg_price=30.0) for x in ("GONE", "BBB")])
        db.kv_set(s, "sim_cash", "10000")
        db.kv_set(s, "sim_splits", '{"GONE": {"day": "", "px": 22.0, "split": ""}}')
        db.kv_set(s, "sim_borrow_date", "2026-12-20")
    monkeypatch.setattr(simbroker, "market_open", lambda *a, **k: True)
    prices = {"BBB": 25.0, "SPY": 500.0}
    monkeypatch.setattr(simbroker, "quote", lambda s: prices[s])
    return simbroker.SimBroker(), prices


def test_one_short_without_a_price_does_not_spare_the_others_the_fee(two_shorts, monkeypatch):
    monkeypatch.setattr("tradebot.borrow.look", lambda s: (36.5, 9000))
    br, _ = two_shorts
    assert br.charge_borrowing() == pytest.approx((220 + 250) * .001 * min(7, (dt.datetime.now(simbroker.NY).date() - dt.date(2026, 12, 20)).days))


def test_a_holding_without_any_price_for_days_is_closed_at_the_last_one(two_shorts, monkeypatch):
    br, prices = two_shorts
    monkeypatch.setattr("tradebot.telegram.send", lambda *a, **k: None)
    monkeypatch.setattr("tradebot.recorder.on_close", lambda pid: None)
    with db.session() as s:
        s.add(db.Proposal(symbol="GONE", side="sell", qty=10, state="filled", role="main", fill_price=30.0, stop_price=45.0, take_profit=1.0, client_order_id="c", entry_ref_price=30.0, notional=300.0))
    br.account()
    assert br.lost() == {} and execution.manage_exits() == 0
    with db.session() as s:
        db.kv_set(s, "sim_no_price", '{"GONE": "2026-12-01T00:00:00"}')
    spy = prices.pop("SPY")
    assert br.lost() == {}                       # nobody has a price: that is Yahoo, not the stock
    prices["SPY"] = spy
    assert execution.manage_exits() == 1 and [p["symbol"] for p in br.positions()] == ["BBB"]
    with db.session() as s:
        p = s.scalars(db.select(db.Proposal)).one()
        assert (p.state, p.exit_reason, p.exit_price) == ("closed", "no_price", 22.0)


def test_the_database_is_free_while_a_price_is_awaited(two_shorts, monkeypatch):
    br, prices = two_shorts
    seen = []

    def slow(symbol):
        with db.session() as s:                  # another job writes meanwhile; with the database locked this would fail
            db.kv_set(s, "other", symbol)
        seen.append(symbol)
        return 25.0
    monkeypatch.setattr(simbroker, "quote", slow)
    monkeypatch.setattr(simbroker, "tradable_now", lambda s: True)
    assert br.submit_bracket("CCC", "buy", 1, None, None, "n1")["status"] == "filled"
    br.close_position("BBB")
    assert seen == ["CCC", "BBB"]


def test_the_list_of_orders_to_make_loses_nothing(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    db.init_db(f"sqlite:///{tmp_path}/t.db")

    def add(n):
        with db.session() as s:
            db.rules_todo(s, {n: 0})
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(add, range(200)))
    with db.session() as s:
        assert len(db.rules_todo(s)) == 200


def test_a_killed_thesis_is_not_traded_on_the_second_try(tmp_path):
    db.init_db(f"sqlite:///{tmp_path}/k.db")
    with db.session() as s:
        t = db.Thesis(ticker="XYZ", driver="d", mechanism="m", direction="long", probability=.6, expected_move_pct=9, horizon_days=5, tier="small", status="killed")
        s.add(t)
        s.flush()
        tid = t.id
    assert execution.propose_for_thesis(tid) == []


def test_an_old_history_goes_unless_somebody_still_asks_for_it(monkeypatch):
    now = time.time()
    monkeypatch.setattr(ledger, "_hist_cache", {f"T{i}": (now - 3 * 86400, ((str(i), 1, 1, 1, 1),)) for i in range(301)})
    monkeypatch.setattr(ledger, "_hist_used", {"T7": now - 3600})                   # held, and Yahoo no longer knows it
    monkeypatch.setattr(ledger, "_fetch_history", lambda s: (("2026-12-23", 1, 1, 1, 1),))
    ledger.history("NEW")
    assert set(ledger._hist_cache) == {"NEW", "T7"}
