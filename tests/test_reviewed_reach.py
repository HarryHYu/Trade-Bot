"""Second look at the repairs of 29 December 2026: the verdict "watch", the texts of Sonnet and Opus, triggers that fire. One test for each fault found."""
import datetime as dt
from types import SimpleNamespace

import pytest
from anthropic import transform_schema

from tradebot import armed, brain, db, evaluate, execution, facts, simbroker
from test_pipeline import _pick, world  # noqa: F401  (world is a fixture)
from test_research_queue import _flag, _old_watch
from test_what_the_seniors_read import LOAN, LONG, opus, out  # noqa: F401  (opus is a fixture)

TRIAL = "The trial met its main goal (p<0.0001) at both doses. The FDA decides on 14 February. Cash &amp; notes: $300M; it&#8217;s enough."


def _price(level, op="close_above", **x):
    return brain.Trigger(**dict(kind="price", direction="long", op=op, level=level, description=f"{op} {level}") | x)


# ---------- a "smaller than" is no tag ----------

def test_a_probability_in_a_filing_does_not_end_its_text(opus):  # noqa: F811
    """Filings are stored as plain text. "(p<0.0001)" was taken for the beginning of a tag, and everything behind it was cut off."""
    assert brain.clean(TRIAL).endswith("The FDA decides on 14 February. Cash notes: $300M; it s enough.") and "p<0.0001" in brain.clean(TRIAL)
    said = evaluate._said(SimpleNamespace(text=TRIAL, source="sec/8-K", title="8-K XYZ"))
    assert "p<0.0001" in said and "14 February" in said
    assert brain.clean('<a href="https://x">Loan <b>pulled</b></a><!-- x --> by bank <font color="#6f') == brain.clean('Loan pulled by bank</') == "Loan pulled by bank"


# ---------- the end of a note is its verdict ----------

def test_the_verdict_of_the_earlier_note_reaches_opus_after_a_trigger(opus, monkeypatch):  # noqa: F811
    """The note was shortened in its middle so that its end stays, and then the whole text was cut at 8,000 characters: the end was gone all the same."""
    monkeypatch.setattr(armed, "_really_happened", lambda *a: armed.TriggerMatch(satisfied=True, reason="r" * 150))
    armed.arm(_old_watch(evidence=[{"note": LONG}], driver="d" * 300), [LOAN.model_copy(update={"description": "XYZ loan " + "x" * 380})])
    with db.session() as s:
        s.add(db.Item(source="sec/8-K", source_tier=1, external_id="n", title="XYZ loan pulled " + "t" * 200, url="https://x.example/" + "u" * 100, text="The bank cancelled it. " * 600, published_at=None))
    assert len(armed.check()) == 1
    with db.session() as s:
        lead = s.scalars(db.select(db.Lead.id).order_by(db.Lead.id.desc())).first()
        assert s.scalars(db.select(db.Item).where(db.Item.source == "armed_trigger")).one().published_at is None         # nobody knows, so nobody says "now"
    brain.research_lead(lead, fast=True)
    assert "VERDICT: watch, triggers below" in opus.sent[0] and "The bank cancelled it." in opus.sent[0] and "WHY IT CANNOT WAIT" not in opus.sent[0]        # its reason stands in the text already


def test_the_verdict_of_the_earlier_note_reaches_opus_at_the_re_check(opus):  # noqa: F811
    tid = _old_watch(evidence=[{"note": LONG}], catalysts=["c" * 200] * 4, kill_criteria=["k" * 200] * 4)
    armed.arm(tid, [LOAN.model_copy(update={"description": "x" * 400})] * 3)
    assert brain.recheck_watch() == 1
    with db.session() as s:
        lead = s.scalars(db.select(db.Lead).order_by(db.Lead.id.desc())).first().id
    brain.research_lead(lead)
    assert "VERDICT: watch, triggers below" in opus.sent[0]


def test_a_very_long_note_is_kept_with_its_verdict(opus):  # noqa: F811
    opus.note, opus.form = LONG, out(watch=True, triggers=[LOAN])
    assert len(LONG) > 20000
    tid = brain.research_lead(_flag())
    with db.session() as s:
        assert s.get(db.Thesis, tid).evidence[0]["note"].endswith("VERDICT: watch, triggers below")


def test_the_form_may_not_leave_out_the_verdict_watch():
    form = transform_schema(brain.ThesisOut.model_json_schema())
    assert {"has_thesis", "watch", "triggers"} <= set(form["required"]) and len(form["required"]) == len(set(form["required"])) <= len(form["properties"])
    assert out().watch is False                     # an idea from the inbox does not have to say it


# ---------- a watch is not bought at once ----------

@pytest.mark.parametrize("trigger, is_open, waits", [
    (_price(120), True, True), (_price(80), True, False), (_price(80, "close_below"), True, True), (_price(120, "close_below"), True, False),
    (_price(80), False, True),                                  # the last close of a shut exchange: "if it holds above 80 tomorrow"
    (_price(1.2), False, False), (_price(0), True, False)])     # pounds for a price in pence; a level the note did not give
def test_no_trade_today_is_not_bought_three_minutes_later(opus, monkeypatch, trigger, is_open, waits):  # noqa: F811
    opus.form = out(watch=True, triggers=[trigger, LOAN], count_says="for")
    monkeypatch.setattr(simbroker, "market_open", lambda *a, **k: is_open)
    tid = brain.research_lead(_flag())
    with db.session() as s:
        assert sorted(o.kind for o in s.scalars(db.select(db.ArmedOrder))) == (["event", "price"] if waits else ["event"])
    if is_open:
        armed.check()
        with db.session() as s:
            assert s.get(db.Thesis, tid).tier == "watch" and s.scalars(db.select(db.Proposal)).all() == []


def test_a_watch_gets_no_order(opus):  # noqa: F811
    opus.form = out(watch=True, has_thesis=True, probability=.8, expected_move_pct=30, triggers=[LOAN])
    tid = brain.research_lead(_flag())
    assert tid and execution.propose(tid) == []


# ---------- its trigger trades by itself, so it is asked what a trade is asked ----------

def test_a_watch_with_a_trigger_is_asked_like_a_trade():
    w = dict(watch=True, stop_kind="none", stop_fact="")
    open_ = lambda **x: "; ".join(brain.holes(out(**w | x)))
    assert "what our own count" in open_(triggers=[LOAN], count_says="not stated") and "the reason is wrong" in open_(triggers=[LOAN], kill_criteria=["closes below 10"])
    assert "what stops it" not in open_(triggers=[LOAN]) and "what stops it" in open_()         # without a trigger it is thrown out, and that needs a fact


# ---------- what else the repairs promise ----------

def test_an_emergency_comes_with_the_move_since_its_news_and_the_state_of_its_exchange(world, monkeypatch):  # noqa: F811
    fake, _ = world
    asked = []
    monkeypatch.setattr(facts, "brief", lambda rows, seconds=60: {r: "last close before the news 90, now 100 (+11.1%)" for r in rows})
    monkeypatch.setattr(simbroker, "market_open", lambda *a, **k: False)
    monkeypatch.setattr(fake, "parse", lambda purpose, model, system, user, schema, **kw: asked.append(user) or evaluate.EmergencyCheck(verdicts=[]))
    flag = _flag(title="FDA approves the drug of XYZ")
    with db.session() as s:
        s.get(db.Item, s.get(db.Lead, flag).item_id).text = '<a href="https://news.example/abc">FDA approves the drug of XYZ</a>'
    evaluate.emergency_check([flag])
    assert "| no text, only the headline" in asked[0] and "href" not in asked[0]
    assert "XYZ: last close before the news 90, now 100 (+11.1%) | its exchange is shut now" in asked[0]


def test_four_papers_share_the_room_behind_a_pick(world):  # noqa: F811
    flags = [_flag(tk=f"T{i}", title=f"8-K number {i}") for i in range(5)]
    with db.session() as s:
        for n, f in enumerate(flags):
            s.get(db.Item, s.get(db.Lead, f).item_id).text = f"{n} " * 9000 if n else "<b>8-K number 0</b>"         # the first is only its headline again
        pick = _pick(s, "XYZ", 1.0)
        item = s.get(db.Item, s.get(db.Lead, pick).item_id)
        item.meta = {"candidate": {"from_leads": [flags[0], 987654, *flags[1:]]}}
    got = brain._behind(item)
    assert got.count("WHAT CAME IN") == 2 and "number 0" not in got and 6000 < len(got) < 6500 and brain._behind(db.Item(source="fda", meta=None)) == ""


def test_a_price_on_paper_leaves_the_news_trigger_alive(world, monkeypatch):  # noqa: F811
    """It trades nothing, but it disarmed the triggers that send the idea to Opus, and for a day nobody looked at the news that had moved the price."""
    _, prices = world
    monkeypatch.setattr(armed, "_really_happened", lambda *a: armed.TriggerMatch(satisfied=True, reason="r"))
    tid = _old_watch()
    armed.arm(tid, [_price(90, "close_below", direction="short"), _price(120), LOAN])
    prices["XYZ"] = 89.0
    assert len(armed.check()) == 1
    status = lambda: [o.status for o in s.scalars(db.select(db.ArmedOrder).order_by(db.ArmedOrder.id))]
    with db.session() as s:
        assert status() == ["fired", "cancelled", "armed"] and s.get(db.Thesis, tid).tier == "watch" and not s.scalars(db.select(db.Proposal)).all()
        s.add(db.Item(source="news", source_tier=2, external_id="n", title="XYZ loan pulled", text="", published_at=db.utcnow()))
    assert len(armed.check()) == 1 and armed.check() == []
    with db.session() as s:
        assert status() == ["fired", "cancelled", "fired"] and s.scalars(db.select(db.Lead.signal_kind)).all() == ["emergency"]
