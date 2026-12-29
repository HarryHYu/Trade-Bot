"""Mistakes in specials.py that no test noticed (mutation testing, 29 December 2026). Each test says what would have gone wrong."""
import datetime as dt

import pytest
from test_newshares import series, theses, world  # noqa: F401  (desk is built on world)
from test_specials import SAID, desk, paper  # noqa: F401

from tradebot import db, market, simbroker, specials

DAY = dt.date(2026, 12, 23)


def test_the_special_dividend_and_not_the_usual_one_is_weighed():
    """A sentence names $0.10 and $2.50. With the smaller one the share would never reach the 3%; with a paper that only talks about a payment nobody has declared, it would be bought for nothing."""
    text = "declared a regular quarterly dividend of $0.10 per share and a special dividend of $2.50 per share to shareholders of record as of January 8, 2027"
    assert specials.parse(text, DAY)["amount"] == 2.5
    assert specials.parse(text.replace("declared", "may one day pay"), DAY) is None
    assert specials.parse(SAID.format(a="1.00", r="December 23, 2026"), DAY) is None                # today's holders: too late for a buyer


def test_a_young_share_and_a_running_session_are_not_weighed(desk, monkeypatch):
    """Five days of prices are no usual turnover, and the price at lunch time is not that of a whole session."""
    said, entry = {"amount": 1.0, "record": dt.date(2027, 1, 6)}, dt.date(2026, 12, 24)
    desk["NEW"] = series(2, vol=1e6, n=24)
    assert specials.check("NEW", said, entry)[1] == "short history" and specials.check("PAYS", said, entry)[1] == ""
    monkeypatch.setattr(simbroker, "market_open", lambda s=None, now=None: True)
    from tradebot import readers
    monkeypatch.setattr(readers, "utcnow", lambda: dt.datetime(2026, 12, 23, 18, 0))
    desk["PAYS"][-1] = desk["PAYS"][-1] | {"c": 1.0}
    assert specials.check("PAYS", said, entry)[0]["price"] > 15


@pytest.mark.parametrize("change, why", [(dict(price=20, vol=1e6), ""), (dict(price=4.5, vol=1e7), "too cheap"), (dict(price=20, vol=9e4), "too cheap")])
def test_price_and_trade_have_each_a_floor_of_their_own(desk, change, why):
    """Either one alone stops it: a share at $4.50 with much trade, and one at $20 with little."""
    desk["PAYS"] = series(2, **change)
    k, said = specials.check("PAYS", {"amount": change["price"] * .05, "record": dt.date(2027, 1, 6)}, dt.date(2026, 12, 24))
    assert said.startswith(why) and bool(said) == bool(why)


def test_the_edges_of_three_and_twenty_five_per_cent(desk):
    """From 25% on the exchange cuts the dividend off the price only after it is paid: the day on which the rule sells would be the wrong one."""
    price = market.bars("PAYS")[-1]["c"]
    ok = lambda pct: specials.check("PAYS", {"amount": price * pct / 100, "record": dt.date(2027, 1, 6)}, dt.date(2026, 12, 24))[1] == ""
    assert [ok(p) for p in (2.9, 3.0, 24.9, 25.0)] == [False, True, True, False]


def test_a_day_on_which_the_market_is_shut_is_left_before_it(desk):
    """Holders of Saturday the 9th are paid: who buys on Friday is no holder in time, so the last morning is that of Friday, and the way out must say so."""
    paper("PAYS", "1.00", "January 9, 2027")
    assert len(specials.run()) == 1
    with db.session() as s:
        th = s.scalars(db.select(db.Thesis)).one()
    assert th.meta["out"] == "2027-01-08" and th.meta["time_stop_days"] == 9 and th.direction == "long"


def test_the_rule_can_be_turned_off(desk, monkeypatch):
    """enabled: false in config/strategy.yaml must stop it."""
    monkeypatch.setattr(specials, "_cfg", lambda _was=specials._cfg: _was() | {"enabled": False})
    paper("PAYS")
    assert specials.run() == [] and theses() == []
