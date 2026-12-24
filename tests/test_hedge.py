import pytest

from tradebot import broker, db, execution, hedge, simbroker


@pytest.fixture
def desk(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/h.db")
    prices = {"AAA": 100.0, "BBB": 50.0, "OIL": 20.0, "VOO": 500.0}
    monkeypatch.setattr(simbroker, "quote", lambda s: prices[s])
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.0)
    monkeypatch.setattr(simbroker, "market_open", lambda s=None, now=None: True)
    b = simbroker.SimBroker()
    b.reset(10000)
    monkeypatch.setattr(broker, "get_broker", lambda: b)
    monkeypatch.setattr(hedge, "_cfg", lambda: dict(enabled=True, symbol="VOO", ratio=1.0, min_change_pct=3.0))
    return b, prices


def hold(b, sym, side, qty, price, source):
    b.submit_bracket(sym, side, qty, None, None, f"t-{sym}")
    with db.session() as s:
        t = db.Thesis(ticker=sym, driver="d", mechanism="m", direction="long", probability=.6, expected_move_pct=5, horizon_days=7, tier="small",
                      checks=[], summary="s", meta={"source": source} if source else {})
        s.add(t)
        s.flush()
        s.add(db.Proposal(thesis_id=t.id, symbol=sym, side=side, qty=qty, entry_ref_price=price, notional=qty * price, state="filled", fill_price=price,
                          client_order_id=f"t-{sym}"))


def voo(b):
    return next((float(p["market_value"]) for p in b.positions() if p["symbol"] == "VOO"), 0.0)


def test_the_hedge_offsets_only_the_net_exposure_of_reader_trades(desk):
    b, prices = desk
    hold(b, "AAA", "buy", 10, 100, "readers")      # +1000
    hold(b, "BBB", "sell", 6, 50, "readers")       # -300
    hold(b, "OIL", "buy", 50, 20, None)            # research trade: not hedged
    hedge.rebalance()
    assert voo(b) == pytest.approx(-700, abs=1)
    assert hedge.rebalance() == 0.0                # nothing left to do, so no second trade
    prices["AAA"] = 110.0
    assert hedge.rebalance() == 0.0                # $100 off is under 3% of the account
    prices["AAA"] = 150.0
    hedge.rebalance()
    assert voo(b) == pytest.approx(-1200, abs=1)


def test_the_hedge_goes_when_the_trades_are_gone_or_it_is_switched_off(desk, monkeypatch):
    b, _ = desk
    hold(b, "AAA", "buy", 10, 100, "readers")
    hedge.rebalance()
    assert voo(b) < -900
    b.close_position("AAA")                        # the proposal row may still say filled for a moment
    hedge.rebalance()
    assert voo(b) == 0 and b.positions() == []
    hold(b, "BBB", "buy", 20, 50, "readers")
    hedge.rebalance()
    monkeypatch.setattr(hedge, "_cfg", lambda: dict(enabled=False, symbol="VOO", ratio=1.0, min_change_pct=3.0))
    hedge.rebalance()
    assert voo(b) == 0 and len(b.positions()) == 1


def test_nothing_happens_while_the_index_does_not_trade(desk, monkeypatch):
    b, _ = desk
    hold(b, "AAA", "buy", 10, 100, "readers")
    monkeypatch.setattr(simbroker, "market_open", lambda s=None, now=None: False)
    assert hedge.rebalance() == 0.0 and voo(b) == 0


def test_a_halted_hedge_shrinks_with_what_it_stands_against_and_never_grows(desk):
    b, prices = desk
    for tk in ("AAA", "BBB", "OIL"):
        hold(b, tk, "buy", 800 / prices[tk], prices[tk], "readers")
    hedge.rebalance()
    assert voo(b) == pytest.approx(-2400, abs=1)
    execution.halt()
    prices["AAA"] = 200.0
    hedge.rebalance()
    assert voo(b) == pytest.approx(-2400, abs=1)
    for tk in ("AAA", "BBB"):
        b.close_position(tk)
    hedge.rebalance()
    assert voo(b) == pytest.approx(-800, abs=1)
    b.close_position("OIL")
    hedge.rebalance()
    assert voo(b) == 0.0
