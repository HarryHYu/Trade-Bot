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


def test_buy_sell_cash_commission_and_pnl(sim):
    b, prices = sim
    o = b.submit_bracket("XYZ", "buy", 10, None, None, "c1")
    assert o["status"] == "filled" and o["filled_avg_price"] == pytest.approx(100.05)
    assert float(b.account()["cash"]) == pytest.approx(10000 - 1000.5 - 1.0)
    prices["XYZ"] = 110.0
    pos = b.positions()[0]
    assert float(pos["qty"]) == 10 and float(pos["unrealized_pl"]) == pytest.approx(99.5)
    b.close_position("XYZ")
    assert b.positions() == []
    assert float(b.account()["equity"]) == pytest.approx(10000 - 1000.5 - 1 + 1099.45 - 1)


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
    b.submit_bracket("PEN", "buy", 10, None, None, "p1")                             # $50: 1% is less than the $1 minimum
    assert float(b.account()["cash"]) == pytest.approx(10000 - 50.025 - 0.50025)


def test_every_exchange_keeps_its_own_hours():
    import datetime as dt
    at = lambda h, m=0: dt.datetime(2026, 12, 22, h, m, tzinfo=dt.UTC)           # a Tuesday
    assert simbroker.market_open("PETRONET.NS", at(5)) and not simbroker.market_open("PETRONET.NS", at(15))
    assert simbroker.market_open("AVIO.MI", at(9)) and not simbroker.market_open("AVIO.MI", at(17))
    assert simbroker.market_open("7203.T", at(6, 15)) and simbroker.market_open("600745.SS", at(2)) and not simbroker.market_open("600745.SS", at(8))
    assert simbroker._exchange("ABC.V")[0] == "America/Toronto" and simbroker._exchange("DTE.DE")[0] == "Europe/Berlin"
    assert not simbroker.market_open("NVDA", at(9)) and simbroker.market_open("NVDA", at(15))
