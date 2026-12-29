import os
import tempfile
import time
import types
from pathlib import Path

import httpcore
import pytest

os.environ.setdefault("NOTES_DIR", tempfile.mkdtemp())        # what the bot writes down must not land in the checkout

from tradebot import borrow, cash, company, ledger, market, simbroker, sources, telegram

REAL_SPLITS = market.splits
REAL_CASH = cash.look
REAL_CLOSED = sources.closed
REAL_ROBOTS = sources.robots_say_no
REAL_LEDGER_DIR = ledger._dir
CHECKOUT = Path(__file__).parent.parent / "ledger"


@pytest.fixture(autouse=True)
def no_ledger_in_the_checkout(tmp_path, monkeypatch):
    """A test that forgets to move the ledger must not write the desk's real one."""
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path / "own_ledger" if REAL_LEDGER_DIR().resolve() == CHECKOUT.resolve() else REAL_LEDGER_DIR())


@pytest.fixture(autouse=True)
def no_network():
    """A test whose stand-in is missed by a change in the code must fail, not ask the real server. Not undone by monkeypatch.undo()."""
    def refuse(self, host, *a, **k):
        raise httpcore.ConnectError(f"no network in tests: {host}")
    with pytest.MonkeyPatch.context() as m:
        m.setattr(httpcore.SyncBackend, "connect_tcp", refuse)
        for x in (market, company):
            m.setattr(x, "time", types.SimpleNamespace(time=time.time, sleep=lambda s: None))           # their pauses between tries took a minute of every run
        m.setattr(company, "_kept", {})
        yield


@pytest.fixture(autouse=True)
def every_door_open(monkeypatch):
    """The tests of how a list is read stay valid when its owner shuts it to programs; test_closed.py looks at the real list."""
    monkeypatch.setattr(sources, "closed", lambda url: "")
    monkeypatch.setattr(sources, "robots_say_no", lambda url: False)


@pytest.fixture(autouse=True)
def no_borrow_download(monkeypatch):
    """No test may reach out to Interactive Brokers; without a list, shorts go ahead at an assumed fee."""
    monkeypatch.setattr(borrow, "_cache", {"at": 0.0, "tried": 0.0, "rows": {}})
    monkeypatch.setattr(borrow, "_download", lambda *a: (_ for _ in ()).throw(OSError("no network in tests")))
    monkeypatch.setattr(borrow, "_abroad", {})
    monkeypatch.setattr(borrow, "_loading", {})
    monkeypatch.setattr(borrow, "_hk", {"at": 0.0, "tried": 0.0, "codes": {}})
    monkeypatch.setattr(market, "splits", lambda symbol: [])       # tests that need one put it there
    monkeypatch.setattr(cash, "look", lambda ticker: {})             # nothing known about any company
    monkeypatch.setattr(simbroker, "_unsure", set())
    monkeypatch.setattr(simbroker, "_slippage", lambda symbol: simbroker.SLIPPAGE)      # no price look-ups either
    monkeypatch.setattr(simbroker, "_no_price", set())
    monkeypatch.setattr(simbroker, "_div_asked", {})
    monkeypatch.setattr(simbroker, "_fell", {})
    monkeypatch.setattr(simbroker, "_banned", {})
    monkeypatch.setattr(simbroker, "_uptick", {})
    monkeypatch.setattr(simbroker, "_own_px", {})
    monkeypatch.setattr(ledger, "_hist_failed", {})
    monkeypatch.setattr(market, "_down", [0, 0.0])
    monkeypatch.setattr(market, "_called", {})
    monkeypatch.setattr(telegram, "send_later", lambda text, topic="Alerts": telegram.send(text, topic=topic))
