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


def test_a_gap_is_seen_before_the_day_has_its_row(monkeypatch):
    now = db.utcnow().replace(hour=16, minute=0)
    monkeypatch.setattr(simbroker, "utcnow", lambda: now)
    monkeypatch.setattr(market, "bars", lambda *a, **k: bars((2, 98, 100), (1, 97, 100)))
    monkeypatch.setattr(simbroker, "quote", lambda s: simbroker._own_px.update({s: 89.0}) or 89.0)
    assert simbroker.bid_ban("XYZ") is True and simbroker.bid_ban("XYZ") is True
    monkeypatch.setattr(simbroker, "quote", lambda s: simbroker._own_px.update({s: 91.0}) or 91.0)
    assert simbroker.bid_ban("ABC") is False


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


def shorts_lent(monkeypatch):
    monkeypatch.setattr("tradebot.borrow.look", lambda s: (10.0, 90000))
    monkeypatch.setattr("tradebot.borrow.refusal", lambda s, q: None)


def read(pid):
    with db.session() as s:
        return s.get(db.Proposal, pid)


def test_a_short_that_waits_for_its_price_keeps_its_place(world, monkeypatch):  # noqa: F811
    from tradebot import risk
    fake, prices = world
    shorts_lent(monkeypatch)
    prices["LATER"] = 50.0
    monkeypatch.setattr(simbroker, "bid_ban", lambda s: s == "XYZ")
    rules = risk.load_yaml
    monkeypatch.setattr(risk, "load_yaml", lambda n: dict(rules(n)) | ({"max_open_positions": 1} if n == "risk.yaml" else {}))
    short = execution.propose_for_thesis(_thesis("XYZ", direction="short"))[0]
    later = execution.propose_for_thesis(_thesis("LATER"))[0]
    execution.execute_approved()
    assert read(short).state == "approved" and read(later).state == "canceled" and "max open" in read(later).note
    prices["XYZ"] = 101
    assert execution.execute_approved() == 1 and read(short).state == "submitted"


def test_a_new_exchange_rate_is_no_uptick(monkeypatch):
    rate, own = [.1285], [100.0]
    monkeypatch.setattr(simbroker, "_px_cache", {})
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: rate[0])
    monkeypatch.setattr(simbroker, "_chart", lambda s: {"meta": {}, "indicators": {"quote": [{"close": own}]}})
    look = lambda: (simbroker._px_cache.clear(), simbroker.short_may_fill("2513.HK"))[1]
    assert not look()
    rate[0] = .1290
    assert not look()
    rate[0], own[0] = .1280, 100.2
    assert look()


def test_nothing_is_sent_once_the_exchange_has_shut(world, monkeypatch):  # noqa: F811
    pid = execution.propose_for_thesis(_thesis("XYZ"))[0]
    monkeypatch.setattr(simbroker.SimBroker, "clock", lambda self, symbol=None: {"is_open": True})        # asked a moment before the close
    monkeypatch.setattr(simbroker, "market_open", lambda sym=None, now=None: False)
    assert execution.execute_approved() == 0 and read(pid).state == "approved"


def test_a_trade_from_opening_to_opening_leaves_at_the_bell_however_long_it_waited():
    late = dt.datetime(2026, 12, 29, 2, 5)
    assert execution._hold_until("2513.HK", late, 5).time() == dt.time(2, 5)
    assert execution._hold_until("2513.HK", late, 5, bell=True).time() == dt.time(1, 30)
