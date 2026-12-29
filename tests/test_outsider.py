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
    ledger.save("leads", rows)
    assert "they say 40% on average, we say 70%. None checked so far" in outsider.line() and outsider.line() in page._good()
    rows += [lead(100 + n, outsider=.4, judgement=judged(n % 4)) for n in range(32)]
    ledger.save("leads", rows)
    said = outsider.line()
    assert "Of the 32 we could check, 75% happened; the stranger expected 40%, we are where we want to be. Our guesses were closer." in said
    s = outsider.score()
    assert s["miss_ours"] == pytest.approx(.75 * .09 + .25 * .49) and s["miss_theirs"] == pytest.approx(.75 * .36 + .25 * .16)


def test_no_job_that_must_run_belongs_to_a_group_that_is_switched_off():
    """29 December 2026: the plain words for new trades hung on "reviews", which the server never runs."""
    from tradebot.config import Settings
    jobs = re.findall(r'_job\("(\w+)", ([\w.]+)\)', Path("src/tradebot/main.py").read_text())
    on = set(Settings.model_fields["enabled_jobs"].default.split(","))
    assert len(jobs) >= 15 and {fn for name, fn in jobs if name not in on} == {"reflection.post_mortems", "reflection.weekly_review", "digest.run"}
