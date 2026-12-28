"""A short may not always be sold at the bid: SEC rule 201 and its like (simbroker.bid_ban)."""
import datetime as dt

import pytest
from test_pipeline import _thesis, world  # noqa: F401

from tradebot import db, execution, market, simbroker


def bars(*rows):
    """(days ago, low, close), stamped at the opening of New York."""
    today = db.utcnow().replace(hour=15, minute=0, second=0, microsecond=0)
    return [dict(t=today - dt.timedelta(days=ago), o=c, h=c, l=low, c=c, v=1) for ago, low, c in rows]


@pytest.mark.parametrize("rows, banned", [
    ([(3, 99, 100), (2, 98, 99), (1, 97, 98)], False),
    ([(3, 99, 100), (2, 98, 100), (1, 90, 99)], True),            # fell 10% yesterday, though it came back
    ([(3, 99, 100), (2, 89, 95), (1, 94, 96)], False),            # the day before yesterday: over
    ([(2, 98, 100), (1, 97, 100), (0, 90, 91)], True),            # today
    ([(1, 97, 100), (0, 91, 91)], False),
    ([(0, 50, 50)], False),                                       # its first day: nothing to compare with
])
def test_a_fall_of_ten_per_cent_bans_shorts_at_the_bid_until_the_next_evening(monkeypatch, rows, banned):
    now = db.utcnow().replace(hour=16, minute=0)
    monkeypatch.setattr(simbroker, "utcnow", lambda: now)
    monkeypatch.setattr(market, "bars", lambda symbol, range_="6mo", interval="1d": bars(*rows))
    assert simbroker.bid_ban("XYZ") is banned
    assert simbroker.bid_ban("BP.L") is False and simbroker.bid_ban("BTC-USD") is False and simbroker.bid_ban("2513.HK") is True


def test_nothing_known_about_the_last_days_bans_nothing(monkeypatch):
    monkeypatch.setattr(market, "bars", lambda *a, **k: 1 / 0)
    assert simbroker.bid_ban("XYZ") is False and simbroker.short_may_fill("XYZ")


def test_under_the_ban_a_short_is_filled_when_the_price_ticks_up(world, monkeypatch):  # noqa: F811
    fake, prices = world
    monkeypatch.setattr("tradebot.borrow.look", lambda s: (10.0, 90000))
    monkeypatch.setattr("tradebot.borrow.refusal", lambda s, q: None)
    monkeypatch.setattr(simbroker, "bid_ban", lambda s: s == "XYZ")
    pid = execution.propose_for_thesis(_thesis("XYZ", direction="short"))[0]
    state = lambda: (db.session().__enter__().get(db.Proposal, pid)).state
    for px in (100, 97, 96, 96):
        prices["XYZ"] = px
        assert execution.execute_approved() == 0 and state() == "approved"
    prices["XYZ"] = 96.5
    assert execution.execute_approved() == 1
    execution.sync_fills()
    with db.session() as s:
        p = s.get(db.Proposal, pid)
        assert p.state == "filled" and p.fill_price == pytest.approx(96.5, rel=.01)
        sent = s.scalars(db.select(db.Decision).where(db.Decision.kind == "submitted")).all()[-1]
        assert sent.payload["waited_for_uptick_min"] is not None and simbroker._uptick == {}


def test_a_look_of_yesterday_is_no_look(monkeypatch):
    monkeypatch.setattr(simbroker, "bid_ban", lambda s: True)
    monkeypatch.setattr(simbroker, "quote", lambda s: 50.0)
    simbroker._uptick["XYZ"] = [1.0, 1.0, 40.0]
    assert simbroker.short_may_fill("XYZ") is False and simbroker._uptick["XYZ"][2] == 50.0


def test_buying_waits_for_nothing(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(simbroker, "bid_ban", lambda s: True)
    execution.propose_for_thesis(_thesis("XYZ"))
    assert execution.execute_approved() == 1
