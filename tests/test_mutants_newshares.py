"""Mistakes in newshares.py that no test noticed (mutation testing, 29 December 2026). Each test says what would have gone wrong."""
import datetime as dt

import pytest
from test_newshares import item, series, theses, world  # noqa: F401  (world is the fixture)

from tradebot import newshares, simbroker

EVENING = dt.datetime(2026, 12, 23, 22, 0)


def test_one_mad_day_does_not_make_a_calm_share_wild():
    """Single days count as 50% at most, as in the study. A take-over at +300% would make the calmest share the widest short; and three weeks of prices say nothing."""
    calm = [100 * 1.01 ** (i % 2) for i in range(40)]
    assert newshares.swing(calm + [4 * x for x in calm]) < 7
    assert newshares.swing(calm, 60) == 0.0 and newshares.swing(calm, 30) == pytest.approx(1, abs=.01)


def test_the_floors_are_in_dollars(world, monkeypatch):
    """HK$40 is five dollars and HK$20 million two and a half: a floor compared with the share's own money lets through what nobody can trade."""
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: .128)
    monkeypatch.setattr(newshares, "_cfg", lambda _was=newshares._cfg: _was() | {"min_dollar_volume_usd": 1e6})
    world["CHEAP"], world["THIN"], world["GOOD"] = series(9, price=30, vol=1e7), series(9, price=60, vol=1e5), series(9, price=60, vol=1e6)
    floors = (6.0, 1e6, 5.0)
    assert [newshares.check(tk, EVENING, floors)["wild"] for tk in ("CHEAP", "THIN", "GOOD")] == [False, False, True]
    k = newshares.check("GOOD", EVENING, floors)
    assert k["price"] == pytest.approx(60 * .128, rel=.1) and k["dv"] == pytest.approx(60 * .128 * 1e6, rel=.1)


def test_the_session_that_is_still_running_does_not_count(world, monkeypatch):
    """Half a day's volume and a price at lunch time: the numbers of the rule are those of whole sessions."""
    assert newshares.check("WILD", EVENING)["wild"]
    monkeypatch.setattr(simbroker, "market_open", lambda s=None, now=None: True)
    from tradebot import ledger, readers
    monkeypatch.setattr(readers, "utcnow", lambda: dt.datetime(2026, 12, 23, 18, 0))
    b = world["WILD"]
    b[-1] = b[-1] | {"c": 1.0, "v": 1.0}
    k = newshares.check("WILD", EVENING)
    assert k["wild"] and k["price"] > 15


def test_a_range_of_exactly_the_least_is_traded(world, monkeypatch):
    """min_range_pct is the smallest range that is traded, not the largest that is not: the config, the test of the rule and the code must mean the same."""
    for rng, n in ((25, 0), (26, 1)):
        monkeypatch.setattr(newshares, "check", lambda tk, *a, **k: {"wild": True, "swing": 9.4, "range": rng, "dv": 9e7, "price": 20})
        item("WILD", "S-1")
        assert len(newshares.run()) == n, rng


def test_the_rule_can_be_turned_off(world, monkeypatch):
    """enabled: false in config/strategy.yaml must stop it."""
    monkeypatch.setattr(newshares, "_cfg", lambda _was=newshares._cfg: _was() | {"enabled": False})
    item("WILD", "S-1")
    assert newshares.run() == [] and theses() == []
