import pytest

from tradebot import borrow, cash, ledger, market, simbroker

REAL_SPLITS = market.splits
REAL_CASH = cash.look


@pytest.fixture(autouse=True)
def no_borrow_download(monkeypatch):
    """No test may reach out to Interactive Brokers; without a list, shorts go ahead at an assumed fee."""
    monkeypatch.setattr(borrow, "_cache", {"at": 0.0, "tried": 0.0, "rows": {}})
    monkeypatch.setattr(borrow, "_download", lambda: (_ for _ in ()).throw(OSError("no network in tests")))
    monkeypatch.setattr(market, "splits", lambda symbol: [])       # tests that need one put it there
    monkeypatch.setattr(cash, "look", lambda ticker: {})             # nothing known about any company
    monkeypatch.setattr(simbroker, "_unsure", set())
    monkeypatch.setattr(simbroker, "_slippage", lambda symbol: simbroker.SLIPPAGE)      # no price look-ups either
    monkeypatch.setattr(simbroker, "_no_price", set())
    monkeypatch.setattr(ledger, "_hist_failed", {})
    monkeypatch.setattr(market, "_down", [0, 0.0])
