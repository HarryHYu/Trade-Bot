"""When the day of a promise has passed the bot looks by itself whether it happened, and code checks the answer."""
from types import SimpleNamespace

import pytest

from tradebot import budget, db, happened, ledger, telegram


def lead(n, **k):
    return dict(id=f"L{n}", ticker=f"T{n}", stance="long", flagged="2026-12-20", idea="SECRET IDEA", implied="long", reason="SECRET REASON", should=f"Company {n} files\nits report", by="2026-12-31", p_happens=.73) | k


@pytest.fixture
def desk(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/h.db")
    s = SimpleNamespace(today="2027-01-02", asked=[], told=[], notes="Its page https://x.com/a says so, 30 December.", got=dict(happened="yes", day="2026-12-30", url="https://x.com/a", why="it filed"))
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
    assert ledger.load("leads")[0]["seen"] == dict(happened="yes", day="2026-12-30", url="https://x.com/a", why="it filed", asked="2027-01-02", n=1)


@pytest.mark.parametrize("got, said", [
    (dict(url=""), "cannot say"), (dict(url="https://x.com/made-up"), "cannot say"), (dict(day="2027-01-01"), "cannot say"), (dict(day=""), "yes"), (dict(day="2026-12-21"), "yes"),
    (dict(day="2026-12-20"), "before"), (dict(day="2026-12-19"), "before"), (dict(happened="before", day="2026-11-09"), "before"), (dict(happened="before", day="2026-12-28"), "yes"), (dict(happened="before", day=""), "cannot say"),
    (dict(happened="before", day="2027-01-05"), "cannot say"), (dict(day="2026-12-01", url=""), "cannot say"),
    (dict(happened="no", day=""), "no"), (dict(happened="no", day="2027-01-04"), "no"), (dict(happened="no", url="", day=""), "cannot say")])
def test_an_answer_without_a_source_or_outside_the_time_does_not_count(desk, got, said):
    desk.got |= got
    ledger.save("leads", [lead(1)])
    happened.run()
    assert desk.seen() == {"L1": said} and len(desk.told) == (said != "cannot say")


def test_what_was_so_already_when_we_wrote_it_is_no_promise_kept(desk, monkeypatch):
    """A bond sale of TeraWulf was over two hours before we promised that it would happen (28 December 2026)."""
    ledger.save("leads", [lead(1), lead(2), lead(3)])
    desk.got["day"] = "2026-12-20"
    happened.run()
    assert desk.seen() == {"L1": "before", "L2": "before", "L3": "before"} and "It was so already when we wrote it, so it does not count" in desk.told[0]
    assert happened.line() == "" and "before on 2026-12-20" in happened.told(ledger.load("leads")[0])
    asked = len(desk.asked)
    desk.today = "2027-01-09"
    assert happened.run() == 0 and len(desk.asked) == asked                       # it is an answer, nobody asks again
    ledger.save("leads", [r | ({"seen": r["seen"] | {"happened": "yes"}} if r["id"] == "L1" else {}) for r in ledger.load("leads")])
    assert "1 promise whose day has passed" in happened.line() and "2 more were true already on the day we wrote them and do not count." in happened.line()


def test_no_answer_is_asked_again_twice_and_a_day_has_its_limit(desk):
    desk.notes = None
    ledger.save("leads", [lead(1)])
    for day, asked in (("2027-01-01", 0), ("2027-01-02", 1), ("2027-01-04", 1), ("2027-01-05", 2), ("2027-01-08", 3), ("2027-01-20", 3)):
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
    assert "2 promises whose day has passed. By our own chances 1.5 should have come true, 2 did." in happened.line() and happened.line() in page._good()
    rows = ledger.load("leads")
    assert happened.told(rows[0]) == " | THE BOT FOUND: yes on 2026-12-30: it filed https://x.com/a" and happened.told(lead(9)) == ""
    ledger.save("leads", [r | {"judgement": {"signal": "played_out", "verdict": "right_reason", "notes": ""}} for r in rows])
    assert happened.line() == ""


@pytest.mark.parametrize("should, p, event", [
    ("A complaint naming Abacus is filed by 8 Feb (p 0.70). Abacus files its report by 8 Feb (p 0.25).", .7, "A complaint naming Abacus is filed by 8 Feb."),
    ("A complaint naming Abacus is filed by 8 Feb (p 0.70). Abacus files its report by 8 Feb (p 0.25).", .25, "Abacus files its report by 8 Feb."),
    ("The company announces its data. The main goal of the trial is met with p<0.05", .4, "The company announces its data. The main goal of the trial is met with p<0.05"),
    ("P&G reports sales growth above 3% for the quarter", .5, "P&G reports sales growth above 3% for the quarter"),
    ("The company reports a loss per share of $(0.35) or better", .5, "The company reports a loss per share of $(0.35) or better"),
    ("Loss per share comes in at (0.35) or better", .6, "Loss per share comes in at (0.35) or better"),
    ("Futures show a probability of a March cut above 50% on 5 January", .3, "Futures show a probability of a March cut above 50% on 5 January"),
    ("If the idea is right: Oasis reports 11.43% of Nichirei by 8 Feb (0.6); Oasis launches an offer (0.12).", .6, "Oasis reports 11.43% of Nichirei by 8 Feb."),
    ("The cap applies from 1 Jan and bars both from new users. Chance 0.2. The other outcome has a chance of about 0.75.", .2, "The cap applies from 1 Jan and bars both from new users."),
    ("Kamoa files its plan, and output stays at 300-350kt. Bearish version (a trim) has chance 0.15.", .75, "Kamoa files its plan, and output stays at 300-350kt."),
    ("The bank opens its app again\nby 5 Feb, a 60% chance.", .6, "The bank opens its app again by 5 Feb, a."),
    ("Exports rise at least 60% on the year, led by chips.", .9, "Exports rise at least 60% on the year, led by chips."),
    ("Output falls below 22,000 t after 13,700 t (0.5 t a day less) in nine months.", .8, "Output falls below 22,000 t after 13,700 t (0.5 t a day less) in nine months."),
    ("Chance 0.4: it opens.", .4, ": it opens.")])
def test_nobody_who_is_asked_for_a_view_reads_ours(should, p, event):
    assert ledger.event({"should": should, "p_happens": p}) == event


def test_the_outsider_is_asked_again_where_it_had_read_our_number(tmp_path, monkeypatch):
    from tradebot import outsider
    lines = []
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path)
    monkeypatch.setattr(budget, "left", lambda g=None: 1.0)
    monkeypatch.setattr(outsider, "_asked", {})
    monkeypatch.setattr(outsider, "_day", [None, 0])
    monkeypatch.setattr(outsider, "claude", lambda: SimpleNamespace(parse=lambda purpose, model, system, user, form, **k: lines.append(user) or form(guesses=[dict(id=x.split(" | ")[0], group="g", p=.3) for x in user.splitlines()])))
    ledger.save("leads", [lead(1, should="The company files its report (p 0.73).", outsider=.7), lead(2, outsider=.5), lead(3)])
    assert outsider.run() == 2 and "0.73" not in lines[0] and "L2" not in lines[0]
    assert [l["outsider"] for l in ledger.load("leads")] == [.3, .5, .3] and outsider.run() == 0
