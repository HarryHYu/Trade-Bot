"""Somebody who never saw the idea says how likely the event is; the page compares both numbers with what happened."""
import re
from pathlib import Path

import pytest

from tradebot import budget, db, ledger, outsider


@pytest.fixture
def desk(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/o.db")
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path)
    monkeypatch.setattr(ledger, "_today", lambda: "2026-12-29")
    monkeypatch.setattr(budget, "left", lambda g=None: 1.0)
    monkeypatch.setattr(outsider, "_asked", {}), monkeypatch.setattr(outsider, "_day", [None, 0])


def lead(n, **k):
    return dict(id=f"L{n}", ticker=f"T{n}", stance="taken", flagged="2026-12-28", idea="SECRET IDEA", implied="long", reason="SECRET REASON", should=f"Company {n} files\nits report", by="2027-01-31", p_happens=.7) | k


def answers(monkeypatch, asked, p=.4, skip=()):
    class C:
        def parse(self, purpose, model, system, user, schema, **k):
            asked.append((purpose, user))
            return schema(guesses=[dict(id=i, group="g", p=p) for i in re.findall(r"^(L\d+) ", user, re.M) if i not in skip] + [dict(id="L999", group="g", p=.9)])
    monkeypatch.setattr(outsider, "claude", lambda: C())


def test_the_outsider_sees_the_event_and_the_day_and_nothing_else(desk, monkeypatch):
    asked = []
    answers(monkeypatch, asked, skip=("L2",))
    ledger.save("leads", [lead(1), lead(2), lead(3, judgement={"signal": "failed"}), lead(4, p_happens=None), lead(5, by=""), lead(6, outsider=.2), lead(7, should="")])
    assert outsider.run() == 1
    purpose, text = asked[0]
    assert purpose == "outsider" and "L1 | written 2026-12-28 | T1: Company 1 files its report | last day 2027-01-31" in text and len(text.splitlines()) == 2
    assert "SECRET" not in text and "long" not in text and "0.7" not in text and "70" not in text
    got = {l["id"]: l.get("outsider") for l in ledger.load("leads")}
    assert got == {"L1": .4, "L2": None, "L3": None, "L4": None, "L5": None, "L6": .2, "L7": None}
    assert [outsider.run() for _ in range(5)] == [0] * 5 and len(asked) == 3            # what comes back without an answer is asked three times in all


def test_the_newest_go_first_and_a_day_has_its_limit(desk, monkeypatch):
    asked = []
    answers(monkeypatch, asked)
    ledger.save("leads", [lead(n, flagged=f"2026-12-{10 + n % 18}") for n in range(150)])
    assert [outsider.run() for _ in range(7)] == [20] * 5 + [0, 0] and "2026-12-27" in asked[0][1] and "2026-12-10" not in asked[0][1]
    monkeypatch.setattr(ledger, "_today", lambda: "2026-12-30")
    monkeypatch.setattr(budget, "left", lambda g=None: 0.0)
    assert outsider.run() == 0
    monkeypatch.setattr(budget, "left", lambda g=None: 1.0)
    assert outsider.run() == 20


def test_the_page_compares_only_what_was_checked(desk):
    from tradebot import page
    judged = lambda ok: {"signal": "played_out" if ok else "failed", "verdict": "right", "notes": ""}
    rows = [lead(n, outsider=.4) for n in range(12)]
    ledger.save("leads", rows[:9])
    assert outsider.line() == ""
    rows += [lead(50 + n, outsider=.65, judgement=judged(1)) for n in range(40)]       # nobody doubts these: they are not counted, whatever happened
    ledger.save("leads", rows)
    assert "For 52 things" in outsider.line() and "On 12 of them we clearly disagree" in outsider.line() and "None of these checked so far" in outsider.line() and outsider.line() in page._good()
    rows += [lead(100 + n, outsider=.4, judgement=judged(n % 4)) for n in range(32)]
    ledger.save("leads", rows)
    assert "Of the 32 we could check, things went our way 35 points more often than the stranger expected. That is where we want to be." in outsider.line()
    assert outsider.score()["edge"] == pytest.approx(.35) and outsider.score()["gap"] == pytest.approx(.3)
    ledger.save("leads", rows[:52] + [lead(200 + n, p_happens=.2, outsider=.5, judgement=judged(n % 5 < 2)) for n in range(30)])       # we said that it would rather not happen
    assert outsider.score()["edge"] == pytest.approx(.1) and "went our way 10 points more often than the stranger expected. We want 15 points." in outsider.line()
    ledger.save("leads", rows[:52] + [lead(200 + n, outsider=.5, judgement=judged(n % 2)) for n in range(30)])
    assert outsider.score()["edge"] == pytest.approx(0) and "did not go our way more often" in outsider.line()


def test_blurred_chances_do_not_count(desk):
    """Until 29 December 2026 a card that was thrown away got the average of both readers' chances, although each had named an event of his own."""
    rows = [lead(1, outsider=.4), lead(2, outsider=.4, stance="rejected", source="cards"), lead(3, outsider=.4, stance="rejected", source="opus"), lead(4, outsider=.4, stance="long", source="cards"),
            lead(5, outsider=.4, stance="rejected", source="cards", flagged="2026-12-29"), lead(6, outsider=.4, stance="rejected", source="readers")]
    assert outsider.score(rows)["n"] == 4 == outsider.score(rows)["apart"]


def test_what_we_kept_is_checked_first_and_then_what_we_and_the_outsider_see_differently(desk):
    ledger.save("leads", [lead(1, stance="rejected", outsider=.69, by="2026-12-01"), lead(2, stance="rejected", outsider=.2, by="2026-12-20"), lead(3, stance="rejected", by="2026-12-02"), lead(4, by="2026-12-28"),
                          lead(5, stance="rejected", outsider=.6, by="2026-12-10"), lead(6, by="2026-12-30"), lead(7, by="2026-12-01", judgement={"signal": "failed"})])
    assert [l["id"] for l in ledger.due()] == ["L4", "L2", "L5", "L1", "L3"]
    assert [outsider.gap(x) for x in (lead(1), lead(1, outsider=.6), lead(1, p_happens=None, outsider=.6), lead(1, p_happens=.3, outsider=.4))] == [0, .1, 0, .1] and outsider.APART == .1


def test_no_job_that_must_run_belongs_to_a_group_that_is_switched_off():
    """29 December 2026: the plain words for new trades hung on "reviews", which the server never runs."""
    from tradebot.config import Settings
    jobs = re.findall(r'_job\("(\w+)", ([\w.]+)\)', Path("src/tradebot/main.py").read_text())
    on = set(Settings.model_fields["enabled_jobs"].default.split(","))
    assert len(jobs) >= 15 and {fn for name, fn in jobs if name not in on} == {"reflection.post_mortems", "reflection.weekly_review", "digest.run"}
