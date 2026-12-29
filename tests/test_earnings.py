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
    assert p == {"should": "RBLX's report of 2027-02-04 shows bookings above 1,500, which is what others expect (we say 1,900)", "by": "2027-02-04", "p_happens": .7}
    assert "earnings per share above 1," in earnings._promise("X", call(kpis=[]), D(2027, 2, 4))["should"]
    assert earnings._promise("X", call(expected_reaction_pct=-9.0), D(2027, 2, 4)) == {}                   # it expects a fall on better numbers: nothing to hold it to


def test_an_empty_calendar_is_no_quiet_month(tmp_path, monkeypatch, caplog):
    db.init_db(f"sqlite:///{tmp_path}/e.db")
    monkeypatch.setattr(earnings, "load_yaml", lambda f: {"core": {"RBLX": {}}})
    monkeypatch.setattr(earnings.httpx, "get", lambda *a, **k: 1 / 0)
    assert earnings.calendar() == {} and "did not answer for a single day" in caplog.text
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
    s.score = earnings._score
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
    assert days(desk, dt.datetime(2027, 2, 4, 6), dt.datetime(2027, 2, 4, 12)) == [1, 1] and desk.asked == ["RBLX"]


def test_what_is_only_watched_makes_no_order(desk):
    desk.call = call(confidence=.5)
    assert days(desk, dt.datetime(2027, 1, 29, 5), dt.datetime(2027, 1, 29, 6), dt.datetime(2027, 2, 4, 6)) == [0] * 3


def test_the_daily_run_comes_before_new_york_opens(tmp_path, monkeypatch):
    """By the owner's clock it came at 19:00 UTC, after the opening, and no bet would ever have been made."""
    from apscheduler.schedulers.blocking import BlockingScheduler
    from tradebot import brain, explore, main, telegram
    db.init_db(f"sqlite:///{tmp_path}/m.db")
    got = []
    class S(BlockingScheduler):
        def start(self): got.append(self)
    monkeypatch.setattr(main, "BlockingScheduler", S)
    monkeypatch.setattr(telegram, "start_listener", lambda: None)
    monkeypatch.setattr(telegram, "send_later", lambda *a, **k: None)
    for m in (explore, brain, execution):
        monkeypatch.setattr(m, "recover", lambda: None)
    main.run()
    ways = [j.trigger for j in got[0].get_jobs() if j.name == "run_protocol" and type(j.trigger).__name__ == "CronTrigger"]
    for now in (dt.datetime(2027, 2, 4, tzinfo=dt.UTC), dt.datetime(2027, 7, 29, tzinfo=dt.UTC)):
        assert [t.get_next_fire_time(None, now).astimezone(dt.UTC).hour for t in ways] == [6]
        assert [t.get_next_fire_time(None, now + dt.timedelta(hours=7)).astimezone(dt.UTC).hour for t in ways] == [12]


def test_one_day_that_did_not_answer_is_asked_again(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/e.db")
    day = next(d for i in range(5) if (d := dt.date.today() + dt.timedelta(days=i)).weekday() < 5).isoformat()
    monkeypatch.setattr(earnings, "load_yaml", lambda f: {"core": {"RBLX": {}}})
    broken = [True]
    def get(url, params, **k):
        if params["date"] == day and broken[0]:
            raise OSError
        return SimpleNamespace(json=lambda: {"data": {"rows": [{"symbol": "RBLX", "time": "time-after-hours"}] if params["date"] == day else []}})
    monkeypatch.setattr(earnings.httpx, "get", get)
    assert earnings.calendar() == {}
    broken[0] = False
    assert list(earnings.calendar()) == ["RBLX"]


@pytest.mark.parametrize("new, at", [("2027-02-04", dt.datetime(2027, 2, 4, 6)), ("2027-02-11", dt.datetime(2027, 2, 11, 6))])
def test_a_report_on_another_day_keeps_its_file_and_its_prediction(desk, new, at):
    desk.cal = {"RBLX": {"date": "2027-02-09", "time": "time-after-hours"}}
    assert days(desk, dt.datetime(2027, 1, 29, 6), dt.datetime(2027, 2, 2, 6), dt.datetime(2027, 2, 3, 6)) == [0] * 3 and desk.asked == ["RBLX"]
    desk.cal = {"RBLX": {"date": new, "time": "time-after-hours"}}
    assert days(desk, at) == [1] and desk.asked == ["RBLX"]
    with db.session() as s:
        assert str(s.scalars(db.select(db.Prediction)).one().event_date) == new and s.scalars(db.select(db.Thesis)).one().meta["first"] == new


def test_next_quarter_gets_a_file_of_its_own(desk):
    days(desk, dt.datetime(2027, 2, 4, 6))
    desk.cal = {"RBLX": {"date": "2027-05-06", "time": "time-after-hours"}}
    days(desk, dt.datetime(2027, 4, 20, 6))
    with db.session() as s:
        assert [str(p.event_date) for p in s.scalars(db.select(db.Prediction))] == ["2027-02-04", "2027-05-06"]


def test_two_runs_at_once_pay_and_bet_once(desk, monkeypatch):
    days(desk, dt.datetime(2027, 1, 13, 5))                 # the file is opened
    asked = []
    def predict(*a):
        asked.append(1)
        earnings.run_protocol()                             # the other job starts while this one is asking
        return desk.call, "note", {"implied_move_pct": 18.0}
    monkeypatch.setattr(earnings, "_predict", predict)
    assert days(desk, dt.datetime(2027, 2, 4, 6)) == [1] and asked == [1]


def test_scored_only_when_the_share_has_had_its_day(desk, monkeypatch):
    scored = []
    monkeypatch.setattr(earnings, "_score", lambda sym, p: scored.append(desk.now.day))
    days(desk, dt.datetime(2027, 2, 4, 6), *(dt.datetime(2027, 2, d, 6) for d in (5, 6, 7, 8)))      # Thursday evening: the share answers on Friday
    assert scored == [8]


def test_the_reaction_comes_from_the_prices(monkeypatch):
    bars = [{"t": dt.datetime(2027, 2, d, 14, 30), "c": c} for d, c in ((2, 90.0), (3, 100.0), (4, 104.0), (5, 83.2), (8, 80.0))]
    monkeypatch.setattr(earnings.market, "bars", lambda s, r: bars)
    assert [earnings.reaction("X", D(2027, 2, 4), t) for t in ("time-pre-market", "time-after-hours", "time-not-supplied", None)] == [4.0, -20.0, -20.0, -20.0]
    assert earnings.reaction("X", D(2027, 2, 8), "time-after-hours") is None              # its day is not over
    assert earnings.reaction("X", D(2027, 2, 8), "time-pre-market") == -3.85              # scored the next morning: there is one day of prices and no more
    monkeypatch.setattr(earnings.market, "bars", lambda s, r: 1 / 0)
    assert earnings.reaction("X", D(2027, 2, 4), None) is None


def test_held_through_the_report_with_a_stop_one_report_away():
    assert earnings._exits(18.0) == {"stop_pct": 18.0, "breakeven_at_r": 99, "trail_activate_r": 99, "target_r_min": 10}
    assert earnings._exits(1.7)["stop_pct"] == 5.0 and earnings._exits(90)["stop_pct"] == 60.0


def test_large_numbers_are_written_out():
    p = earnings._promise("RBLX", call(eps_mid=None, kpis=[earnings.KPI(name="bookings", ours_low=1, ours_mid=2.31e9, ours_high=3, consensus=2_104_500_000, evidence="")]), D(2027, 2, 4))
    assert "above 2,104,500,000, which is what others expect (we say 2,310,000,000)" in p["should"]


def test_a_forecast_is_scored_with_the_real_move_or_not_yet(desk, monkeypatch):
    days(desk, dt.datetime(2027, 2, 4, 6))
    monkeypatch.setattr(earnings, "_score", desk.score)
    monkeypatch.setattr(recorder, "on_earnings_scored", lambda i: None)
    monkeypatch.setattr(earnings, "append_lesson", lambda *a, **k: None)
    said = earnings.Actual(reported=True, eps=1.3, kpis={"bookings": 1800.0}, guidance="raise", reaction_pct=None, notes="")
    monkeypatch.setattr(earnings, "claude", lambda: SimpleNamespace(research=lambda *a, **k: "note", parse=lambda *a, **k: said.model_copy()))
    moves = [None]
    monkeypatch.setattr(earnings, "reaction", lambda *a: moves[0])
    def look():
        with db.session() as s:
            p = s.scalars(db.select(db.Prediction)).one()
            return p.stage, (p.score or {}).get("actual_reaction"), (p.score or {}).get("direction_right")
    days(desk, dt.datetime(2027, 2, 8, 6))
    assert look() == ("frozen", None, None)                 # no price anywhere: asked again tomorrow
    moves[0] = 12.5
    days(desk, dt.datetime(2027, 2, 9, 6))
    assert look() == ("scored", 12.5, True)
