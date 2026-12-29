"""Mistakes in inbox.py that no test noticed (mutation testing, 29 December 2026). Each test says what would have gone wrong."""
import pathlib

import pytest
import yaml
from test_inbox import _good, box  # noqa: F401  (box is the fixture)

from tradebot import db


@pytest.fixture
def rules(monkeypatch):
    """The real rules: `box` has moved to an empty folder, where the program finds no config."""
    from tradebot import config
    real = yaml.safe_load((pathlib.Path(__file__).parent.parent / "config" / "strategy.yaml").read_text())
    real["hk_dividend"]["trade"] = True            # it only watches today; the day it trades this counts
    monkeypatch.setattr(config, "load_yaml", lambda name: real)


def test_a_rule_that_is_long_is_not_handed_in_as_a_short(box, rules):
    """A Hong Kong dividend is a purchase. Handed in as a short it would sell what the rule buys."""
    put, said = box
    assert len(put("a", _good(rule="hk_dividend", tier="small"))) == 1
    assert put("b", _good(ticker="AAPL", rule="hk_dividend", direction="short")) == [] and "is a long" in said[-1]


@pytest.mark.parametrize("rule, way", [("fund_rights", "short"), ("special_dividend", "long")])
def test_a_rule_that_ends_on_a_day_does_not_start_without_it(box, rules, rule, way):
    """A fund's offer and a special dividend end on a day that only the file can know: five sessions by default would sell before the day, or hold the share past it."""
    put, said = box
    assert put("a", _good(rule=rule, direction=way, tier="small")) == [] and "needs time_stop_days" in said[-1]
    [tid] = put("b", _good(rule=rule, direction=way, tier="small", time_stop_days=12))
    with db.session() as s:
        assert s.get(db.Thesis, tid).meta["time_stop_days"] == 12
