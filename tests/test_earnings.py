"""Company reports: the bet begins right before the report and ends after it, is small, and is measured against how far this share usually moves."""
import datetime as dt
from types import SimpleNamespace

import pytest

from tradebot import db, earnings, execution, ledger, recorder, simbroker
from tradebot.brain import Check

D = dt.date


def call(**x):
    return earnings.EarningsCall(**dict(stance="beat", guidance="raise", eps_mid=1.2, eps_consensus=1.0, expected_reaction_pct=20.0, confidence=.7, trade_idea="shares", summary="bookings grow faster",
                                        kpis=[earnings.KPI(name="bookings", ours_low=1600, ours_mid=1900, ours_high=2000, consensus=1500, evidence="x")],
                                        checks=[Check(name="noticed", verdict="pass", reasoning="")]) | x)


@pytest.mark.parametrize("event, time, first, out", [
    (D(2027, 2, 4), "time-after-hours", D(2027, 2, 4), D(2027, 2, 8)),            # Thursday evening: bought that morning, one full day of trading on it, sold on Monday
    (D(2027, 2, 4), "time-pre-market", D(2027, 2, 3), D(2027, 2, 5)),
    (D(2027, 2, 1), "time-pre-market", D(2027, 1, 29), D(2027, 2, 2)),            # Monday morning: bought on Friday
    (D(2027, 1, 19), "time-pre-market", D(2027, 1, 15), D(2027, 1, 20)),          # the 18th is a holiday
    (D(2027, 2, 4), "time-not-supplied", D(2027, 2, 3), D(2027, 2, 8)), (D(2027, 2, 4), None, D(2027, 2, 3), D(2027, 2, 8))])
def test_the_bet_begins_at_the_last_opening_before_the_report(event, time, first, out):
    assert earnings.trade_days(event, time) == (first, out)


def test_the_usual_move_is_read_from_the_last_four_quarters(monkeypatch):
    c = [100.0]
    for i in range(252):
        c.append(c[-1] * (1 + {30: .10, 95: -.20, 160: .30, 220: -.12}.get(i, .001)))
    monkeypatch.setattr(earnings.market, "bars", lambda s, r: [{"c": x} for x in c])
    assert earnings.usual_move("X")["implied_move_pct"] == 18.0
    monkeypatch.setattr(earnings.market, "bars", lambda s, r: [{"c": x} for x in c[:150]])          # a young listing
    assert earnings.usual_move("X") is None
    monkeypatch.setattr(earnings.market, "bars", lambda s, r: 1 / 0)
    assert earnings.usual_move("X") is None


@pytest.mark.parametrize("change, implied, tier", [({}, 18, "small"), ({"expected_reaction_pct": 40.0, "confidence": .95}, 18, "small"), ({}, 23, "watch"), ({}, None, "watch"),
                                                   ({"confidence": .55}, 18, "watch"), ({"stance": "no_view"}, 18, "watch"), ({"expected_reaction_pct": -20.0}, 18, "small"),
                                                   ({"checks": [Check(name="noticed", verdict="fail", reasoning="")]}, 18, "watch")])
def test_no_bet_without_knowing_what_is_usual_and_never_a_big_one(change, implied, tier):
    assert earnings._tier(call(**change), implied) == tier


def test_the_promise_names_the_number_on_which_we_differ_most():
    p = earnings._promise("RBLX", call(), D(2027, 2, 4))
    assert p == {"should": "RBLX's report of 2027-02-04 shows bookings above 1500, which is what others expect (we say 1900)", "by": "2027-02-04", "p_happens": .7}
    assert "earnings per share above 1," in earnings._promise("X", call(kpis=[]), D(2027, 2, 4))["should"]
    assert earnings._promise("X", call(expected_reaction_pct=-9.0), D(2027, 2, 4)) == {}                   # it expects a fall on better numbers: nothing to hold it to


def test_an_empty_calendar_is_no_quiet_month(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/e.db")
    monkeypatch.setattr(earnings, "load_yaml", lambda f: {"core": {"RBLX": {}}})
    monkeypatch.setattr(earnings.httpx, "get", lambda *a, **k: 1 / 0)
    with pytest.raises(RuntimeError):
        earnings.calendar()
    row = {"symbol": "RBLX", "time": "time-after-hours", "epsForecast": "1", "noOfEsts": "9", "fiscalQuarterEnding": "Dec/2026", "lastYearEPS": "0"}
    monkeypatch.setattr(earnings.httpx, "get", lambda *a, **k: SimpleNamespace(json=lambda: {"data": {"rows": [row]}}))
    assert list(earnings.calendar()) == ["RBLX"]
    monkeypatch.setattr(earnings.httpx, "get", lambda *a, **k: 1 / 0)
    assert list(earnings.calendar()) == ["RBLX"]                       # kept for the day


@pytest.fixture
def desk(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/e.db")
    s = SimpleNamespace(now=dt.datetime(2027, 1, 29, 6, 0), cal={"RBLX": {"date": "2027-02-04", "time": "time-after-hours"}}, asked=[], proposed=[], call=call())

    class Day(dt.date):
        @classmethod
        def today(cls):
            return dt.date(s.now.year, s.now.month, s.now.day)
    fake = SimpleNamespace(**{k: getattr(dt, k) for k in ("datetime", "timedelta", "time", "UTC")}, date=Day)
    monkeypatch.setattr(earnings, "dt", fake)
    monkeypatch.setattr(earnings, "utcnow", lambda: s.now)
    monkeypatch.setattr(earnings, "calendar", lambda: s.cal)
    monkeypatch.setattr(earnings, "_predict", lambda *a: s.asked.append(a[0]) or (s.call, "note", {"implied_move_pct": 18.0}))
    monkeypatch.setattr(earnings, "_score", lambda *a: None)
    monkeypatch.setattr(earnings, "profile_context", lambda t: "")
    monkeypatch.setattr("tradebot.budget.left", lambda *a: 9.0)
    monkeypatch.setattr("tradebot.telegram.send", lambda *a, **k: None)
    monkeypatch.setattr(simbroker, "session_start", lambda sym, now=None: dt.datetime.combine(s.now.date(), dt.time(14, 30)))
    monkeypatch.setattr(recorder, "on_earnings_call", lambda i: None)
    monkeypatch.setattr(recorder, "on_thesis", lambda i: None)
    monkeypatch.setattr(execution, "propose", s.proposed.append)
    return s


def days(desk, *at):
    out = []
    for t in at:
        desk.now = t
        earnings.run_protocol()
        out.append(len(desk.proposed))
    return out


def test_the_order_goes_in_on_the_morning_before_the_report_and_only_once(desk):
    t = lambda d, h=6: dt.datetime(2027, 2, d, h, 0) if d < 20 else dt.datetime(2027, 1, d, h, 0)
    assert days(desk, t(20), t(29), t(30), t(1), t(2), t(3)) == [0] * 6 and desk.asked == ["RBLX"]           # opened, predicted once, waiting; frozen on the 3rd
    assert days(desk, t(4), t(4, 9)) == [1, 1]
    with db.session() as s:
        th = s.scalars(db.select(db.Thesis)).one()
        assert (th.tier, th.direction, th.meta["enter"], th.meta["out"], th.meta["source"]) == ("small", "long", "next_open", "2027-02-08", "earnings")
        assert th.meta["claim"]["by"] == "2027-02-04" and s.scalars(db.select(db.Prediction)).one().stage == "frozen"


def test_a_start_after_the_opening_does_not_buy_behind_the_report(desk):
    assert days(desk, dt.datetime(2027, 1, 29, 5), dt.datetime(2027, 1, 29, 6), dt.datetime(2027, 2, 4, 15, 0), dt.datetime(2027, 2, 5, 6, 0)) == [0] * 4


def test_a_prediction_made_on_the_very_morning_still_trades(desk):
    assert days(desk, dt.datetime(2027, 2, 4, 5), dt.datetime(2027, 2, 4, 6)) == [0, 1]


def test_what_is_only_watched_makes_no_order(desk):
    desk.call = call(confidence=.5)
    assert days(desk, dt.datetime(2027, 1, 29, 5), dt.datetime(2027, 1, 29, 6), dt.datetime(2027, 2, 4, 6)) == [0] * 3
