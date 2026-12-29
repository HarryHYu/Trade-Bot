"""Mistakes in hkunlock.py that no test noticed (mutation testing, 29 December 2026). Each test says what would have gone wrong."""
import datetime as dt
from zoneinfo import ZoneInfo

from test_hkunlock import bars, desk, report, seen, theses  # noqa: F401  (desk is the fixture)

from tradebot import hkunlock

HK = ZoneInfo("Asia/Hong_Kong")


def test_a_share_with_a_few_days_of_prices_is_not_judged(desk):
    """After a long halt a share has hardly any prices: an average over them is not its usual turnover."""
    desk.bars["6082.HK"] = bars(n=24)
    assert hkunlock.run() == [] and seen() == {}
    desk.bars["6082.HK"] = bars(n=25)
    assert len(hkunlock.run()) == 1


def test_the_warning_ends_with_the_trade(desk):
    """Nobody buys the share from the evening of the decision to the opening at which the short leaves, and then everybody may."""
    assert len(hkunlock.run()) == 1
    for day, on in ((dt.date(2026, 12, 28), False), (dt.date(2026, 12, 29), True), (dt.date(2027, 1, 7), True), (dt.date(2027, 1, 8), False)):
        desk.now = dt.datetime.combine(day, dt.time(12), HK)
        assert bool(hkunlock.flag("6082.HK")) is on, day


def test_before_a_long_weekend_it_waits_for_the_last_evening(desk):
    """Free on Wednesday 6 January, shorted at the opening of Monday the 4th: decided on Sunday evening, not on Thursday before New Year. Fees and news of three more days would be missing."""
    desk.report = report(("06082", "Shanghai Biren Technology Co., Ltd.- H shares", dt.date(2026, 1, 6), 9.7e8))
    desk.now = dt.datetime(2026, 12, 31, 20, 0, tzinfo=HK)
    assert hkunlock.run() == []
    desk.now = dt.datetime(2027, 1, 3, 20, 0, tzinfo=HK)
    assert len(hkunlock.run()) == 1


def test_the_rule_can_be_turned_off(desk, monkeypatch):
    """enabled: false in config/strategy.yaml must stop it."""
    monkeypatch.setattr(hkunlock, "_cfg", lambda _was=hkunlock._cfg: _was() | {"enabled": False})
    assert hkunlock.run() == [] and theses() == [] and desk.asked == []
