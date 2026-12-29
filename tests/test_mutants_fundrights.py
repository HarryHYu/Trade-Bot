"""Mistakes in fundrights.py that no test noticed (mutation testing, 29 December 2026). Each test says what would have gone wrong."""
import datetime as dt
import json

import pytest
import test_fundrights as tf
from test_fundrights import desk  # noqa: F401
from test_newshares import series, theses, world, world_rejects  # noqa: F401  (desk is built on world)

from tradebot import borrow, datatools, db, fundrights


def _known(**k):
    with db.session() as s:
        db.kv_set(s, fundrights.KEY, json.dumps({"known": {"GAB": {"record": "2026-12-21", "last": "2027-01-14", "url": "u", "day": "2026-12-22"} | k}}))


def test_the_days_of_an_offer_must_fit_together(desk):
    """An offer of two days or of half a year, or one from last spring, is a reading mistake: shorted, it would be held to a day that means nothing."""
    day = dt.date(2026, 12, 22)
    ask = lambda rec, last, d=day: (desk.update(answer=tf.answer(record_date=rec[0], record_words=f"shareholders of record on {rec[1]} get rights", last_day=last[0], last_words=f"the offer will expire on {last[1]}")),
                                    fundrights.read(tf.PAPER.format(r=tf.REC, e=tf.END) + f" shareholders of record on {rec[1]} get rights; the offer will expire on {last[1]}", d))[1]
    good = ("2026-12-21", "December 21, 2026")
    assert ask(good, ("2027-01-14", "January 14, 2027"))
    assert ask(good, ("2026-12-28", "December 28, 2026")) is None and ask(good, ("2027-06-14", "June 14, 2027")) is None
    assert ask(("2026-06-01", "June 1, 2026"), ("2026-06-25", "June 25, 2026")) is None


def test_the_first_of_a_month_is_not_the_fourteenth(desk):
    """The copied sentence must name the very day: "January 14" also begins with "January 1"."""
    desk["answer"] = tf.answer(last_day="2027-01-01")
    assert fundrights.read(tf.PAPER.format(r=tf.REC, e=tf.END), dt.date(2026, 12, 22)) is None


def test_price_and_trade_of_a_fund_have_each_a_floor(desk):
    """Either one alone stops it: a fund at $2.50 with much trade, and one at $20 that hardly trades."""
    desk["CHEAP"], desk["THIN2"] = series(1, price=2.5, vol=1e7), series(1, price=20, vol=1e4)
    assert all("too cheap" in fundrights.check(tk)[1] for tk in ("CHEAP", "THIN2")) and fundrights.check("GAB")[1] == ""


def test_five_sessions_are_enough_and_four_are_not(desk):
    """at_least: 5. With fewer left the costs eat what is still to come."""
    fundrights._asked["at"] = fundrights.time.monotonic()
    for last, n in (("2026-12-30", 0), ("2026-12-31", 1)):                     # in on 23 December: 24, 28, 29, 30 and 31 are five
        _known(last=last)
        assert len(fundrights.run()) == n, last


def test_a_fund_we_hold_or_have_shorted_is_not_shorted_again(desk):
    """Shorting a fund we own closes that trade by accident; a second short in the same offer doubles the risk."""
    fundrights._asked["at"] = fundrights.time.monotonic()
    _known()
    with db.session() as s:
        s.add(db.Proposal(symbol="GAB", side="buy", qty=1, entry_ref_price=6, notional=6, state="filled", client_order_id="x"))
    assert fundrights.run() == [] and world_rejects[-1][3] == "we hold it"
    with db.session() as s:
        s.delete(s.scalars(db.select(db.Proposal)).one())
        db.kv_set(s, fundrights.KEY + "_done", "{}")
    fundrights._told.clear()
    assert len(fundrights.run()) == 1
    with db.session() as s:
        db.kv_set(s, fundrights.KEY + "_done", "{}")
    assert fundrights.run() == []                                              # the idea of the last sixty days alone keeps it out


def test_a_fund_is_not_shorted_while_the_list_of_shares_to_borrow_is_away(desk, monkeypatch):
    """The rule pays only while the loan is cheap. Without the list nobody knows, so it is asked again on the next pass."""
    fundrights._asked["at"] = fundrights.time.monotonic()
    _known()
    monkeypatch.setattr(borrow, "look", lambda tk: None)
    monkeypatch.setattr(borrow, "problem", lambda tk, most: "no list of shares to borrow")
    assert fundrights.run() == [] and world_rejects == []                      # nor written down as refused


def test_a_refusal_is_remembered_after_a_restart(desk):
    """Refused because we held it. After a restart it would be written down a second time, and shorted late once we had sold it."""
    fundrights._asked["at"] = fundrights.time.monotonic()
    _known()
    with db.session() as s:
        s.add(db.Proposal(symbol="GAB", side="buy", qty=1, entry_ref_price=6, notional=6, state="filled", client_order_id="x"))
    n = len(world_rejects)
    assert fundrights.run() == [] and len(world_rejects) == n + 1
    with db.session() as s:
        s.scalars(db.select(db.Proposal)).one().state = "closed"
    fundrights._told.clear()                                                   # as after a restart
    assert fundrights.run() == [] and len(world_rejects) == n + 1


@pytest.mark.parametrize("day, words, stays", [("2026-12-18", "December 18, 2026", True), ("2026-12-29", "December 29, 2026", False)])
def test_a_corrected_record_day_in_the_past_does_not_close_the_short(desk, day, words, stays):
    """Moved AHEAD, the share still loses its right while we owe it to the lender: out. Put right to a day that is over, nothing has changed."""
    assert len(fundrights.run()) == 1
    said = f"shareholders of record on {words} get the rights"
    desk["hits"].append(tf.hit(n=2, day="2026-12-23"))
    desk["answer"] = tf.answer(record_date=day, record_words=said)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(datatools, "_sec_text", lambda url, hour: tf.PAPER.format(r=tf.REC, e=tf.END) + " " + said)
        fundrights._asked["at"] = 0.0
        assert fundrights.offers()["GAB"]["record"] == day
    with db.session() as s:
        assert (s.scalars(db.select(db.Thesis)).one().status == "open") is stays


def test_the_rule_can_be_turned_off(desk, monkeypatch):
    """enabled: false in config/strategy.yaml must stop it, and then no paper is paid for either."""
    monkeypatch.setattr(fundrights, "_cfg", lambda _was=fundrights._cfg: _was() | {"enabled": False})
    assert fundrights.run() == [] and theses() == [] and desk["reads"] == []
