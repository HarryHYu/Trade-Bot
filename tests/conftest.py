import pytest

from tradebot import borrow, market, simbroker

REAL_SPLITS = market.splits


@pytest.fixture(autouse=True)
def no_borrow_download(monkeypatch):
    """No test may reach out to Interactive Brokers; without a list, shorts go ahead at an assumed fee."""
    monkeypatch.setattr(borrow, "_cache", {"at": 0.0, "tried": 0.0, "rows": {}})
    monkeypatch.setattr(borrow, "_download", lambda: (_ for _ in ()).throw(OSError("no network in tests")))
    monkeypatch.setattr(market, "splits", lambda symbol: [])       # tests that need one put it there
    monkeypatch.setattr(simbroker, "_unsure", set())
