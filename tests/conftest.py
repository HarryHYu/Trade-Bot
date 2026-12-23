import pytest

from tradebot import borrow


@pytest.fixture(autouse=True)
def no_borrow_download(monkeypatch):
    """No test may reach out to Interactive Brokers; without a list, shorts go ahead at an assumed fee."""
    monkeypatch.setattr(borrow, "_cache", {"at": 0.0, "tried": 0.0, "rows": {}})
    monkeypatch.setattr(borrow, "_download", lambda: (_ for _ in ()).throw(OSError("no network in tests")))
