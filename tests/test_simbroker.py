import pytest

from tradebot import db, simbroker


@pytest.fixture
def sim(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config").mkdir()
    db.init_db(f"sqlite:///{tmp_path}/sim.db")
    prices = {"XYZ": 100.0, "SPY": 500.0}
    monkeypatch.setattr(simbroker, "quote", lambda s: prices[s])
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.0)
    monkeypatch.setattr(simbroker, "market_open", lambda s=None, now=None: True)
    b = simbroker.SimBroker()
    b.reset(10000)
    return b, prices


def test_wild_stocks_cost_more_to_trade():
    calm, wild, mad = ([100 * (1 + x) ** (i % 2) for i in range(80)] for x in (.005, .1, .6))
    assert simbroker._spread(calm) == .0005 and simbroker._spread(wild) == pytest.approx(.0048, abs=.0003) and simbroker._spread(mad) == .01
    assert simbroker._spread([5.0]) == .0005


def test_buy_sell_cash_commission_and_pnl(sim):
    b, prices = sim
    o = b.submit_bracket("XYZ", "buy", 10, None, None, "c1")
    assert o["status"] == "filled" and o["filled_avg_price"] == pytest.approx(100.05)
    assert float(b.account()["cash"]) == pytest.approx(10000 - 1000.5 - .38)                       # 35 cents for the broker, 0.3 cents a share for the exchange
    prices["XYZ"] = 110.0
    pos = b.positions()[0]
    assert float(pos["qty"]) == 10 and float(pos["unrealized_pl"]) == pytest.approx(99.5)
    b.close_position("XYZ")
    assert b.positions() == []
    assert float(b.account()["equity"]) == pytest.approx(10000 - 1000.5 - .38 + 1099.45 - .38)


def test_the_state_takes_its_share_where_it_does(sim, monkeypatch):
    b, prices = sim
    fees = {}
    for i, (sym, side) in enumerate((("XYZ", "sell"), ("L", "buy"), ("2451.TW", "sell"), ("2451.TW", "buy"), ("ABC.L", "buy"), ("ABC.L", "sell"))):
        prices[sym] = 100.0
        monkeypatch.setattr(simbroker, "tradable_now", lambda s: True)
        b.submit_bracket(sym, side, 10, None, None, f"t{i}")
        fees[sym, side] = b.order_by_client_id(f"t{i}")["commission"]
    assert (fees["XYZ", "sell"], fees["2451.TW", "buy"], fees["ABC.L", "sell"]) == (pytest.approx(.38), pytest.approx(2.42), pytest.approx(1.28))
    assert fees["L", "buy"] == fees["XYZ", "sell"]
    assert fees["2451.TW", "sell"] == pytest.approx(2.42 + 3, abs=.01) and fees["ABC.L", "buy"] == pytest.approx(1.28 + 5, abs=.01)


def test_a_small_trade_pays_the_least_amount_twice(monkeypatch):
    monkeypatch.setattr(simbroker, "_slippage", lambda s: .001)
    assert simbroker.fee("XYZ", 1000, 20) == pytest.approx(3.5 + 3) and simbroker.fee("XYZ", 3, 5) == pytest.approx(.15 + .009) and simbroker.fee("BTC-USD", .01, 90000) == 1
    assert simbroker.fee("1234.HK", 100, 1.24) == 2.3 and simbroker.fee("1234.HK", 1e4, 10) == pytest.approx(60) and simbroker.fee("X.SR", 10, 10) == simbroker.fee("X.TA", 10, 10) == 2
    monkeypatch.setattr(simbroker, "_slippage", lambda s: .001)
    assert {simbroker.round_trip(s, 124, 50) for s in ("XYZ", "DE", "V", "L", "IR", "TW", "T", "HK")} == {simbroker.round_trip("XYZ", 124, 50)}          # Deere is no share in Frankfurt
    assert simbroker.round_trip("1234.HK", 124, 1.24) == pytest.approx(4.6 / 124 + .002 + .002) and simbroker.round_trip("XYZ", 0, 5) == 0
    assert all(s in simbroker.EXCHANGES for s in simbroker.FEES)


def test_short_and_idempotent_orders(sim):
    b, prices = sim
    b.submit_bracket("XYZ", "sell", 5, None, None, "s1")
    b.submit_bracket("XYZ", "sell", 5, None, None, "s1")   # same client id: no double fill
    assert float(b.positions()[0]["qty"]) == -5
    prices["XYZ"] = 90.0
    assert float(b.positions()[0]["unrealized_pl"]) > 0


def test_closed_market_queues_then_fills(sim, monkeypatch):
    b, _ = sim
    monkeypatch.setattr(simbroker, "market_open", lambda s=None, now=None: False)
    assert b.submit_bracket("XYZ", "buy", 1, None, None, "q1")["status"] == "new"
    monkeypatch.setattr(simbroker, "market_open", lambda s=None, now=None: True)
    assert b.order_by_client_id("q1")["status"] == "filled"


def test_full_flow_propose_approve_fill_exit(sim, monkeypatch):
    b, prices = sim
    from tradebot import execution, risk
    monkeypatch.setattr("tradebot.telegram.send", lambda *a, **k: None)
    monkeypatch.setattr(b, "daily_bars", lambda s, limit=120: [dict(h=101, l=99, c=100) for _ in range(30)])
    monkeypatch.setattr(execution, "get_broker", lambda: b)
    import yaml, pathlib
    pathlib.Path("config/risk.yaml").write_text(yaml.safe_dump({
        "max_risk_per_trade_pct": 0.5, "tier_risk_multiplier": {"small": 0.5, "standard": 1.0, "big": 1.5},
        "max_position_pct": 8, "max_gross_exposure_pct": 120, "max_open_positions": 20, "daily_loss_halt_pct": 3,
        "dry_powder_pct": 15, "hedge_on_tiers": [], "allowed_symbols_regex": "^[A-Z]{1,5}$"}))
    pathlib.Path("config/strategy.yaml").write_text(yaml.safe_dump({
        "stop_atr_mult": 1.5, "breakeven_at_r": 0.75, "trail_activate_r": 1.0, "trail_atr_mult": 1.0,
        "target_r_min": 3.0, "default_time_stop_days": 10}))
    with db.session() as s:
        th = db.Thesis(ticker="XYZ", driver="d", mechanism="m", direction="long", probability=0.6,
                       expected_move_pct=10, horizon_days=14, tier="standard", checks=[], summary="s")
        s.add(th)
        s.flush()
        tid = th.id
    ids = execution.propose_for_thesis(tid)
    assert len(ids) == 1
    with db.session() as s:
        assert s.get(db.Proposal, ids[0]).state == "approved"   # paper autotrade: approved without a human
    assert execution.execute_approved() == 1
    execution.sync_fills()
    with db.session() as s:
        p = s.get(db.Proposal, ids[0])
        assert p.state == "filled" and p.hold_until is not None
        stop = p.stop_price
    prices["XYZ"] = stop - 0.5          # price falls through the stop
    assert execution.manage_exits() == 1
    with db.session() as s:
        p = s.get(db.Proposal, ids[0])
        assert p.state == "closed" and p.exit_reason == "stop" and p.pnl_usd < 0
    assert b.positions() == []
    from tradebot import ledger
    trades = ledger.load("trades")
    assert len(trades) == 1 and trades[0]["managed_by"] == "bot" and trades[0]["status"] == "closed"
    assert trades[0]["exit_reason"] == "stop" and trades[0]["proposal_id"] == ids[0]


def test_no_fills_when_the_last_trade_is_old(sim, monkeypatch):
    import time
    b, _ = sim
    monkeypatch.setitem(simbroker._traded_at, "XYZ", time.time() - 20 * 3600)      # a holiday: open by the clock, last traded yesterday
    assert not b.clock("XYZ")["is_open"] and b.submit_bracket("XYZ", "buy", 1, None, None, "h1")["status"] == "new"
    monkeypatch.setitem(simbroker._traded_at, "XYZ", time.time() - 600)
    assert b.order_by_client_id("h1")["status"] == "filled"


def test_session_start_and_small_trade_commission(sim):
    import datetime as dt
    now = dt.datetime(2026, 12, 24, 1, 0, tzinfo=dt.UTC)
    assert simbroker.session_start("BHP.AX", now) == dt.datetime(2026, 12, 23, 23, 0) and simbroker.session_start("BTC-USD") is None
    b, prices = sim
    prices["PEN"] = 5.0
    b.submit_bracket("PEN", "buy", 10, None, None, "p1")
    assert float(b.account()["cash"]) == pytest.approx(10000 - 50.025 - .35 - .03)


def test_every_exchange_keeps_its_own_hours():
    import datetime as dt
    at = lambda h, m=0: dt.datetime(2026, 12, 22, h, m, tzinfo=dt.UTC)           # a Tuesday
    assert simbroker.market_open("PETRONET.NS", at(5)) and not simbroker.market_open("PETRONET.NS", at(15))
    assert simbroker.market_open("AVIO.MI", at(9)) and not simbroker.market_open("AVIO.MI", at(17))
    assert simbroker.market_open("7203.T", at(6, 15)) and simbroker.market_open("600745.SS", at(2)) and not simbroker.market_open("600745.SS", at(8))
    assert simbroker._exchange("ABC.V")[0] == "America/Toronto" and simbroker._exchange("DTE.DE")[0] == "Europe/Berlin"
    assert not simbroker.market_open("NVDA", at(9)) and simbroker.market_open("NVDA", at(15))


@pytest.fixture
def split(tmp_path, monkeypatch):
    """Short 100 WILD at $2 with a stop at $2.50, filled yesterday; a dictionary to change prices, splits and the clock with."""
    import datetime as dt
    from tradebot import ledger, market
    db.init_db(f"sqlite:///{tmp_path}/s.db")
    w = {"px": {"WILD": 2.0}, "open": True, "splits": [], "today": dt.datetime.now(simbroker.NY).date(), "ledger": []}
    monkeypatch.setattr(simbroker, "quote", lambda s: w["px"][s])
    monkeypatch.setattr(simbroker, "tradable_now", lambda s: w["open"])

    def listed(s):
        if w["splits"] is None:
            raise OSError("429")
        return w["splits"]
    monkeypatch.setattr(market, "splits", listed)
    monkeypatch.setattr(ledger, "load", lambda n: [{"id": "T1", "ticker": "WILD", "status": "open", "managed_by": "bot", "entry": 2.0, "stop": 2.5, "target": None}])
    monkeypatch.setattr(ledger, "update", lambda n, m, **f: w["ledger"].append(f))
    b = simbroker.SimBroker()
    b.reset(10000)
    b.submit_bracket("WILD", "sell", 100, None, None, "a")
    with db.session() as s:
        s.get(simbroker.SimOrder, "a").filled_at -= dt.timedelta(days=1)
        s.add(db.Proposal(symbol="WILD", side="sell", qty=100, entry_ref_price=2, notional=200, fill_price=2.0, stop_price=2.5, state="filled", client_order_id="a"))
    w["before"] = float(b.account()["equity"])
    return b, w


def proposal():
    with db.session() as s:
        p = s.scalars(db.select(db.Proposal)).one()
        return p.qty, p.fill_price, p.stop_price


def test_a_reverse_split_does_not_look_like_a_loss(split):
    b, w = split
    w["px"]["WILD"] = 20.0
    w["splits"] = [(w["today"], 0.1)]                                    # also on the very first look at a position that was there before
    assert b.adjust_splits() == [("WILD", 0.1)] and b.adjust_splits() == []        # once
    assert float(b.account()["equity"]) == pytest.approx(w["before"]) and b.clock("WILD")["is_open"]
    assert proposal() == pytest.approx((10, 20, 25)) and w["ledger"] == [{"entry": 20.0, "stop": 25.0}]
    w["px"]["WILD"] = 40.0                                               # a real doubling later the same day
    assert b.adjust_splits() == [] and not b.clock("WILD")["is_open"]    # waits for a split to be listed


def test_no_exit_while_a_jump_is_unexplained(split, monkeypatch):
    b, w = split
    assert b.adjust_splits() == [] and b.clock("WILD")["is_open"]
    w["px"]["WILD"] = 20.0
    for listed in (None, []):                                            # Yahoo does not answer, or lists the split later
        w["splits"] = listed
        assert b.adjust_splits() == [] and not b.clock("WILD")["is_open"]
        assert float(b.account()["equity"]) == pytest.approx(w["before"])
    w["splits"] = [(w["today"], 0.1)]
    assert b.adjust_splits() == [("WILD", 0.1)] and b.clock("WILD")["is_open"] and proposal()[0] == pytest.approx(10)


def test_an_unexplained_jump_is_believed_after_a_while(split, monkeypatch):
    b, w = split
    b.adjust_splits()
    w["px"]["WILD"] = 4.0
    b.adjust_splits()
    now = simbroker.time.time()
    monkeypatch.setattr(simbroker.time, "time", lambda: now + simbroker.SPLIT_WAIT + 1)
    assert b.adjust_splits() == [] and b.clock("WILD")["is_open"] and float(b.account()["equity"]) == pytest.approx(w["before"] - 200)


def test_a_listed_split_the_price_does_not_show_is_not_applied(split):
    b, w = split
    b.adjust_splits()
    with db.session() as s:                                              # the next morning
        import json
        st = json.loads(db.kv_get(s, "sim_splits"))
        st["WILD"]["day"] = "2000-01-01"
        db.kv_set(s, "sim_splits", json.dumps(st))
    w["splits"] = [(w["today"], 0.1)]
    assert b.adjust_splits() == [] and proposal()[0] == 100 and not b.clock("WILD")["is_open"]


def test_yesterdays_wait_does_not_count_today(split):
    import json
    b, w = split
    b.adjust_splits()
    with db.session() as s:
        st = json.loads(db.kv_get(s, "sim_splits"))
        st["WILD"] |= {"day": "2000-01-01", "since": simbroker.time.time() - 86400}
        db.kv_set(s, "sim_splits", json.dumps(st))
    w["px"]["WILD"], w["splits"] = 20.0, None
    b.adjust_splits()
    assert not b.clock("WILD")["is_open"]


def test_a_two_for_one_needs_a_price_that_halved(split):
    import json
    b, w = split
    b.adjust_splits()
    with db.session() as s:
        st = json.loads(db.kv_get(s, "sim_splits"))
        st["WILD"]["day"] = "2000-01-01"
        db.kv_set(s, "sim_splits", json.dumps(st))
    w["splits"] = [(w["today"], 2.0)]
    assert b.adjust_splits() == [] and proposal()[0] == 100
    w["px"]["WILD"] = 1.02
    assert b.adjust_splits() == [("WILD", 2.0)] and proposal()[0] == 200


def test_exits_wait_until_the_stock_has_traded_today(split):
    b, w = split
    w["open"] = False
    b.adjust_splits()
    w["open"], w["px"]["WILD"] = True, 20.0                              # the first trade comes right after the look
    assert not b.clock("WILD")["is_open"] and float(b.account()["equity"]) == pytest.approx(w["before"], abs=1801)


def test_a_split_never_counts_twice(split, monkeypatch):
    b, w = split
    w["px"]["WILD"], w["splits"] = 20.0, [(w["today"], 0.1)]
    real = db.kv_set
    monkeypatch.setattr(simbroker, "kv_set", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        b.adjust_splits()
    assert proposal()[0] == 100                                          # nothing was written
    monkeypatch.setattr(simbroker, "kv_set", real)
    b.adjust_splits()
    b.adjust_splits()
    assert proposal()[0] == pytest.approx(10)


def test_orders_from_before_a_split_are_dropped(split):
    import datetime as dt
    from tradebot import execution
    b, w = split
    made = db.utcnow() - dt.timedelta(days=2)
    P = lambda ref: db.Proposal(symbol="WILD", entry_ref_price=ref, created_at=made)
    assert "times what it was" in execution._out_of_reach(b, P(5.0)) and execution._out_of_reach(b, P(2.2)) is None
    w["splits"] = [(w["today"] + dt.timedelta(days=1), 2.0)]            # its opening bell has not rung
    assert execution._out_of_reach(b, P(3.9)) is None
    w["splits"] = [(w["today"] - dt.timedelta(days=1), 2.0)]            # not today: before 9:30 in New York that one does not count yet
    assert "split" in execution._out_of_reach(b, P(3.9))


def test_a_second_try_approves_the_order_that_is_already_there(split, monkeypatch):
    from tradebot import execution
    b, _ = split
    with db.session() as s:
        s.add(db.Thesis(id=5, ticker="ABC", direction="short", tier="small", summary="x", driver="d", mechanism="m", probability=.6, expected_move_pct=5, horizon_days=7))
        s.add(db.Proposal(thesis_id=5, symbol="ABC", side="sell", qty=1, entry_ref_price=2, notional=2, state="proposed", client_order_id="z"))
    got = []
    monkeypatch.setattr(execution, "auto_approve", got.extend)
    monkeypatch.setattr(execution, "get_broker", lambda: b)
    assert execution.propose_for_thesis(5) == got and len(got) == 1


def test_a_holding_without_a_price_does_not_stop_the_look_at_the_others(sim, monkeypatch):
    from tradebot import market
    b, prices = sim
    monkeypatch.setattr(market, "splits", lambda s: [])
    monkeypatch.setattr(simbroker, "tradable_now", lambda s: True)
    prices["BTC-USD"] = 50.0
    b.submit_bracket("BTC-USD", "buy", 1, None, None, "c1"), b.submit_bracket("XYZ", "buy", 1, None, None, "c2")
    del prices["BTC-USD"]
    assert b.adjust_splits() == [] and simbroker._unsure == {"BTC-USD"}
    prices["BTC-USD"] = 51.0
    assert b.adjust_splits() == [] and simbroker._unsure == set()
