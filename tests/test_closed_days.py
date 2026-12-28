"""Exchanges abroad on their holidays and half days round New Year (simbroker.OFF)."""
import datetime as dt

from tradebot import execution, simbroker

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


def test_a_time_stop_abroad_counts_the_sessions_of_its_own_exchange():
    leaves = lambda symbol, *filled: execution._hold_until(symbol, dt.datetime(*filled), 5)
    assert leaves("7203.T", 2026, 12, 29, 0, 1) == dt.datetime(2027, 1, 7)                       # 30 December, 4, 5, 6, 7 January
    assert leaves("BP.L", 2026, 12, 29, 8, 1) == dt.datetime(2027, 1, 6, 8)
    assert leaves("BHP.AX", 2026, 12, 28, 23, 1) == dt.datetime(2027, 1, 5, 23)
    assert leaves("SPY", 2026, 12, 29, 14, 31) == dt.datetime(2027, 1, 6, 14, 30)
    assert leaves("0700.HK", 2026, 12, 29, 1, 31) == dt.datetime(2027, 1, 5, 1, 30)              # its rules count New Year's Day into their number of days
