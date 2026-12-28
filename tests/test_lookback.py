"""Every evening: why did the biggest movers move, could it have been known, and what did the desk have?"""
import datetime as dt
import json

import pytest

from tradebot import db, explore, feed, lookback, page
from tradebot.db import Decision, Item, Lead, Mission, kv_set, select, session, utcnow


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    db.init_db(f"sqlite:///{tmp_path}/l.db")


def _movers(day, *rows):
    with session() as s:
        kv_set(s, "scan_movers", json.dumps({"day": day, "movers": [{"symbol": a, "name": a + " Inc.", "day_pct": p, "five_day_pct": p} | ({"usual_pct": u[0]} if u else {}) for a, p, *u in rows]}))


def test_one_look_a_session_at_the_biggest_moves_only():
    assert lookback.run() == 0                                                 # no scan yet
    day = (utcnow().date() - dt.timedelta(days=1)).isoformat()
    _movers(day, *[(f"AA{chr(65 + i)}", 30 - i) for i in range(14)], ("CALM", 3.0))
    assert lookback.run() == 3 and lookback.run() == 0
    with session() as s:
        ms = list(s.scalars(select(Mission)))
    assert [len(m.seeds) for m in ms] == [4, 4, 4] and "CALM" not in str([m.seeds for m in ms]) and all(m.kind == "lookback" for m in ms)
    _movers((utcnow().date() - dt.timedelta(days=2)).isoformat(), ("JUMPY", 30.0, 15.0), ("QUIET", -6.0, 1.0), ("RARE", 12.0, 3.0), ("TINY", 4.0, .4))
    assert lookback.run() == 1                                                 # what is rare for this share, not what swings like that every week
    with session() as s:
        m = list(s.scalars(select(Mission)))[-1]
    assert m.seeds == ["QUIET", "RARE"] and "6 times its usual daily move" in m.brief
    _movers("2020-01-02", ("OLDY", 40.0))
    assert lookback.run() == 0                                                 # a list from before a long outage is not worked through


def test_the_answers_stand_beside_what_the_desk_had_and_reach_the_director(monkeypatch):
    day = utcnow().date() - dt.timedelta(days=1)
    before, after = (dt.datetime.combine(day, dt.time(h, 0)) for h in (9, 20))
    with session() as s:
        for t, at in (("KNEW", before), ("LATE", after)):
            i = Item(source="x", external_id=t, title=f"{t} story", observed_at=at)
            s.add(i)
            s.flush()
            s.add(Lead(item_id=i.id, theme=f"{t} theme", tickers=[t], created_at=at))
        s.add(Item(source="sec/8-K", external_id="p", title="Paper of PAPR", meta={"ticker": "PAPR"}, observed_at=before))
        m = Mission(kind="lookback", angle=f"Looking back at {day}: KNEW, LATE, PAPR", brief="b", seeds=["KNEW", "LATE", "PAPR"])
        s.add(m)
        s.flush()
        mid = m.id
    look = lambda sym, known, proof="", on="": dict(symbol=sym, reason="won a contract", first_public="26 Dec, https://a", known=known, proof=proof, stood_on=on, kind="big contract")
    seen = {}

    class Fake:
        def agent(self, purpose, model, system, task, *a, **k):
            seen.update(system=system, task=task, purpose=purpose)
            return "notes"

        def parse(self, purpose, model, system, notes, form, max_tokens=0):
            return form(shares=[look("KNEW", "EARLIER", "the ministry's list of 22 December", (day - dt.timedelta(days=2)).isoformat()), look("LATE", "NO"), look("$PAPR", "DATED", "a calendar without a date"), look("ELSE", "EARLIER", "somebody it met on the way")])
    monkeypatch.setattr(explore, "claude", lambda: Fake())
    monkeypatch.setattr(explore.cards, "take", lambda mid: pytest.fail("a look back brings no card"))
    explore.run_mission(mid)
    assert seen["system"] == lookback.SYSTEM and "MISSION" not in seen["task"] and seen["purpose"] == "explore"
    with session() as s:
        got = {d.ref: d.payload for d in s.scalars(select(Decision).where(Decision.kind == "looked_back"))}
    assert set(got) == {"KNEW", "LATE", "PAPR"}
    assert got["KNEW"]["had"].startswith("lead of") and got["LATE"]["had"] == "nothing" and got["PAPR"]["had"].startswith("only a paper")
    assert [got[x]["known"] for x in ("KNEW", "LATE", "PAPR")] == ["EARLIER", "NO", "NO"]               # without a date before that day nobody could have known; the reason was found all the same
    assert [x.split(",")[0] for x in lookback.lines()] == ["- KNEW"]           # only what could have been known, with a place
    monkeypatch.setattr(explore.depends, "alarms", lambda titles: [])
    text = explore._context()
    assert "WHAT WE SAW TOO LATE" in text and "ministry's list" in text
    late = "\n".join(page._late())
    assert "3 looked at in two weeks, a reason found for 3, and 1 could have been seen beforehand" in late and "**KNEW**" in late and "ministry's list" in late and "LATE" not in late and "None" not in late
    assert len(lookback.table()) == 3 and "Looking back" not in explore.recent_dossiers(utcnow() - dt.timedelta(days=1)) and not explore._stories()


def test_the_export_carries_the_table(monkeypatch):
    for n in ("merge_judgements", "auto_resolve"):
        monkeypatch.setattr(feed.ledger, n, lambda: None)
    monkeypatch.setattr(feed.ledger, "report", lambda: "r")
    assert json.loads(feed.bundle()["lookback.json"]) == []


def test_it_is_sent_before_newer_missions_and_after_what_is_due(monkeypatch):
    """Made in the evening, when the day's money is gone. Behind everything newer it waited its 24 hours and expired: seen on 28 December 2026."""
    sent = []
    monkeypatch.setattr(explore, "allowance_left", lambda: 1.0)
    monkeypatch.setattr(explore, "_pool", type("P", (), {"submit": lambda self, f, i: sent.append(i)})())
    with session() as s:
        s.add_all([Mission(kind=k, angle=k, brief="b", seeds=[]) for k in ("lookback", "event", "diary", "free", "lookup")])
        s.flush()
        kinds = {m.id: m.kind for m in s.scalars(select(Mission))}
    monkeypatch.setattr(explore, "get_settings", lambda: type("S", (), {"explorer_concurrency": 4})())
    assert explore.dispatch() == 4 and [kinds[i] for i in sent] == ["diary", "lookup", "lookback", "free"]
@pytest.mark.parametrize("known, on, n", [("EARLIER", "2026-12-23", True), ("EARLIER", "2026-12-24", False), ("LINKED", "", False), ("DATED", "October 2026", False), ("NO", "2026-12-20", False), ("DATED", None, False)])
def test_only_a_page_from_before_that_day_counts(known, on, n):
    assert lookback.could(dict(day="2026-12-24", known=known, proof="whoever had read the court's list", stood_on=on)) is n
    assert not lookback.could(dict(day="2026-12-24", known="EARLIER", proof="an answer of the first evening, without a date"))


@pytest.mark.parametrize("n, usual", [(8, 10.0), (41, 10.0), (43, 10.0)])
def test_a_young_share_has_a_usual_move_too(tmp_path, monkeypatch, n, usual):
    from tradebot import market, scan
    db.init_db(f"sqlite:///{tmp_path}/t.db")
    c, bars = 100.0, []
    for i in range(n):
        bars.append({"t": dt.datetime(2026, 10, 1, 14, 30) + dt.timedelta(days=i), "o": c, "h": c, "l": c, "c": c, "v": 1e6})
        c *= 1.1 if i < n - 2 else 1.3
    monkeypatch.setattr(market, "bars", lambda *a, **k: bars)
    monkeypatch.setattr(market, "name", lambda s: s)
    got = scan._movers({"WILD": [x["c"] for x in bars[-6:]]}, bars[-1]["t"].date())
    assert (got[0]["day_pct"], got[0]["usual_pct"]) == (30.0, usual)
