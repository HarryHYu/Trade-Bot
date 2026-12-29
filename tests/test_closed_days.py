"""Exchanges abroad on their holidays and half days round New Year (simbroker.OFF)."""
import datetime as dt

import pytest

from tradebot import db, execution, simbroker
from test_pipeline import world  # noqa: F401

UTC = dt.UTC


def test_no_exchange_is_open_on_its_holiday_or_after_an_early_close():
    at = lambda *a: dt.datetime(*a, tzinfo=UTC)
    for symbol in ("SPY", "BP.L", "7203.T", "0700.HK", "BHP.AX", "MC.PA"):
        assert not any(simbroker.market_open(symbol, at(2027, 1, 1, h)) for h in range(24)), symbol
    assert not simbroker.market_open("7203.T", at(2026, 12, 31, 1)) and simbroker.market_open("7203.T", at(2026, 12, 30, 1)) and simbroker.market_open("7203.T", at(2027, 1, 4, 1))
    assert simbroker.market_open("0700.HK", at(2026, 12, 31, 3, 59)) and not simbroker.market_open("0700.HK", at(2026, 12, 31, 4, 0))
    assert simbroker.market_open("BP.L", at(2026, 12, 31, 12, 29)) and not simbroker.market_open("BP.L", at(2026, 12, 31, 12, 30)) and simbroker.market_open("BP.L", at(2026, 12, 30, 12, 30))
    assert simbroker.market_open("SAP.DE", at(2026, 12, 30, 13, 4)) and not simbroker.market_open("SAP.DE", at(2026, 12, 30, 13, 5)) and simbroker.market_open("MC.PA", at(2026, 12, 30, 15))
    assert simbroker.market_open("RELIANCE.NS", at(2027, 1, 1, 5)) and simbroker.market_open("SPY", at(2026, 12, 31, 20, 59)) and simbroker.market_open("BTC-USD", at(2027, 1, 1, 5))


def test_the_year_2027_is_known_abroad():
    at = lambda *a: dt.datetime(2027, *a, tzinfo=UTC)
    opened = lambda symbol, *a: simbroker.market_open(symbol, at(*a))
    assert opened("0700.HK", 2, 5, 3, 59) and not opened("0700.HK", 2, 5, 4) and not opened("0700.HK", 2, 8, 3) and not opened("0700.HK", 2, 9, 3) and opened("0700.HK", 2, 10, 3)
    assert opened("2330.TW", 2, 1, 3) and not any(opened("2330.TW", 2, d, 3) for d in range(2, 11)) and opened("2330.TW", 2, 11, 3)          # two days of settling without trading before the feast
    assert not opened("005930.KS", 2, 9, 3) and opened("005930.KS", 2, 10, 3) and not opened("7203.T", 2, 11, 3) and not opened("7203.T", 3, 22, 3) and opened("7203.T", 3, 23, 3)
    assert not opened("BP.L", 5, 3, 10) and opened("MC.PA", 5, 3, 10) and not opened("SHOP.TO", 2, 15, 16) and not opened("BHP.AX", 6, 14, 2)
    assert all(d.weekday() < 5 for days in simbroker.OFF.values() for d in days)
    assert execution._hold_until("0700.HK", dt.datetime(2027, 2, 4, 1, 31), 3) == dt.datetime(2027, 2, 11, 1, 30)                             # 5, 10, 11 February


def test_a_time_stop_abroad_counts_the_sessions_of_its_own_exchange():
    leaves = lambda symbol, *filled: execution._hold_until(symbol, dt.datetime(*filled), 5)
    assert leaves("7203.T", 2026, 12, 29, 0, 1) == dt.datetime(2027, 1, 7)                       # 30 December, 4, 5, 6, 7 January
    assert leaves("BP.L", 2026, 12, 29, 8, 1) == dt.datetime(2027, 1, 6, 8)
    assert leaves("BHP.AX", 2026, 12, 28, 23, 1) == dt.datetime(2027, 1, 5, 23)
    assert leaves("SPY", 2026, 12, 29, 14, 31) == dt.datetime(2027, 1, 6, 14, 30)
    assert leaves("0700.HK", 2026, 12, 29, 1, 31) == dt.datetime(2027, 1, 6, 1, 30)
    assert execution._hold_until("0700.HK", dt.datetime(2026, 12, 29, 1, 31), 5, weekdays=True) == dt.datetime(2027, 1, 5, 1, 30)      # the unlock rule counts New Year's Day into its number of days


@pytest.mark.parametrize("meta, leaves", [({"source": "hk_unlock"}, 5), ({"source": "claude_code", "rule": "hk_unlock"}, 5), ({"source": "readers"}, 6), ({"source": "cards"}, 6)])
def test_only_the_unlock_rule_counts_holidays_into_its_days(world, monkeypatch, meta, leaves):  # noqa: F811
    monkeypatch.setattr(execution, "utcnow", lambda: dt.datetime(2026, 12, 29, 1, 31))
    with db.session() as s:
        s.add(db.Thesis(id=7, ticker="0700.HK", driver="d", mechanism="", direction="short", probability=.5, expected_move_pct=5, horizon_days=10, tier="small", meta=meta | {"time_stop_days": 5}))
        s.add(db.Proposal(thesis_id=7, symbol="0700.HK", side="sell", qty=1, entry_ref_price=10, notional=10, state="submitted", client_order_id="hk"))
    broker = type("B", (), {"symbols": lambda self: {"0700.HK"}, "order_by_client_id": lambda self, c: {"status": "filled", "filled_avg_price": 10.0}})()
    execution._book_fills(broker)
    with db.session() as s:
        assert s.scalar(db.select(db.Proposal)).hold_until == dt.datetime(2027, 1, leaves, 1, 30)
