"""What an independent review proved on 29 December 2026 about bets on company reports: the hour or the day changes, the calendar is silent, the report is out already. Clock, prices and models are
fakes; order, fill and sale are the real ones."""
import datetime as dt
from types import SimpleNamespace

import pytest

from tradebot import db, earnings, execution, ledger, recorder, simbroker

from test_earnings import call, days, desk  # noqa: F401
from test_pipeline import _thesis, world  # noqa: F401

REAL_CAL, REAL_PREDICT, REAL_OPEN, REAL_START = earnings.calendar, earnings._predict, simbroker.market_open, simbroker.session_start
T = dt.datetime
ROW = {"date": "2027-02-04", "time": "time-after-hours"}


def test_a_day_the_calendar_is_silent_does_not_take_the_bet_back(desk, monkeypatch, caplog):
    monkeypatch.setattr(earnings, "calendar", REAL_CAL)
    monkeypatch.setattr(earnings, "load_yaml", lambda f: {"core": {"RBLX": {"type": "x"}}})
    broken = [False]
    dead = [False]
    def get(url, params, **k):
        if dead[0] or broken[0] and params["date"] == "2027-02-04":
            raise OSError
        return SimpleNamespace(json=lambda: {"data": {"rows": [{"symbol": "RBLX", "time": "time-after-hours"}] if params["date"] == "2027-02-04" else []}})
    monkeypatch.setattr(earnings.httpx, "get", get)
    days(desk, T(2027, 1, 14, 5), T(2027, 1, 29, 6), T(2027, 2, 3, 6))
    broken[0] = True
    assert desk.asked == ["RBLX"]
    assert days(desk, T(2027, 2, 4, 6), T(2027, 2, 4, 12)) == [1, 1] and "did not answer" not in caplog.text
    dead[0] = True                                                # not a single day answers: said aloud, and what is on file goes on
    assert days(desk, T(2027, 2, 4, 13)) == [1] and "did not answer for a single day; going on with the 1 reports on file" in caplog.text


@pytest.mark.parametrize("opened_as", ["time-not-supplied", "time-pre-market"])
def test_the_hour_the_calendar_said_last_counts_for_the_score(desk, monkeypatch, opened_as):
    desk.cal = {"RBLX": ROW | {"time": opened_as}}
    days(desk, T(2027, 1, 14, 6), T(2027, 1, 28, 6))
    desk.cal = {"RBLX": ROW}             # Nasdaq learns the hour
    assert days(desk, T(2027, 2, 4, 6)) == [1]
    bars = [{"t": T(2027, 2, d, 14, 30), "c": c} for d, c in ((2, 100.0), (3, 100.0), (4, 109.0), (5, 100.28))]   # +9% before the report, -8% on it
    monkeypatch.setattr(earnings.market, "bars", lambda s, r: [b for b in bars if b["t"].date() < desk.now.date()])
    monkeypatch.setattr(earnings, "_score", desk.score)
    monkeypatch.setattr(recorder, "on_earnings_scored", lambda i: None)
    monkeypatch.setattr(earnings, "append_lesson", lambda *a, **k: None)
    said = earnings.Actual(reported=True, eps=1.3, kpis={}, guidance="raise", reaction_pct=-8.0, notes="")
    monkeypatch.setattr(earnings, "claude", lambda: SimpleNamespace(research=lambda *a, **k: "note", parse=lambda *a, **k: said.model_copy()))
    desk.cal = {}
    days(desk, *(T(2027, 2, d, 6) for d in range(5, 9)))
    with db.session() as s:
        p = s.scalars(db.select(db.Prediction)).one()
        assert p.score["actual_reaction"] == -8.0


@pytest.mark.parametrize("hour, at", [("time-after-hours", T(2027, 2, 4, 22, 5)), ("time-pre-market", T(2027, 2, 4, 12, 0)), ("time-pre-market", T(2027, 2, 4, 18, 5))])
def test_no_forecast_once_the_report_may_be_out(desk, hour, at):
    desk.cal = {"RBLX": ROW | {"time": hour}}
    days(desk, T(2027, 1, 14, 6))
    assert desk.asked == []
    days(desk, at)               # the server was down (or the model failed) until now; XOM reports at 06:30 New York = 11:30 UTC
    assert desk.asked == []


def test_a_report_that_came_earlier_is_measured_on_its_own_day(desk, monkeypatch):
    desk.cal = {"RBLX": ROW | {"date": "2027-02-09"}}
    days(desk, T(2027, 1, 20, 6), T(2027, 2, 3, 6), T(2027, 2, 4, 6))
    desk.cal = {}                        # it reported on the evening of the 4th; from the 5th on no day of the calendar shows it
    px = {3: 100., 4: 100., 5: 80., 8: 80., 9: 80., 10: 82.4}
    monkeypatch.setattr(earnings.market, "bars", lambda s, r: [{"t": T(2027, 2, d, 14, 30), "c": c} for d, c in px.items() if d < desk.now.day])
    monkeypatch.setattr(earnings, "_score", desk.score)
    monkeypatch.setattr(recorder, "on_earnings_scored", lambda i: None)
    monkeypatch.setattr(earnings, "append_lesson", lambda *a, **k: None)
    said = earnings.Actual(reported=True, eps=1.3, kpis={}, guidance="cut", reaction_pct=-18.0, notes="", report_date="2027-02-04", report_time="after-hours")
    monkeypatch.setattr(earnings, "claude", lambda: SimpleNamespace(research=lambda *a, **k: "note", parse=lambda *a, **k: said.model_copy()))
    days(desk, *(T(2027, 2, d, 6) for d in range(5, 13)))
    with db.session() as s:
        p = s.scalars(db.select(db.Prediction)).one()
        assert p.score["actual_reaction"] == -20.0


def test_no_move_is_read_when_the_day_itself_has_no_price(monkeypatch):
    mk = lambda **b: [{"t": T(2027, 2, int(k[1:]), 14, 30), "c": c} for k, c in b.items()]
    monkeypatch.setattr(earnings.market, "bars", lambda s, r: mk(d2=100., d3=100., d5=112.))      # Thursday the 4th is missing (reported before the opening, +4% that day)
    pre = earnings.reaction("X", dt.date(2027, 2, 4), "time-pre-market")
    monkeypatch.setattr(earnings.market, "bars", lambda s, r: mk(d3=100., d5=80., d8=81.6))       # reported on the evening of the 4th, fell 20% on the 5th
    post = earnings.reaction("X", dt.date(2027, 2, 4), "time-after-hours")
    assert pre is None and post is None


def test_the_dear_note_is_paid_once_when_taking_it_apart_fails(desk, monkeypatch):
    paid = []
    def parse(*a, **k): raise ValueError("cut off")
    monkeypatch.setattr(earnings, "_predict", REAL_PREDICT)
    monkeypatch.setattr(earnings, "implied_move", lambda *a: {"implied_move_pct": 18.0})
    monkeypatch.setattr(earnings, "ensure_security", lambda *a: None)
    monkeypatch.setattr(earnings.market, "snapshot", lambda s: {})
    monkeypatch.setattr(earnings, "claude", lambda: SimpleNamespace(research=lambda *a, **k: paid.append(1) or "note", parse=parse))
    days(desk, T(2027, 1, 14, 6), *(T(2027, m, d, h) for m, d in ((1, 28), (1, 29), (1, 30), (1, 31), (2, 1), (2, 2), (2, 3), (2, 4)) for h in (6, 12)))
    assert len(paid) == 1


def test_no_model_is_paid_while_the_prices_are_missing(desk, monkeypatch):
    paid = []
    days(desk, T(2027, 2, 4, 6))
    monkeypatch.setattr(earnings, "_score", desk.score)
    said = earnings.Actual(reported=True, eps=1.3, kpis={}, guidance="raise", reaction_pct=None, notes="")
    monkeypatch.setattr(earnings, "claude", lambda: SimpleNamespace(research=lambda *a, **k: paid.append(1) or "note", parse=lambda *a, **k: said.model_copy()))
    monkeypatch.setattr(earnings, "reaction", lambda *a: None)
    days(desk, *(T(2027, 2, d, h) for d in range(8, 13) for h in (6, 12)))
    assert not paid


@pytest.fixture
def life(world, monkeypatch):
    s = SimpleNamespace(now=T(2027, 1, 29, 6), cal={}, prices=world[1], call=call(), asked=[])
    s.prices.update(RBLX=100.0, XOM=100.0, **{"7203.T": 100.0, "2330.TW": 100.0, "EQNR.OL": 100.0})
    class Day(dt.date):
        @classmethod
        def today(cls): return dt.date(s.now.year, s.now.month, s.now.day)
    monkeypatch.setattr(earnings, "dt", SimpleNamespace(**{k: getattr(dt, k) for k in ("datetime", "timedelta", "time", "UTC")}, date=Day))
    for m in (earnings, execution, simbroker): monkeypatch.setattr(m, "utcnow", lambda: s.now)
    aware = lambda: s.now.replace(tzinfo=dt.UTC)
    monkeypatch.setattr(simbroker, "market_open", lambda sym="SPY", now=None: REAL_OPEN(sym, now or aware()))
    monkeypatch.setattr(simbroker, "session_start", lambda sym, now=None: REAL_START(sym, now or aware()))
    monkeypatch.setattr(earnings, "calendar", lambda: s.cal)
    monkeypatch.setattr(earnings, "_predict", lambda *a: s.asked.append(a[0]) or (s.call, "note", {"implied_move_pct": 18.0}))
    monkeypatch.setattr(earnings, "_score", lambda *a: None)
    monkeypatch.setattr(earnings, "profile_context", lambda t: "")
    monkeypatch.setattr("tradebot.budget.left", lambda *a: 9.0)
    monkeypatch.setattr(recorder, "on_earnings_call", lambda i: None)
    monkeypatch.setattr(recorder, "on_thesis", lambda i: None)
    monkeypatch.setattr("tradebot.telegram.send_later", lambda *a, **k: None)
    monkeypatch.setattr("tradebot.facts.no_buy", lambda t: [])
    stamped = set()
    def stamp():
        with db.session() as x:                     # rows get the real clock's time otherwise
            for table, field in ((db.Proposal, "created_at"), (db.Thesis, "opened_at")):
                for r in x.scalars(db.select(table)):
                    if (table, r.id) not in stamped:
                        stamped.add((table, r.id))
                        setattr(r, field, s.now)
    s.stamp = stamp
    def report(*at):
        s.now = T(2027, *at); earnings.run_protocol(); stamp()
    def trade(*at):
        s.now = T(2027, *at)
        for f in (execution.sync_fills, execution.manage_exits, execution.execute_approved, execution.sync_fills): f()
        with db.session() as x:
            return [(p.id, p.state, str(p.hold_until), p.exit_reason, p.note) for p in x.scalars(db.select(db.Proposal))]
    s.report, s.trade = report, trade
    return s


def test_shares_we_hold_follow_a_new_hour(life):
    life.cal = {"RBLX": {"date": "2027-02-04", "time": "time-pre-market"}}
    life.report(1, 14, 6); life.report(2, 3, 6)
    assert life.trade(2, 3, 14, 31)[0][1] == "filled"
    life.cal = {"RBLX": {"date": "2027-02-04", "time": "time-after-hours"}}       # corrected overnight
    life.report(2, 4, 6); life.report(2, 4, 12)
    b = life.trade(2, 5, 14, 30)
    assert b[0][1] == "filled" and life.trade(2, 8, 14, 30)[0][1:4:2] == ("closed", "time_stop")


@pytest.mark.parametrize("new", [{"date": "2027-02-09", "time": "time-after-hours"}, {"date": "2027-02-11", "time": "time-pre-market"}])
def test_shares_we_hold_wait_for_a_report_that_is_put_off(life, new):
    life.cal = {"RBLX": {"date": "2027-02-08", "time": "time-pre-market"}}        # Monday before the opening: bought on Friday
    life.report(1, 28, 6)
    life.report(2, 5, 6)
    assert life.trade(2, 5, 14, 31)[0][1] == "filled"
    life.cal = {"RBLX": new}                                                       # seen on Saturday
    life.report(2, 6, 6)
    life.report(2, 9, 6)
    life.trade(2, 9, 14, 30)
    life.report(2, 10, 6)
    assert [p[1] for p in life.trade(2, 10, 20, 0)] == ["filled"]
    assert life.trade(2, 11 if "after" in new["time"] else 12, 14, 30)[0][1:4:2] == ("closed", "time_stop")


def test_an_order_still_waiting_is_withdrawn_when_the_report_is_put_off(life):
    life.cal = {"RBLX": ROW}
    life.report(1, 28, 6)
    life.report(2, 4, 6)
    life.cal = {"RBLX": {"date": "2027-02-09", "time": "time-after-hours"}}       # seen at noon, before the opening
    life.report(2, 4, 12)
    assert [(p[1], p[4]) for p in life.trade(2, 4, 14, 31)] == [("canceled", "the report was put on another day or hour")]
    life.report(2, 9, 6)
    assert [p[1] for p in life.trade(2, 9, 14, 31)] == ["canceled", "filled"] and life.asked == ["RBLX"]


@pytest.mark.parametrize("bought", [True, False])
def test_our_promise_moves_with_the_report(life, monkeypatch, tmp_path, bought):
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path)
    life.cal = {"RBLX": ROW}
    life.report(2, 4, 6)
    if bought:
        assert life.trade(2, 4, 14, 31)[0][1] == "filled"
    said = {"should": "RBLX's report of 2027-02-04 shows bookings above 5, which is what others expect (we say 6)", "by": "2027-02-04", "p_happens": .6}
    ledger.save("leads", [dict(id=f"L{n}", ticker="RBLX", stance="long", flagged="2027-02-03", thesis_id=n) | said for n in (1, 2)])
    with db.session() as x:
        th = x.get(db.Thesis, 1)
        th.meta = th.meta | {"claim": said}
    life.cal = {"RBLX": {"date": "2027-02-11", "time": "time-after-hours"}}
    life.report(2, 4, 19)
    mine, other = ledger.load("leads")
    assert other["by"] == "2027-02-04" and "2027-02-04" in other["should"]
    assert mine["by"] == ("2027-02-11" if bought else "") and ("report of 2027-02-11" in mine["should"]) == bought          # withdrawn: the bet is made again, with a promise of its own
    assert [l["id"] for l in ledger.due("2027-02-10")] == ["L2"] and "we say" not in ledger.event(mine)
    with db.session() as x:
        claim = x.get(db.Thesis, 1).meta["claim"]
        assert (claim["by"] == "2027-02-11" and "2027-02-11" in claim["should"]) == bought


def _approved(life, sym, made):
    life.now = made
    tid = _thesis(sym, source="insiders", enter="next_open")
    with db.session() as x: x.get(db.Thesis, tid).opened_at = made
    [pid] = execution.propose_for_thesis(tid)
    with db.session() as x: x.get(db.Proposal, pid).created_at = made

@pytest.mark.parametrize("sym, made, opens", [("7203.T", T(2027, 4, 30, 7), (5, 6, 0, 1)), ("2330.TW", T(2027, 2, 1, 6), (2, 11, 1, 1)), ("EQNR.OL", T(2027, 3, 24, 13), (3, 30, 7, 1))])
def test_an_order_made_before_a_long_holiday_lives_to_its_opening(life, monkeypatch, sym, made, opens):
    monkeypatch.setattr("tradebot.execution._chasing_now", lambda br, p: None)
    _approved(life, sym, made)
    t = made
    while t < T(2027, *opens) - dt.timedelta(minutes=5):
        assert not REAL_OPEN(sym, t.replace(tzinfo=dt.UTC)), t
        t += dt.timedelta(minutes=30)
    r = life.trade(*opens)
    assert r[0][1] == "filled"


def test_an_order_nobody_fills_still_goes_after_five_days(life):
    _approved(life, "RBLX", T(2027, 2, 1, 6))                    # Monday
    assert not execution._stale("RBLX", T(2027, 2, 1, 6))
    life.now = T(2027, 2, 6, 5)
    assert not execution._stale("RBLX", T(2027, 2, 1, 6))
    life.now = T(2027, 2, 6, 7)
    assert execution._stale("RBLX", T(2027, 2, 1, 6))


def test_a_bet_that_was_stopped_is_not_made_twice(life, monkeypatch, tmp_path):
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path)
    monkeypatch.setattr(execution, "_chasing_now", lambda br, p: None)
    life.cal = {"RBLX": ROW | {"time": "time-not-supplied"}}
    life.report(1, 28, 6)
    life.report(2, 3, 6)
    life.trade(2, 3, 14, 31)
    life.prices["RBLX"] = 70.0
    assert life.trade(2, 3, 16, 0)[0][1] == "closed"
    ledger.save("leads", [dict(id="L1", ticker="RBLX", stance="long", flagged="2027-02-03", thesis_id=1, should="RBLX's report of 2027-02-04 shows bookings above 5", by="2027-02-04", p_happens=.6)])
    life.cal = {"RBLX": ROW}                                                       # now they say at which hour
    life.report(2, 4, 6)
    assert len(life.trade(2, 4, 14, 31)) == 1 and [l["id"] for l in ledger.due("2027-02-04")] == ["L1"]
    life.cal = {"RBLX": ROW | {"date": "2027-02-11"}}
    life.report(2, 4, 19)
    life.report(2, 11, 6)
    assert len(life.trade(2, 11, 14, 31)) == 1 and ledger.load("leads")[0]["by"] == "2027-02-11"


def test_a_withdrawn_bet_without_an_order_is_not_ordered_later(life, monkeypatch, tmp_path):
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path)
    monkeypatch.setattr(execution, "_chasing_now", lambda br, p: None)
    real = execution._propose
    life.cal = {"RBLX": ROW}
    life.report(1, 28, 6)
    monkeypatch.setattr(execution, "_propose", lambda t: 1 / 0)                     # no prices this morning
    life.report(2, 4, 6)
    ledger.save("predictions", [dict(id=n, thesis_id=n, status="open", question="?", resolve_by="2027-02-09") for n in (1, 2)])
    with db.session() as x:
        assert db.rules_todo(x) == {"1": 1}
    life.cal = {"RBLX": ROW | {"date": "2027-02-18"}}
    life.report(2, 4, 12)
    monkeypatch.setattr(execution, "_propose", real)
    execution.retry_orders()
    assert life.trade(2, 4, 14, 31) == [] and [p["status"] for p in ledger.load("predictions")] == ["withdrawn", "open"]
    life.report(2, 18, 6)
    assert [p[1] for p in life.trade(2, 18, 14, 31)] == ["filled"]


def test_a_note_for_the_old_day_is_not_used_for_the_new_one(desk, monkeypatch):
    paid, broken = [], [True]
    monkeypatch.setattr(earnings, "_predict", REAL_PREDICT)
    monkeypatch.setattr(earnings, "implied_move", lambda *a: {"implied_move_pct": 18.0})
    monkeypatch.setattr(earnings, "ensure_security", lambda *a: None)
    monkeypatch.setattr(earnings.market, "snapshot", lambda s: {})
    monkeypatch.setattr(earnings, "claude", lambda: SimpleNamespace(research=lambda *a, **k: paid.append(desk.now) or "note", parse=lambda *a, **k: 1 / 0 if broken[0] else call()))
    days(desk, T(2027, 1, 14, 6), T(2027, 1, 29, 6), T(2027, 1, 29, 12))
    assert len(paid) == 1
    desk.cal, broken[0] = {"RBLX": ROW | {"date": "2027-03-10"}}, False
    days(desk, T(2027, 1, 30, 6), T(2027, 3, 4, 6), T(2027, 3, 4, 12))
    assert len(paid) == 2


def test_a_report_that_never_came_is_not_looked_for_for_ever(desk, monkeypatch):
    paid = []
    days(desk, T(2027, 1, 29, 6), T(2027, 2, 4, 6))
    monkeypatch.setattr(earnings, "_score", desk.score)
    monkeypatch.setattr(earnings, "reaction", lambda *a: 1.0)
    said = earnings.Actual(reported=False, eps=None, kpis={}, guidance="unknown", reaction_pct=None, notes="")
    monkeypatch.setattr(earnings, "claude", lambda: SimpleNamespace(research=lambda *a, **k: paid.append(desk.now.day) or "n", parse=lambda *a, **k: said.model_copy()))
    desk.cal = {}
    days(desk, *(T(2027, 2, d, h) for d in range(5, 20) for h in (6, 12)))
    assert paid == [8, 8, 9, 9, 10, 10, 11, 11]
    desk.cal = {"RBLX": ROW | {"date": "2027-03-10"}}                              # it has a day again: looked for again
    days(desk, T(2027, 2, 21, 6), T(2027, 3, 12, 6))
    assert paid[8:] == [12]
