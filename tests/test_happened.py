"""When the day of a promise has passed the bot looks by itself whether it happened, and code checks the answer."""
from types import SimpleNamespace

import pytest

from tradebot import budget, db, happened, ledger, telegram


def lead(n, **k):
    return dict(id=f"L{n}", ticker=f"T{n}", stance="long", flagged="2026-12-20", idea="SECRET IDEA", implied="long", reason="SECRET REASON", should=f"Company {n} files\nits report", by="2026-12-31", p_happens=.73) | k


@pytest.fixture
def desk(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/h.db")
    s = SimpleNamespace(today="2027-01-01", asked=[], told=[], notes="Its page https://x.com/a says so, 30 December.", got=dict(happened="yes", day="2026-12-30", url="https://x.com/a", why="it filed"))
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path)
    monkeypatch.setattr(ledger, "_today", lambda: s.today)
    monkeypatch.setattr(budget, "left", lambda g=None: 1.0)
    monkeypatch.setattr(happened, "_day", [None, 0])
    monkeypatch.setattr(telegram, "send_later", lambda text, topic="": s.told.append(text))

    class C:
        def agent(self, purpose, model, system, user, *a, **k):
            s.asked.append(user)
            if s.notes is None:
                raise RuntimeError("cut off")
            return s.notes

        def parse(self, purpose, model, system, user, form, **k):
            return form(**s.got)
    monkeypatch.setattr(happened, "claude", lambda: C())
    s.seen = lambda: {l["id"]: (l.get("seen") or {}).get("happened") for l in ledger.load("leads")}
    return s


def test_only_what_can_teach_something_is_looked_up_and_the_model_does_not_know_our_view(desk):
    ledger.save("leads", [lead(1), lead(2, by="2027-01-01"), lead(3, stance="rejected", outsider=.7), lead(4, stance="rejected", outsider=.2), lead(5, stance="rejected"), lead(6, judgement={"signal": "failed"}), lead(7, should="")])
    assert happened.run() == 2 and desk.seen() == {"L1": "yes", "L2": None, "L3": None, "L4": "yes", "L5": None, "L6": None, "L7": None}      # the last day itself is not over yet
    assert "The event: Company 1 files its report" in desk.asked[0] and "Written down on: 2026-12-20" in desk.asked[0] and "Last day: 2026-12-31" in desk.asked[0]
    assert not any(x in " ".join(desk.asked) for x in ("SECRET", "long", "73", "rejected"))
    assert len(desk.told) == 1 and "It happened by 2026-12-31" in desk.told[0] and happened.run() == 0
    assert ledger.load("leads")[0]["seen"] == dict(happened="yes", day="2026-12-30", url="https://x.com/a", why="it filed", asked="2027-01-01", n=1)


@pytest.mark.parametrize("got, said", [
    (dict(url=""), "cannot say"), (dict(url="https://x.com/made-up"), "cannot say"), (dict(day="2027-01-01"), "cannot say"), (dict(day="2026-12-19"), "cannot say"), (dict(day=""), "yes"),
    (dict(happened="no", day=""), "no"), (dict(happened="no", day="2027-01-04"), "no"), (dict(happened="no", url="", day=""), "cannot say")])
def test_an_answer_without_a_source_or_outside_the_time_does_not_count(desk, got, said):
    desk.got |= got
    ledger.save("leads", [lead(1)])
    happened.run()
    assert desk.seen() == {"L1": said} and len(desk.told) == (said != "cannot say")


def test_no_answer_is_asked_again_twice_and_a_day_has_its_limit(desk):
    desk.notes = None
    ledger.save("leads", [lead(1)])
    for day, asked in (("2027-01-01", 1), ("2027-01-03", 1), ("2027-01-04", 2), ("2027-01-07", 3), ("2027-01-20", 3)):
        desk.today = day
        happened.run()
        assert len(desk.asked) == asked, day
    ledger.save("leads", [lead(n) for n in range(40)])
    assert [happened.run() for _ in range(8)] == [3] * 6 + [2, 0]


def test_the_page_and_the_reviewer_see_it(desk, monkeypatch):
    from tradebot import page
    ledger.save("leads", [lead(1), lead(2, stance="rejected", outsider=.2)])
    assert happened.line() == ""
    happened.run()
    assert "of 2 promises whose day has passed, 2 came true and 0 did not." in happened.line() and happened.line() in page._good()
    rows = ledger.load("leads")
    assert happened.told(rows[0]) == " | THE BOT FOUND: yes on 2026-12-30: it filed https://x.com/a" and happened.told(lead(9)) == ""
    ledger.save("leads", [r | {"judgement": {"signal": "played_out", "verdict": "right_reason", "notes": ""}} for r in rows])
    assert happened.line() == ""
