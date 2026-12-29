"""What is lost, and what goes wrong, when the server does (29 December 2026)."""
import datetime as dt
import fcntl
import json
import time

import pytest

from tradebot import db, feed, main, simbroker
from tradebot.db import Proposal, Thesis, select, session

from test_simbroker import sim  # noqa: F401


def _held(b):
    b.submit_bracket("XYZ", "buy", 10, None, None, "c1")
    with session() as s:
        t = Thesis(ticker="XYZ", driver="d", mechanism="m", direction="long", probability=.6, expected_move_pct=10, horizon_days=5, tier="small",
                   meta={"source": "readers", "out": "2027-01-08", "telegram": "private"})
        s.add(t)
        s.flush()
        s.add(Proposal(thesis_id=t.id, symbol="XYZ", side="buy", qty=10, entry_ref_price=100, stop_price=90, take_profit=130, notional=1000,
                       client_order_id="c1", state="filled", fill_price=100.05, hold_until=dt.datetime(2027, 1, 8, 14, 30)))
        db.kv_set(s, "tg_offset", "123456")


def test_the_account_can_be_rebuilt_from_what_is_exported(sim, tmp_path):
    b, _ = sim
    _held(b)
    b.submit_bracket("SPY", "sell", 2, None, None, "hedge-1")           # the hedge has no proposal: only the holdings know it
    text = feed._j(feed.books())
    assert "tg_offset" not in text and "private" not in text
    before = b.account()["cash"], b.positions()
    db.init_db(f"sqlite:///{tmp_path}/new.db")
    feed.restore_books(json.loads(text))
    assert (b.account()["cash"], b.positions()) == before
    with session() as s:
        p = s.scalars(select(Proposal)).one()
        assert (p.stop_price, p.take_profit, p.hold_until) == (90, 130, dt.datetime(2027, 1, 8, 14, 30))
        assert s.get(Thesis, p.thesis_id).meta == {"source": "readers", "out": "2027-01-08"}


def test_the_books_go_out_with_the_status(sim, monkeypatch):
    sent = {}
    monkeypatch.setattr(feed, "get_settings", lambda: type("S", (), {"github_feed_token": "x", "broker": "sim"})())
    monkeypatch.setattr(feed, "status", lambda: {})
    monkeypatch.setattr(feed, "push", lambda files, *a: sent.update(files))
    feed.export_status()
    assert json.loads(sent["books.json"])["kv"]["sim_cash"]


def test_a_database_that_is_gone_or_damaged_is_not_replaced_by_a_new_account(tmp_path):
    path = tmp_path / "tradebot.db"
    assert main.database_trouble(path) is None                          # a first start
    (tmp_path / "desk_exists").touch()
    assert "gone" in main.database_trouble(path)
    path.write_bytes(b"\0" * 8192)
    assert "damaged" in main.database_trouble(path)
    path.unlink()
    db.init_db(f"sqlite:///{path}")
    assert main.database_trouble(path) is None


def test_a_second_copy_waits_for_the_first(tmp_path):
    held = main.only_one(tmp_path)
    with open(tmp_path / "bot.lock") as other, pytest.raises(BlockingIOError):
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
    held.close()
    main.only_one(tmp_path).close()


def test_a_clock_weeks_ahead_sells_nothing(sim, monkeypatch):
    b, _ = sim
    b.submit_bracket("XYZ", "buy", 10, None, None, "c1")
    monkeypatch.setattr(simbroker, "_traded_at", {"XYZ": time.time(), "SPY": time.time()})
    real = time.time
    monkeypatch.setattr(simbroker.time, "time", lambda: real() + 20 * 86400)
    assert b.lost() == {}
