"""What the researcher, the reader of a trigger and the forms are really told, and what the code does with their answer. Written after reading every text on 29 December 2026."""
import datetime as dt
from types import SimpleNamespace

import pytest
from anthropic import transform_schema

from tradebot import armed, brain, db, diligence, earnings, facts, ledger, page
from test_earnings import call
from test_pipeline import _pick, world  # noqa: F401  (world is a fixture)
from test_research_queue import _flag, _old_watch

LONG = "START " + "middle " * 3000 + "VERDICT: watch, triggers below"


def out(**x):
    return brain.ThesisOut(**dict(has_thesis=False, ticker="XYZ", security_type="t", driver="d", mechanism="m", direction="short", probability=.4, expected_move_pct=15, horizon_days=9, checks=[], catalysts=[],
                                  kill_criteria=["the bank lends"], hedge_idea="", situation_updates=[], summary="watch, no trade today", should_happen="The bank withdraws its loan to XYZ", by_date="2027-01-20", count_says="none_fits",
                                  stop_kind="unproven", stop_fact="no withdrawal in the filing of 22 December 2026", diligence=dict(filings_reviewed="", earnings_quality="", product_scope="", buyer_channel="", materiality="",
                                                                                                          competition="", consensus_and_guidance="", unverified=[])) | x)


LOAN = brain.Trigger(kind="event", direction="short", keywords=["xyz", "loan"], description="XYZ loan pulled.")


@pytest.fixture
def opus(world, monkeypatch):  # noqa: F811
    """Opus is a list of what it was sent; `said.form` is what its note comes to."""
    fake, _ = world
    said = SimpleNamespace(sent=[], form=out(), note="note")
    monkeypatch.setattr(fake, "research", lambda purpose, model, system, user, **kw: said.sent.append(user) or said.note)
    monkeypatch.setattr(fake, "parse", lambda purpose, *a, **kw: said.form)
    return said


# ---------- the verdict "watch" ----------

@pytest.mark.parametrize("form, tier", [
    (dict(watch=True, triggers=[LOAN]), "watch"), (dict(watch=True), "none"), (dict(triggers=[LOAN]), "none"), ({}, "none"),
    (dict(has_thesis=True, watch=True, probability=.7, expected_move_pct=20), "watch"), (dict(has_thesis=True, probability=.7, expected_move_pct=20), "standard")])
def test_three_verdicts_have_three_answers(form, tier):
    checks = [brain.Check(name=n, verdict="pass", reasoning="") for n in ("real_and_size", "noticed", "transmission", "reversal", "override", "reaction")]
    assert brain.tier_for(out(checks=checks, **form)) == tier


def test_the_triggers_of_a_watch_note_are_armed(opus):
    opus.form = out(watch=True, triggers=[LOAN])
    lead = _flag()
    assert brain.research_lead(lead)
    with db.session() as s:
        assert s.get(db.Lead, lead).status == "watch" and [o.status for o in s.scalars(db.select(db.ArmedOrder))] == ["armed"]


def test_a_watch_note_gets_its_numbers_and_answers_to_the_count(monkeypatch):
    monkeypatch.setattr(brain, "claude", lambda: SimpleNamespace(parse=lambda *a, **k: brain.Numbers(direction="short", probability=.3, expected_move_pct=9, horizon_days=9)))
    assert brain.fill_numbers(out(watch=True, probability=0, triggers=[LOAN]), "n").probability == .3        # without a chance no gate can weigh the trade its trigger makes
    assert brain.against_our_count(out(watch=True, count_says="against"))                                     # so its price triggers stay unarmed


def test_the_prompt_says_what_a_watch_is_and_when_a_price_trigger_trades():
    assert "- has_thesis: yes (you would trade it today), watch (" in brain.RESEARCH_SYSTEM
    assert "a close above/below" not in brain.RESEARCH_SYSTEM and "nobody waits for the close" in brain.RESEARCH_SYSTEM


def test_the_form_knows_what_day_it_is(monkeypatch):
    asked = []
    monkeypatch.setattr(brain, "claude", lambda: SimpleNamespace(parse=lambda *a, **k: asked.append(a) or out()))
    brain._extract("by 15 January")
    assert f"Today is {db.utcnow():%d %B %Y}" in asked[0][2]


# ---------- what Opus is sent ----------

def test_the_filing_behind_a_pick_is_sent_along(opus):
    flag = _flag(title="8-K XYZ")
    with db.session() as s:
        s.get(db.Item, s.get(db.Lead, flag).item_id).text = "<p>The agreement requires a leverage ratio of at most&nbsp;5.50</p>"
        pick = _pick(s, "XYZ", 1.0)
        s.get(db.Item, s.get(db.Lead, pick).item_id).meta = {"candidate": {"from_leads": [flag, 999]}}
    brain.research_lead(pick)
    assert "WHAT CAME IN [fda] 8-K XYZ, published" in opus.sent[0] and "a leverage ratio of at most 5.50" in opus.sent[0] and "<p>" not in opus.sent[0]
    assert "\nNone\n" not in opus.sent[0]


def test_the_question_of_the_emergency_reaches_the_analyst(opus):
    brain.research_lead(_flag(kind="emergency", summary="EMERGENCY: loan filed.. ANGLE: is the covenant tight?"), fast=True)
    assert "is the covenant tight?" in opus.sent[0] and ".." not in opus.sent[0].split("ORIGINAL ITEM")[0]


def test_a_recheck_names_its_triggers_and_its_promise(opus, monkeypatch):
    monkeypatch.setattr(facts, "sheet", lambda t, since: "last close before the news 3.1")
    tid = _old_watch(evidence=[{"note": LONG}], meta={"claim": {"should": "The bank withdraws its loan", "by": "2027-01-20"}})
    armed.arm(tid, [LOAN])
    assert brain.recheck_watch() == 1
    with db.session() as s:
        lead = s.scalars(db.select(db.Lead).order_by(db.Lead.id.desc())).first().id
    brain.research_lead(lead)
    got = opus.sent[0]
    assert "TRIGGERS SET THEN: short: XYZ loan pulled. (armed)" in got and "WE SAID WOULD HAPPEN: The bank withdraws its loan (by 2027-01-20)" in got
    assert "START" in got and "VERDICT: watch, triggers below" in got                 # the end of a note is its verdict
    assert "before we wrote this idea down 3.1" in got and "before the news" not in got


def test_the_fast_specialists_read_the_verdict_too(opus, monkeypatch):
    briefs = []
    monkeypatch.setattr(brain, "_diligence", lambda brief, *a, **k: briefs.append(brief) or 1 / 0)
    opus.note, opus.form = LONG, out(has_thesis=True, probability=.7, expected_move_pct=20, count_says="for")
    brain.research_lead(_flag(kind="emergency"), fast=True)
    assert "START" in briefs[0] and "VERDICT: watch" in briefs[0] and len(briefs[0]) < 9000


# ---------- a trigger that fires ----------

def test_a_fired_trigger_carries_the_news_and_its_own_date(world, monkeypatch):  # noqa: F811
    read, came = [], db.utcnow().replace(microsecond=0) - dt.timedelta(hours=20)
    monkeypatch.setattr(armed, "_really_happened", lambda desc, *a: read.append(desc) or armed.TriggerMatch(satisfied=True, reason="r"))
    monkeypatch.setattr(brain, "research_lead", lambda lid, fast=False: None)
    armed.arm(_old_watch(evidence=[{"note": LONG}]), [LOAN])
    with db.session() as s:
        s.add(db.Item(source="news", source_tier=2, external_id="n", title="XYZ loan pulled", url="https://x.example/a", text="<b>The bank</b> cancelled $300M.", published_at=came))
    assert len(armed.check()) == 1 and "[the share we would trade: XYZ]" in read[0]
    with db.session() as s:
        it = s.scalars(db.select(db.Item).where(db.Item.source == "armed_trigger")).one()
        assert it.published_at == came and it.url == "https://x.example/a"
        assert "THE NEWS ITSELF: The bank cancelled $300M." in it.text and "VERDICT: watch" in it.text


def test_the_reader_of_a_trigger_knows_the_hour(monkeypatch):
    """News of 09:12 fired a trigger that was set at 16:01 of the same day: the text named only the day."""
    from tradebot import llm
    said = []
    monkeypatch.setattr(llm, "claude", lambda: SimpleNamespace(parse=lambda *a, **k: said.append(a[3])))
    armed._really_happened("d", "long", (1, "t", None, "<a href='x'>text</a>&nbsp;", dt.datetime(2026, 12, 28, 9, 12)), dt.datetime(2026, 12, 28, 16, 1))
    assert "set on 28 December 2026, 16:01 UTC" in said[0] and "ITEM published 28 December 2026, 09:12 UTC" in said[0] and "href" not in said[0]


# ---------- company reports ----------

def test_the_numbers_of_a_report_have_a_place_in_the_form():
    """As a plain dict the API was sent an object without a field, so no forecast of a number was ever scored."""
    form = transform_schema(earnings.Actual.model_json_schema())["properties"]["kpis"]
    assert form["type"] == "array" and set(form["items"]["properties"]) == {"name", "value"}
    row = dict(reported=True, eps=None, guidance="unknown", reaction_pct=None, notes="")
    assert earnings.Actual(kpis=[{"name": "bookings", "value": 2.31e9}], **row).kpis == earnings.Actual(kpis={"bookings": 2.31e9}, **row).kpis == {"bookings": 2.31e9}


def test_the_reader_of_a_report_is_told_our_names_and_units(world, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(earnings, "reaction", lambda *a: 1.0)
    monkeypatch.setattr(earnings, "claude", lambda: SimpleNamespace(research=lambda *a, **k: "THE NOTE", parse=lambda *a, **k: asked.append(a[3]) or SimpleNamespace(reported=False)))
    with db.session() as s:
        p = db.Prediction(ticker="XYZ", event="earnings", event_date=dt.date.today(), payload=call().model_dump())
        s.add(p)
        s.flush()
        s.expunge(p)
    earnings._score("XYZ", p)
    assert "bookings 1,900" in asked[0] and asked[0].endswith("THE NOTE")


def test_the_checks_have_the_same_names_in_prompt_and_form():
    assert "pass, concern (also when you do not know) or fail" in earnings.PREDICT_SYSTEM and "fail or unknown" not in earnings.PREDICT_SYSTEM


# ---------- diligence, the owner's page ----------

def test_the_judge_reads_what_was_written(monkeypatch):
    asked = []
    monkeypatch.setattr(diligence, "claude", lambda: SimpleNamespace(parse=lambda *a, **k: asked.append(a)))
    rep = diligence.SpecialistReport(dimension="x", verdict="pass", summary="富途 zahlt 5 €", findings=[], claims=[], red_flags=[], unverified=[])
    diligence.judge("brief", [rep], diligence.Verification(checks=[]), [])
    assert "富途 zahlt 5 €" in asked[0][3] and "or three when it had to be quick" in asked[0][2] and "watch = no trade" in asked[0][2]


def test_a_reason_ends_with_a_sentence():
    long = "The contracts start in June, not in January, and the bank has said so in its letter to the owners. This is the " + "word " * 60
    assert page._half(long, 220, True) == "the contracts start in June, not in January, and the bank has said so in its letter to the owners."
    assert page._half(long, 220).endswith(" ...") and page._half("Short. " + "word " * 60, 220, True).endswith(" ...")


def test_the_daily_message_shows_the_largest_bets(world, monkeypatch):  # noqa: F811
    """It shows six. On 29 December the "3 more" were the two largest bets and the only one on a fall."""
    from tradebot import market, review
    monkeypatch.setattr(market, "called", lambda s: f"Name of {s}")
    with db.session() as s:
        for i in range(8):
            s.add(db.Proposal(symbol=f"S{i}", side="buy", qty=1, entry_ref_price=1, notional=100 + i, state="filled", filled_at=db.utcnow(), client_order_id=str(i)))
    said = review.brief()
    assert "Opened 8:\n  Name of S7 rises" in said and "Name of S0" not in said and "and 2 more" in said


def test_a_watched_idea_counts_as_not_picked(monkeypatch, tmp_path):
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path)
    row = lambda i, stance, **k: dict(id=f"L{i}", ticker=f"T{i}", stance=stance, flagged="2026-12-29", idea="x", ref=10.0, **k)
    ledger.save("leads", [row(1, "long"), row(2, "watch_long", tier="watch"), row(3, "rejected", implied="long"), row(4, "watch_long"), row(4, "watch_long", tier="watch") | {"id": "L5"}, row(6, "watch_long")])
    monkeypatch.setattr(ledger, "_lead_score", lambda lead, today: {"done": True, "move": .05, "bench": .0})
    said = ledger.picked_or_not("2027-02-01", enough=1)
    assert len(said) == 1 and "picked: 2 stocks, 100% right" in said[0] and "threw away: 3 stocks, 100% right, typical +5.0%" in said[0]
