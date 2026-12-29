"""From the approved order to the closed trade: what may go wrong in between."""
import datetime as dt

import pytest
from test_pipeline import _state, _thesis, _watch, world  # noqa: F401  (world is the fixture)

from tradebot import armed, brain, db, execution, hedge, main, market, simbroker


def _one(symbol="XYZ"):
    with db.session() as s:
        return s.scalars(db.select(db.Proposal).where(db.Proposal.symbol == symbol)).one()


def _open(symbol="XYZ", **meta):
    execution.propose_for_thesis(_thesis(symbol, **meta))
    execution.execute_approved()
    execution.sync_fills()
    assert _one(symbol).state == "filled"


def test_one_order_that_cannot_fill_does_not_lock_out_the_others(world, monkeypatch):
    _, prices = world
    prices["ABC"] = 50.0
    for tk in ("XYZ", "ABC"):
        execution.propose_for_thesis(_thesis(tk))
    monkeypatch.setattr(simbroker, "_terms", lambda s: (prices[s], 0.0) if s == "XYZ" else None)
    assert execution.execute_approved() == 2
    monkeypatch.setattr(simbroker, "_terms", lambda s: (prices[s], 0.0))         # ABC fills while the fills are being booked
    execution.sync_fills()
    assert _one("XYZ").state == _one("ABC").state == "filled"


def test_the_limits_count_what_was_bought_a_moment_ago(world, monkeypatch):
    _, prices = world
    real = execution.load_yaml
    from tradebot import risk
    monkeypatch.setattr(risk, "load_yaml", lambda n: real(n) | ({"max_open_positions": 2} if n == "risk.yaml" else {}))
    for tk in ("AAA", "BBB", "CCC"):
        prices[tk] = 100.0
        execution.propose_for_thesis(_thesis(tk))
    assert execution.execute_approved() == 2
    assert sorted(_state(tk)[0][0] for tk in ("AAA", "BBB", "CCC")) == ["canceled", "submitted", "submitted"]


def test_no_new_trades_after_a_bad_day(world):
    execution.propose_for_thesis(_thesis("XYZ"))
    br = simbroker.SimBroker()
    br.account()
    with db.session() as s:
        db.kv_set(s, "sim_last_equity", "10500")
    assert execution.execute_approved() == 0 and "daily loss" in _state("XYZ")[0][1]


def test_a_gap_up_buys_fewer_shares(world):
    _, prices = world
    execution.propose_for_thesis(_thesis("XYZ", direction="short"))
    before = _one()
    prices["XYZ"] = 180.0
    execution.execute_approved()
    execution.sync_fills()
    p = _one()
    assert p.qty == pytest.approx(before.qty / 1.8, rel=1e-3) and p.qty * (p.stop_price - p.fill_price) == pytest.approx(p.risk_usd, rel=2e-3)


def test_a_case_of_a_tested_rule_is_not_halved_by_the_index(world, monkeypatch):
    from tradebot import risk
    monkeypatch.setattr(risk, "regime_multiplier", lambda *a, **k: (0.5, "index above its average: size cut"))
    _, prices = world
    size = {}
    for tk, extra in (("AAA", {}), ("BBB", {"rule": "hk_unlock"}), ("CCC", {"rule": "a hunch"})):
        prices[tk] = 100.0
        execution.propose_for_thesis(_thesis(tk, direction="short", source="claude_code", **extra))
        size[tk] = _one(tk).qty
    assert size["AAA"] == size["CCC"] == pytest.approx(size["BBB"] / 2, rel=1e-2)


def test_an_idea_dropped_overnight_is_not_bought(world):
    tid = _thesis("XYZ")
    execution.propose_for_thesis(tid)
    with db.session() as s:
        s.get(db.Thesis, tid).status = "killed"
    assert execution.execute_approved() == 0 and _state("XYZ") == [("canceled", "its idea was dropped meanwhile")]


def test_an_order_that_was_sent_is_never_dropped(world):
    tid = _thesis("XYZ")
    execution.propose_for_thesis(tid)
    p = _one()
    simbroker.SimBroker().submit_bracket("XYZ", "buy", p.qty, None, None, p.client_order_id)       # and then the program was stopped
    with db.session() as s:
        s.get(db.Thesis, tid).status = "killed"
    execution.execute_approved()
    execution.sync_fills()
    assert _one().state == "filled"


def test_five_sessions_are_five_sessions_in_a_holiday_week(world, monkeypatch):
    monkeypatch.setattr(execution, "utcnow", lambda: dt.datetime(2026, 12, 23, 14, 31))
    monkeypatch.setattr(db, "utcnow", lambda: dt.datetime(2026, 12, 23, 14, 31))
    execution.propose_for_thesis(_thesis("XYZ", time_stop_days=5))
    with db.session() as s:
        s.scalars(db.select(db.Proposal)).one().created_at = dt.datetime(2026, 12, 23, 14, 30)
    execution.execute_approved()
    execution.sync_fills()
    assert _one().hold_until == dt.datetime(2026, 12, 31, 14, 30)                # the 25th does not count, and it leaves with the opening bell
    assert execution._hold_until("XYZ", dt.datetime(2026, 10, 30, 13, 40), 5) == dt.datetime(2026, 11, 6, 14, 30)       # the clocks change in between
    assert execution._hold_until("XYZ", dt.datetime(2026, 12, 7, 17, 5), 5) == dt.datetime(2026, 12, 14, 17, 5)
    assert market.sessions_later(dt.date(2026, 11, 30), 5) == dt.date(2026, 12, 7) and market.sessions_later(dt.date(2026, 4, 2), 1) == dt.date(2026, 4, 6)
    assert market.sessions_later(dt.date(2026, 12, 24), 1, us=False) == dt.date(2026, 12, 25)


def test_flatten_closes_what_it_can_and_books_it(world, monkeypatch):
    _, prices = world
    prices["DEAD"] = 100.0
    _open("XYZ"), _open("DEAD")
    prices["XYZ"] = 90.0
    del prices["DEAD"]
    out = execution.halt(True)
    assert "Closed 1: XYZ" in out and "NOT closed: DEAD" in out
    p = _one()
    assert p.state == "closed" and p.exit_reason == "flattened" and p.pnl_usd < 0 and _one("DEAD").state == "filled"


def test_halt_stops_the_pass_that_is_running_and_the_hedge(world, monkeypatch):
    _, prices = world
    for tk in ("AAA", "BBB"):
        prices[tk] = 100.0
        execution.propose_for_thesis(_thesis(tk))
    real = simbroker.SimBroker.submit_bracket

    def submit(self, *a, **k):
        execution.halt()
        return real(self, *a, **k)
    monkeypatch.setattr(simbroker.SimBroker, "submit_bracket", submit)
    assert execution.execute_approved() == 1
    monkeypatch.setattr(hedge, "exposure", lambda positions: 1 / 0)
    assert hedge.rebalance() == 0.0


def test_an_order_waits_for_prices_until_its_market_opens(world, monkeypatch):
    tid = _thesis("XYZ")
    ok = {"prices": False}
    real = execution._propose
    monkeypatch.setattr(execution, "_propose", lambda t: real(t) if ok["prices"] else 1 / 0)
    monkeypatch.setattr(simbroker, "market_open", lambda *a, **k: False)
    assert execution.propose(tid) == []
    for _ in range(40):
        execution.retry_orders()
    ok["prices"] = True
    for _ in range(6):
        execution.retry_orders()
    assert _one().state == "approved"
    with db.session() as s:
        assert db.rules_todo(s) == {}


def test_a_thesis_without_an_order_gets_one_after_a_restart(world):
    execution.recover()
    looked, lost = _thesis("XYZ"), _thesis("XYZ")
    with db.session() as s:
        s.get(db.Thesis, looked).meta = {"order_checked": True}
    execution.recover()
    with db.session() as s:
        assert list(db.rules_todo(s)) == [str(lost)]


def test_a_trigger_moves_with_a_split(world, monkeypatch):
    _, prices = world
    armed.arm(_watch(), [brain.Trigger(kind="price", direction="long", op="close_below", level=80, description="buy the dip")])
    prices["XYZ"] = 25.0
    monkeypatch.setattr(market, "splits", lambda s: [(db.utcnow().date() + dt.timedelta(days=1), 4.0)])
    assert armed.check() == []
    prices["XYZ"] = 19.0
    assert len(armed.check()) == 1


def test_a_frozen_price_counts_as_no_price(world, monkeypatch):
    import time
    _open()
    br = simbroker.SimBroker()
    monkeypatch.setattr(simbroker, "_traded_at", {"XYZ": time.time() - 3 * 86400})
    assert br.lost() == {}
    monkeypatch.setattr(simbroker, "_traded_at", {"XYZ": time.time() - 15 * 86400})
    assert list(br.lost()) == ["XYZ"]


def test_a_reset_account_starts_a_new_day(world):
    _open()
    br = simbroker.SimBroker()
    br.account()
    br.reset(500000)
    a = br.account()
    assert a["equity"] == a["last_equity"] == "500000.0" or float(a["equity"]) == float(a["last_equity"]) == 500000
    assert _one().state == "closed"


def test_the_paused_desk_pays_for_no_trigger(world, monkeypatch):
    armed.arm(_watch(), [brain.Trigger(kind="event", direction="short", keywords=["xyz", "loan", "pulled"], description="loan pulled")])
    with db.session() as s:
        db.kv_set(s, "research_paused", "1")
        s.add(db.Item(source="sec/8-K", source_tier=1, external_id="n", title="XYZ loan pulled", text="xyz loan pulled", observed_at=db.utcnow() + dt.timedelta(minutes=1)))
    asked = []
    monkeypatch.setattr(armed, "_really_happened", lambda *a: asked.append(a) or armed.TriggerMatch(satisfied=False, reason=""))
    armed.check()
    assert not asked and main._paused()
    with db.session() as s:
        db.kv_set(s, "research_paused", "0")
    armed.check()
    assert asked


def test_dividends_reach_the_account_and_the_trade(world, monkeypatch):
    _, prices = world
    prices["SHT"] = 100.0
    _open("XYZ"), _open("SHT", direction="short")
    today = dt.datetime.now(simbroker.NY).date()
    with db.session() as s:
        for o in s.scalars(db.select(simbroker.SimOrder)):
            o.filled_at -= dt.timedelta(days=3)
    monkeypatch.setattr(market, "dividends", lambda s: [(today - dt.timedelta(days=20), 9.0), (today, 2.0)])

    class Noon(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return dt.datetime.combine(today, dt.time(13), tz)
    monkeypatch.setattr(simbroker.dt, "datetime", Noon)
    br = simbroker.SimBroker()
    with db.session() as s:
        db.kv_set(s, "sim_borrow_date", (today - dt.timedelta(days=1)).isoformat())
    a, b = _one("XYZ"), _one("SHT")
    assert br.book_dividends() == pytest.approx(2 * (a.qty - b.qty)) and br.book_dividends() == 0
    fee = br.charge_borrowing()                 # must not forget what the longs received
    assert br.close_position("XYZ")["borrowing"] == pytest.approx(-2 * a.qty) and br.close_position("SHT")["borrowing"] == pytest.approx(2 * b.qty + fee) and fee > 0


def test_what_leaves_at_the_open_makes_room_for_what_comes_in(world, monkeypatch):
    """The real config/risk.yaml: seven held, four of them due today, five ideas approved overnight that each fit. Two of the five were thrown away."""
    _, prices = world
    at = [dt.datetime(2026, 12, 7, 14, 30, 50)]
    for m in (execution, db, simbroker):
        monkeypatch.setattr(m, "utcnow", lambda: at[0])
    monkeypatch.setattr(simbroker, "session_start", lambda s, now=None: at[0].replace(hour=14, minute=30, second=0))
    monkeypatch.setattr(execution, "_made_this_session", lambda th: False)
    for n in ("adjust_splits", "charge_borrowing", "book_dividends"):
        monkeypatch.setattr(simbroker.SimBroker, n, lambda self: 0)
    monkeypatch.setattr(hedge, "rebalance", lambda: 0)
    held, new = [f"H{c}" for c in "ABCDEFG"], [f"N{c}" for c in "ABCDE"]
    for i, tk in enumerate(held):
        prices[tk] = 100.0
        execution.propose_for_thesis(_thesis(tk, time_stop_days=5 if i < 4 else 20))
    execution.execute_approved(), execution.sync_fills()
    at[0] = dt.datetime(2026, 12, 14, 2, 0)
    for tk in new:
        prices[tk] = 100.0
        execution.propose_for_thesis(_thesis(tk, time_stop_days=5))
    at[0] = dt.datetime(2026, 12, 14, 14, 30, 48)
    main.trade_cycle()
    assert [_state(t)[0][0] for t in new] == ["filled"] * 5 and [_state(t)[0][0] for t in held] == ["closed"] * 4 + ["filled"] * 3


def test_an_order_without_room_waits_half_an_hour(world, monkeypatch):
    monkeypatch.setattr(execution, "_no_room", lambda br, p, th, waits: "max open positions")
    execution.propose_for_thesis(_thesis("XYZ"))
    opened = db.utcnow() - dt.timedelta(minutes=10)
    monkeypatch.setattr(simbroker, "session_start", lambda s, now=None: opened)
    assert execution.execute_approved() == 0 and _one().state == "approved"
    opened -= dt.timedelta(minutes=25)
    assert execution.execute_approved() == 0 and _one().state == "canceled"


def test_a_second_try_does_not_shrink_the_order_again(world, monkeypatch):
    _, prices = world
    execution.propose_for_thesis(_thesis("XYZ", direction="short"))
    money = _one().notional
    prices["XYZ"] = 180.0
    real = simbroker.SimBroker.submit_bracket
    monkeypatch.setattr(simbroker.SimBroker, "submit_bracket", lambda *a, **k: 1 / 0)
    for _ in range(3):
        execution.execute_approved()
    monkeypatch.setattr(simbroker.SimBroker, "submit_bracket", real)
    execution.execute_approved()
    assert _one().qty * 180 == pytest.approx(money, rel=.01)


def test_a_reset_closes_the_trades_in_the_ledger_too(world):
    from tradebot import ledger, recorder
    tid = _thesis("XYZ")
    recorder.on_thesis(tid)
    execution.propose_for_thesis(tid)
    execution.execute_approved(), execution.sync_fills()
    assert [t["status"] for t in ledger.load("trades")] == ["open"]
    simbroker.SimBroker().reset(10000)
    assert [t["status"] for t in ledger.load("trades")] == ["closed"]


def test_an_idea_made_during_the_session_keeps_waiting_for_its_own_open(world, monkeypatch):
    tid = _thesis("XYZ", enter="next_open")
    real, ok = execution._propose, [False]
    monkeypatch.setattr(execution, "_propose", lambda t: real(t) if ok[0] else 1 / 0)
    assert execution.propose(tid) == []
    for _ in range(20):                     # prices are away for more than three hours of this session
        execution.retry_orders()
    start = db.utcnow() + dt.timedelta(seconds=30)                 # the next day has opened, and they are back
    monkeypatch.setattr(simbroker, "session_start", lambda s, now=None: start)
    ok[0] = True
    execution.retry_orders()                # one more try before it is dropped
    assert _one().state == "approved"


def test_a_stop_and_flatten_at_once_book_a_trade_once(world, monkeypatch):
    import threading
    _open("XYZ")
    told = []
    monkeypatch.setattr("tradebot.telegram.send_later", lambda text, **k: told.append(text))
    p, br = _one(), simbroker.SimBroker()
    before = float(br.account()["equity"])
    ts = [threading.Thread(target=execution._close, args=(br, p, why, 100.0)) for why in ("stop", "flattened", "time_stop")]
    [t.start() for t in ts], [t.join() for t in ts]
    assert len(told) == 1 and float(br.account()["equity"]) == pytest.approx(before, abs=2) and br.positions() == []


def test_nothing_fills_and_nothing_waits_after_flatten(world, monkeypatch):
    execution.propose_for_thesis(_thesis("XYZ"))
    real = simbroker._terms
    monkeypatch.setattr(simbroker, "_terms", lambda s: None)            # sent, but its first trade of the day has not come
    execution.execute_approved()
    execution.halt()
    monkeypatch.setattr(simbroker, "_terms", real)
    execution.sync_fills()
    assert _one().state == "submitted" and simbroker.SimBroker().positions() == []
    execution.halt(True)
    execution.sync_fills()
    assert _one().state == "canceled"


def test_a_trigger_of_a_closed_idea_does_not_trade(world):
    _, prices = world
    for status in ("killed", "closed", "open"):
        tid = _watch()
        with db.session() as s:
            s.query(armed.ArmedOrder).delete()
        armed.arm(tid, [brain.Trigger(kind="price", direction="short", op="close_below", level=80, description="breaks down")])
        with db.session() as s:
            s.get(db.Thesis, tid).status = status
        prices["XYZ"] = 79.0
        assert len(armed.check()) == (status == "open")


def test_a_fired_trigger_leaves_on_record_what_opus_said(world, monkeypatch):
    """The ninth test counts "watch" shorts. Without this it lost those that had fallen far enough to fire."""
    import json
    from tradebot import feed
    _, prices = world
    armed.arm(_watch(origin="claude_code_session"), [brain.Trigger(kind="price", direction="long", op="close_below", level=80, description="buy the dip")])
    prices["XYZ"] = 79.0
    armed.check()
    t = json.loads(feed.bundle()["theses.json"])[0]
    assert t["tier"] == "small" and t["direction"] == "long" and t["opened_as"] == ["watch", "short"]


def test_a_trigger_trades_although_telegram_is_down(world, monkeypatch):
    from tradebot import telegram
    _, prices = world
    armed.arm(_watch(origin="claude_code_session"), [brain.Trigger(kind="price", direction="long", op="close_below", level=80, description="buy the dip")])
    monkeypatch.setattr(telegram, "send", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(telegram, "send_later", lambda *a, **k: None)
    prices["XYZ"] = 79.0
    armed.check()
    assert _one().state == "approved"


def test_the_hedge_gets_the_dividend_of_what_it_held_that_morning(world, monkeypatch):
    today = dt.datetime.now(simbroker.NY).date()
    midnight = dt.datetime.combine(today, dt.time(0), simbroker.NY).astimezone(dt.UTC).replace(tzinfo=None)
    with db.session() as s:
        s.add(simbroker.SimPosition(symbol="VOO", qty=-7.0, avg_price=500))
        s.add(simbroker.SimPosition(symbol="NEW", qty=5.0, avg_price=10))
        for i, (tk, side, q, h) in enumerate((("VOO", "sell", 4, -30), ("VOO", "sell", 3, 15), ("NEW", "buy", 9, -90), ("NEW", "sell", 9, -80), ("NEW", "buy", 5, 15))):
            s.add(simbroker.SimOrder(client_order_id=f"o{i}", symbol=tk, side=side, qty=q, status="filled", filled_at=midnight + dt.timedelta(hours=h)))
    monkeypatch.setattr(market, "dividends", lambda s: [(today, 2.0)])

    class Noon(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return dt.datetime.combine(today, dt.time(15, 30), tz)
    monkeypatch.setattr(simbroker.dt, "datetime", Noon)
    assert simbroker.SimBroker().book_dividends() == pytest.approx(-8.0)            # four short that morning; the other was bought today


@pytest.fixture
def noon(world, monkeypatch):
    """One in the afternoon in New York. `noon(day)`: midnight of that day there or elsewhere, as naive UTC."""
    today = dt.datetime.now(simbroker.NY).date()

    class Noon(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return dt.datetime.combine(today, dt.time(13), simbroker.NY).astimezone(tz)
    monkeypatch.setattr(simbroker.dt, "datetime", Noon)
    midnight = lambda zone="America/New_York": dt.datetime.combine(today, dt.time(0), simbroker.ZoneInfo(zone)).astimezone(dt.UTC).replace(tzinfo=None)
    monkeypatch.setattr(market, "dividends", lambda s: [(today, 3.0)])
    return midnight


def test_a_short_closed_at_the_bell_pays_that_mornings_dividend(world, noon):
    _open("XYZ", direction="short")
    p, br = _one(), simbroker.SimBroker()
    execution._close(br, p, "time_stop", 100.0)
    before = _one().pnl_usd
    with db.session() as s:
        o = sorted(s.scalars(db.select(simbroker.SimOrder)), key=lambda x: x.client_order_id.startswith("close-"))
        o[0].filled_at, o[1].filled_at = noon() - dt.timedelta(days=5), noon() + dt.timedelta(hours=9.5)
        row = s.get(db.Proposal, p.id)
        row.filled_at, row.closed_at = o[0].filled_at, o[1].filled_at
    assert br.book_dividends() == pytest.approx(-3 * p.qty) and _one().pnl_usd == pytest.approx(before - 3 * p.qty)
    with db.session() as s:
        assert db.kv_get(s, "sim_borrow_paid", "{}") == "{}"          # or the next trade in the stock would pay it again


def test_an_australian_stock_bought_on_its_ex_day_gets_no_dividend(world, noon):
    with db.session() as s:
        s.add(simbroker.SimPosition(symbol="BHP.AX", qty=10.0, avg_price=40))
        s.add(simbroker.SimOrder(client_order_id="o", symbol="BHP.AX", side="buy", qty=10, status="filled", filled_at=noon("Australia/Sydney") + dt.timedelta(hours=10)))
    assert simbroker.SimBroker().book_dividends() == 0


def test_the_account_before_a_reset_gets_no_dividends(world, noon):
    _open("XYZ")
    br = simbroker.SimBroker()
    with db.session() as s:
        s.scalars(db.select(simbroker.SimOrder)).one().filled_at = noon() + dt.timedelta(hours=10)
    br.reset(10000)
    assert br.book_dividends() == 0 and float(br.account()["equity"]) == 10000


def test_flatten_books_the_order_that_was_filled_a_moment_ago(world):
    execution.propose_for_thesis(_thesis("XYZ"))
    execution.execute_approved()                # bought; the pass has not booked the fill yet
    assert _one().state == "submitted"
    assert "Closed 1: XYZ" in execution.halt(True)
    p = _one()
    assert p.state == "closed" and p.exit_reason == "flattened" and p.exit_price == pytest.approx(100, rel=.02) and p.pnl_usd < 0


def test_two_passes_at_once_do_not_close_a_trade_that_is_open(world, monkeypatch):
    """One pass has looked at the holdings, then the other buys and books: the first must not take the new trade for one that is gone."""
    import threading
    execution.propose_for_thesis(_thesis("XYZ"))
    real, looked = simbroker.SimBroker.symbols, []

    def symbols(self):
        out = real(self)
        if not looked:
            looked.append(threading.Thread(target=lambda: (execution.execute_approved(), execution.sync_fills())))
            looked[0].start()
            looked[0].join(1)
        return out
    monkeypatch.setattr(simbroker.SimBroker, "symbols", symbols)
    execution.sync_fills()
    looked[0].join()
    assert _one().state == "filled"


def test_flatten_during_a_hedge_leaves_nothing_behind(world, monkeypatch):
    import threading
    _, prices = world
    prices["VOO"] = 500.0
    for tk in ("AAA", "BBB", "CCC"):
        prices[tk] = 100.0
        _open(tk, source="readers")
    hedge.rebalance()
    prices["AAA"] = 50.0
    execution.manage_exits()                    # one stop: the hedge is to shrink by a third
    real, ts = hedge.exposure, []

    def exposure(positions):
        out = real(positions)
        ts.append(threading.Thread(target=execution.halt, args=(True,)))
        ts[0].start()
        ts[0].join(1)
        return out
    monkeypatch.setattr(hedge, "exposure", exposure)
    hedge.rebalance()
    ts[0].join()
    assert simbroker.SimBroker().positions() == []


def test_a_split_is_applied_once_when_two_threads_look(world, monkeypatch):
    import threading
    import time
    _, prices = world
    _open("XYZ")
    qty, today = _one().qty, dt.datetime.now(simbroker.NY).date()
    with db.session() as s:
        db.kv_set(s, "sim_splits", '{"XYZ": {"day": "2026-01-01", "px": 100.0, "split": "2026-01-01"}}')
    prices["XYZ"] = 25.0
    monkeypatch.setattr(simbroker, "tradable_now", lambda s: True)
    monkeypatch.setattr(market, "splits", lambda s: time.sleep(.2) or [(today, 4.0)])
    ts = [threading.Thread(target=simbroker.SimBroker().adjust_splits) for _ in range(2)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert _one().qty == pytest.approx(4 * qty)


def test_an_order_cancelled_by_a_reset_is_not_bought(world, monkeypatch):
    execution.propose_for_thesis(_thesis("XYZ"))
    monkeypatch.setattr(execution, "_no_room", lambda br, p, th, waits: br.reset(10000))          # /resetpaper while the pass is running
    assert execution.execute_approved() == 0 and simbroker.SimBroker().positions() == [] and _one().state == "canceled"


def test_an_order_made_late_is_bought_at_once_and_not_a_day_later(world, monkeypatch):
    execution.propose_for_thesis(_thesis("XYZ", enter="next_open"))            # the idea is from last night, its order from six minutes after the bell
    with db.session() as s:
        s.scalars(db.select(db.Thesis)).one().opened_at -= dt.timedelta(hours=9)
    assert execution.execute_approved() == 1
    prices = world[1]
    prices["ABC"] = 50.0
    execution.propose_for_thesis(_thesis("ABC", enter="next_open"))            # this one is from the session itself
    assert execution.execute_approved() == 0


def test_an_order_waits_for_its_worst_price(world, monkeypatch):
    _, prices = world
    prices["ABC"] = 100.0
    execution.propose_for_thesis(_thesis("XYZ", entry_limit=102))
    execution.propose_for_thesis(_thesis("ABC", direction="short", entry_limit=98))
    prices["XYZ"], prices["ABC"] = 103.0, 97.0
    assert execution.execute_approved() == 0 and _one("XYZ").state == _one("ABC").state == "approved"
    prices["XYZ"], prices["ABC"] = 101.5, 98.5
    assert execution.execute_approved() == 2


def test_the_worst_price_is_in_the_stocks_own_currency(world, monkeypatch):
    _, prices = world
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: .0125 if s == "TBLD.L" else 1.0)     # pence
    prices["TBLD.L"] = 12.0 * .0125
    execution.propose_for_thesis(_thesis("TBLD.L", entry_limit=13))
    prices["TBLD.L"] = 13.5 * .0125
    assert execution.execute_approved() == 0
    prices["TBLD.L"] = 12.5 * .0125
    assert execution.execute_approved() == 1


def test_trades_from_cards_leave_room_for_the_tested_readers(world, monkeypatch):
    """The whole way with real orders. Found missing by an independent review: without the limit nothing failed."""
    _, prices = world
    prices |= {f"C{i}": 100.0 for i in range(9)} | {f"R{i}": 100.0 for i in range(9)}
    real = execution.load_yaml
    monkeypatch.setattr(execution, "load_yaml", lambda n: real(n) | ({"cards": {"max_share_pct": 15, "leave_free_pct": 25}} if n == "flow.yaml" else {}))
    go = lambda tk, src: bool(execution.propose_for_thesis(_thesis(tk, source=src)))
    size = lambda tk: _one(tk).notional / 10_000
    assert go("C0", "cards")
    n = int(.15 / size("C0"))                                          # so many fit into their share
    assert 1 <= n < 8 and [go(f"C{i}", "cards") for i in range(1, 9)] == [i < n for i in range(1, 9)]
    assert go("R0", "readers")                                         # they never stop a tested trade
    execution.execute_approved()
    execution.sync_fills()
    assert _one("C0").state == _one("R0").state == "filled"
    br = simbroker.SimBroker()
    held = br.positions()
    full = sum(abs(float(x["market_value"])) for x in held) / 100      # % of the account
    assert full > 15
    monkeypatch.setattr(execution, "load_yaml", lambda n: real(n) | ({"cards": {"max_share_pct": 99, "leave_free_pct": 85 - full - 3}} if n == "flow.yaml" else {}))
    assert execution._card_limit(_get(_one("C0").thesis_id), 0, 10_000, held) == []         # what is held counts once, not again as an order


def _get(tid):
    with db.session() as s:
        return s.get(db.Thesis, tid)


def test_at_the_open_the_tested_trades_go_first_and_the_card_is_checked_again(world, monkeypatch):
    _, prices = world
    prices |= {"CARD": 100.0, "TEST": 100.0}
    from tradebot import risk
    real = execution.load_yaml
    for tk, src in (("CARD", "cards"), ("TEST", "readers")):           # the card's order is the older one
        assert execution.propose_for_thesis(_thesis(tk, source=src))
    monkeypatch.setattr(risk, "load_yaml", lambda n: real(n) | ({"max_open_positions": 1} if n == "risk.yaml" else {}))
    execution.execute_approved()
    assert _state("TEST")[0][0] == "submitted" and _state("CARD")[0][0] == "canceled"


def test_a_card_that_no_longer_fits_at_the_open_is_dropped(world, monkeypatch):
    _, prices = world
    prices["CARD"] = 100.0
    assert execution.propose_for_thesis(_thesis("CARD", source="cards"))
    real = execution.load_yaml
    monkeypatch.setattr(execution, "load_yaml", lambda n: real(n) | ({"cards": {"max_share_pct": 1}} if n == "flow.yaml" else {}))
    execution.execute_approved()
    assert _state("CARD")[0][0] == "canceled" and "their share" in _state("CARD")[0][1]


def test_a_trade_for_a_fixed_day_ends_on_it_however_late_it_was_filled(world, monkeypatch):
    clock = {"now": dt.datetime(2026, 12, 29, 14, 31)}
    monkeypatch.setattr(execution, "utcnow", lambda: clock["now"])
    monkeypatch.setattr(db, "utcnow", lambda: clock["now"])
    execution.propose_for_thesis(_thesis("XYZ", time_stop_days=5, out="2027-01-05"))
    with db.session() as s:
        s.scalars(db.select(db.Proposal)).one().created_at = dt.datetime(2026, 12, 28, 14, 30)
    execution.execute_approved()
    execution.sync_fills()
    assert _one().hold_until == dt.datetime(2027, 1, 5, 14, 30)                  # five sessions from this fill would be the 6th
    assert execution._opening("2027-01-14", "1234.HK") == dt.datetime(2027, 1, 14, 1, 30)
    with db.session() as s:
        th = s.scalars(db.select(db.Thesis)).one()
        assert execution._day_is_near(th) is None
        clock["now"] = dt.datetime(2027, 1, 5, 14, 31)
        assert "too late" in execution._day_is_near(th)


def test_an_opinion_must_be_worth_its_costs(world, monkeypatch):
    th = db.Thesis(ticker="1234.HK", direction="long", tier="small", probability=.56, expected_move_pct=9, meta={"source": "readers"})
    monkeypatch.setattr(simbroker, "_slippage", lambda s: .002)
    said = execution._not_worth_its_costs(th, "readers", 124.0, 1.24)
    assert len(said) == 1 and "4.3% of $124" in said[0]
    said = execution._not_worth_its_costs(th, "cards", 124.0, 1.24)
    assert len(said) == 1 and "4.3% of $124" in said[0] and "good for 3.1%" in said[0]
    assert execution._not_worth_its_costs(th, "cards", 1500.0, 1.24) == []                   # large enough
    th.expected_move_pct = -9                                                                # a short written with its sign
    assert execution._not_worth_its_costs(th, "cards", 1500.0, 1.24) == []
    th.expected_move_pct = 3
    assert execution._not_worth_its_costs(th, "cards", 1500.0, 1.24) and execution._not_worth_its_costs(th, "readers", 1500.0, 1.24) == []         # the readers' live test keeps its terms
    th.expected_move_pct = 9
    assert execution._not_worth_its_costs(th, "hk_unlock", 124.0, 1.24) == []                # a tested rule decides for itself
    th.ticker = "XYZ"
    assert execution._not_worth_its_costs(th, "readers", 124.0, 20.0) == []                  # New York is cheap
    th.meta, th.probability = {"armed_fired": "x"}, .4
    assert execution._not_worth_its_costs(th, "opus", 124.0, 20.0) == []
    th.ticker = "1234.HK"
    assert "4.3%" in execution._not_worth_its_costs(th, "opus", 124.0, 1.24)[0]


def test_a_readers_short_in_a_cheap_share_is_half_as_large_and_not_sent_once_the_loan_is_dear(world, monkeypatch):
    from tradebot import borrow, readers
    _, prices = world
    lent = {"AAA": (1.5, 3_700_000), "BBB": (1.5, 3_700_000), "BIG": (1.5, 3_700_000)}
    monkeypatch.setattr(borrow, "table", lambda *a, **k: lent)
    qty = {}
    for tk, info in (("AAA", dict(price_usd=4.18, dv=2.5e7)), ("BBB", dict(price_usd=4.18, dv=2.5e7)), ("BIG", dict(price_usd=100.0, dv=9e7))):
        prices[tk] = 100.0
        execution.propose_for_thesis(_thesis(tk, direction="short", source="readers", swing=5.0, **readers.terms("short", info, {"stop_atr_mult": 3.5, "risk_multiplier": 1.0})))
        qty[tk] = _one(tk).qty
    assert qty["AAA"] == qty["BBB"] == pytest.approx(qty["BIG"] / 2, rel=1e-2)
    lent["BBB"] = (45.0, 200_000)
    assert execution.execute_approved() == 2 and _one("BBB").state != "submitted" and "borrowing costs 45%" in _one("BBB").note


def test_cheap_shorts_of_the_readers_do_not_wait_behind_the_buys(world, monkeypatch):
    from tradebot import borrow
    _, prices = world
    monkeypatch.setattr(borrow, "table", lambda *a, **k: {})
    risk = execution.load_yaml("risk.yaml") | {"max_reader_untested": 2, "max_reader_thin_shorts": 1, "max_theme_positions": 9}
    monkeypatch.setattr(execution, "load_yaml", lambda f, _was=execution.load_yaml: risk if f == "risk.yaml" else _was(f))
    got = {}
    for tk, way, more in (("LA", "long", {}), ("LB", "long", {}), ("LC", "long", {}), ("SC", "short", {"swing": 2.0}), ("TA", "short", {"swing": 9.0, "thin_short": True}),
                          ("TB", "short", {"swing": 9.0, "thin_short": True}), ("WA", "short", {"swing": 9.0})):
        prices[tk] = 100.0
        got[tk] = bool(execution.propose_for_thesis(_thesis(tk, direction=way, source="readers", **({"swing": 5.0} | more))))
    assert got == {"LA": True, "LB": True, "LC": False, "SC": False, "TA": True, "TB": False, "WA": True}


def test_the_tested_shorts_of_the_readers_are_not_halved_because_the_index_rises(world, monkeypatch):
    from tradebot import borrow, risk
    _, prices = world
    monkeypatch.setattr(borrow, "table", lambda *a, **k: {})
    monkeypatch.setattr(risk, "regime_multiplier", lambda way, bars, cfg=None: (.5, "index above") if way == "short" else (1.0, ""))
    qty = {}
    for tk, src, meta in (("WILD", "readers", {"swing": 5.0}), ("THIN", "readers", {"swing": 2.0, "thin_short": True}), ("CALM", "readers", {"swing": 2.0}), ("CARD", "cards", {"swing": 5.0})):
        prices[tk] = 100.0
        execution.propose_for_thesis(_thesis(tk, direction="short", source=src, exits={"stop_atr_mult": 3.5}, **meta))
        qty[tk] = _one(tk).qty
    assert qty["WILD"] == qty["THIN"] == pytest.approx(2 * qty["CALM"], rel=1e-2) and qty["CARD"] < qty["WILD"]
