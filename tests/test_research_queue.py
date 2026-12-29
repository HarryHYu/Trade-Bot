"""What waits for Opus, in which order, and what an outage, a restart or a broken run may do to it."""
import datetime as dt

import anthropic
import httpx
import pytest

from tradebot import brain, db, diligence, evaluate, market
from test_pipeline import _pick, _thesis, world  # noqa: F401  (world is a fixture)

REAL = {n: getattr(brain, n) for n in ("untradable", "diligence_budget_left")}       # the world has stand-ins for these
DIL = {"final_tier": "big", "cap_reasons": [], "verdict": {"probability": .7, "expected_move_pct": 12, "horizon_days": 9, "direction": "long"}}


def _flag(tk="XYZ", priority=.9, kind="official", title="FDA approves", **over):
    with db.session() as s:
        item = db.Item(source="fda", source_tier=1, external_id=f"{tk}{priority}{title}{kind}", title=title, text="x", triaged=True,
                       published_at=db.utcnow() - dt.timedelta(hours=1))
        s.add(item)
        s.flush()
        lead = db.Lead(**dict(item_id=item.id, tickers=[tk], theme=title, signal_kind=kind, priority=priority, urgency="now") | over)
        s.add(lead)
        s.flush()
        return lead.id


def _old_watch(tk="XYZ", days=6, **over):
    with db.session() as s:
        t = db.Thesis(**dict(ticker=tk, driver="d", mechanism="m", direction="long", probability=.5, expected_move_pct=10, horizon_days=9,
                             tier="watch", checks=[], summary="s", opened_at=db.utcnow() - dt.timedelta(days=days)) | over)
        s.add(t)
        s.flush()
        return t.id


def _row(table, i):
    with db.session() as s:
        return s.get(table, i)


def _money(monkeypatch, usd=9.0):
    monkeypatch.setattr("tradebot.budget.left_now", lambda g: usd)
    monkeypatch.setattr("tradebot.budget.left", lambda g=None: 0.0 if g == "readers" else usd)


@pytest.fixture
def asked(world, monkeypatch):
    """Sonnet calls every flag an emergency; Opus is replaced by a list of what it was given."""
    fake, _ = world
    looks, runs = [], []

    def parse(purpose, model, system, user, schema, **kw):
        ids = [int(x.split(" ")[0]) for x in user.split("lead#")[1:]]
        looks.append(ids)
        return evaluate.EmergencyCheck(verdicts=[evaluate.Emergency(lead_id=i, emergency=True, tickers=[_row(db.Lead, i).tickers[0]],
                                                                    direction_lean="long", why="w", angle="a") for i in ids])
    monkeypatch.setattr(fake, "parse", parse)
    monkeypatch.setattr(brain, "research_lead", lambda lid, fast=False: runs.append((lid, fast)))
    _money(monkeypatch)
    return looks, runs


# ---------- emergencies ----------

def test_an_emergency_without_money_waits_and_goes_first(asked, monkeypatch):
    looks, runs = asked
    _flag()
    monkeypatch.setattr("tradebot.budget.left", lambda g=None: 0.0 if g == "research" else 5.0)
    assert brain.fast_lane() == [] and len(looks) == 1 and runs == []       # confirmed, but nothing left for Opus
    with db.session() as s:
        pick = _pick(s, "ABC", 1.0)
        waiting = s.scalars(db.select(db.Lead).where(db.Lead.signal_kind == "emergency")).one()
        assert waiting.status == "new"
    brain.research_top(5)
    assert runs == [(waiting.id, True), (pick, False)] and len(looks) == 1


def test_an_emergency_is_looked_at_although_the_ranking_has_used_up_its_share(asked, monkeypatch):
    looks, runs = asked
    _flag()
    monkeypatch.setattr("tradebot.budget.left", lambda g=None: 0.0 if g == "evaluate" else 5.0)
    brain.fast_lane()
    assert len(looks) == 1


def test_an_emergency_of_last_week_is_none(asked):
    looks, runs = asked
    lid = _flag(kind="emergency", created_at=db.utcnow() - dt.timedelta(days=9))
    assert brain.fast_lane() == [] and runs == [] and _row(db.Lead, lid).status == "expired"


def test_one_story_is_one_question_to_sonnet(asked):
    looks, runs = asked
    first = _flag(priority=.8)
    _flag(priority=.7, title="XYZ jumps after approval")
    brain.fast_lane()
    assert looks == [[first]] and len(runs) == 1
    with db.session() as s:
        s.scalars(db.select(db.Lead).where(db.Lead.signal_kind == "emergency")).one().status = "dismissed"
    _flag(priority=.75, title="XYZ approval, a third report")
    brain.fast_lane()
    assert len(looks) == 1
    better = _flag(priority=.95, title="XYZ gets a takeover offer")
    brain.fast_lane()
    assert looks[1:] == [[better]]


def test_when_the_api_is_down_a_flag_is_asked_about_again(asked, world, monkeypatch):
    looks, runs = asked
    good = world[0].parse
    monkeypatch.setattr(world[0], "parse", lambda *a, **k: (_ for _ in ()).throw(anthropic.APIConnectionError(request=httpx.Request("POST", "https://x"))))
    lid = _flag()
    assert brain.fast_lane() == [] and not _row(db.Lead, lid).notes
    monkeypatch.setattr(world[0], "parse", good)
    brain.fast_lane()
    assert looks == [[lid]] and len(runs) == 1


def test_the_evaluator_never_closes_or_doubles_an_emergency(world):
    lid = _flag(kind="emergency")
    _flag(kind="data", title="another flag")
    assert evaluate.run() == 0                       # Sonnet picks XYZ, which waits as an emergency already
    assert _row(db.Lead, lid).status == "new"


def test_an_emergency_is_researched_by_one_job_only(world):
    lid = _flag(kind="emergency", status="researching")
    assert brain.research_lead(lid, fast=True) is None and world[0].calls == []


def test_a_broken_emergency_is_not_tried_every_three_minutes(asked):
    looks, runs = asked
    lid = _flag(kind="emergency", notes="interrupted")
    assert brain.fast_lane() == [] and runs == []
    brain.research_top(1)
    assert runs == [(lid, True)]


def test_a_fired_trigger_may_reopen_a_known_stock_but_once(world, monkeypatch):
    monkeypatch.setattr(brain, "untradable", REAL["untradable"])
    monkeypatch.setattr(market, "bars", lambda s, r="3mo": [dict(c=50, v=1_000_000)] * 30)
    monkeypatch.setattr("tradebot.simbroker.fx_to_usd", lambda s: 1.0)
    _old_watch(days=2)
    fired = _flag(kind="emergency")
    assert brain._refused(fired)                    # an ordinary emergency about a stock Opus saw two days ago
    fired = _flag(kind="emergency", title="trigger")
    with db.session() as s:
        s.get(db.Item, s.get(db.Lead, fired).item_id).source = "armed_trigger"
    assert not brain._refused(fired)
    _old_watch(days=0, opened_at=db.utcnow() + dt.timedelta(seconds=1))
    assert brain._refused(fired)


# ---------- outages ----------

def test_only_an_unknown_symbol_is_a_reason_to_drop_an_idea(world, monkeypatch):
    monkeypatch.setattr(brain, "untradable", REAL["untradable"])
    monkeypatch.setattr("tradebot.facts.last_look", lambda t, since: None)
    why = ["no prices for ABC: unknown symbol"]
    monkeypatch.setattr(market, "bars", lambda s, r="3mo": (_ for _ in ()).throw(LookupError(why[0])))
    assert brain.untradable("ABC") == "no price data"
    why[0] = "no prices for ABC: ConnectTimeout"
    with pytest.raises(LookupError):
        brain.untradable("ABC")


def test_an_outage_of_prices_leaves_the_queue_and_the_flags_alone(asked, monkeypatch):
    looks, runs = asked
    down = [True]

    def untradable(t, since=None):
        if down[0]:
            raise LookupError("no prices: ConnectTimeout")
    monkeypatch.setattr(brain, "untradable", untradable)
    monkeypatch.setattr(brain, "no_prices_at_all", lambda: down[0])
    flag = _flag("FLG")
    with db.session() as s:
        pick = _pick(s, "ABC", .9)
    assert brain.research_top(2) == [] and brain.fast_lane() == [] and looks == [] and runs == []
    assert _row(db.Lead, pick).status == "new" and not _row(db.Lead, flag).notes
    down[0] = False
    brain.fast_lane(), brain.research_top(2)
    assert looks == [[flag]] and (pick, False) in runs


def test_one_stock_without_prices_does_not_hold_up_the_others(asked, monkeypatch):
    looks, runs = asked
    monkeypatch.setattr(brain, "untradable", lambda t, since=None: (_ for _ in ()).throw(LookupError("no prices: KeyError")) if t == "BAD" else None)
    with db.session() as s:
        bad, good = _pick(s, "BAD", 1.0), _pick(s, "ABC", .9)
    brain.research_top(1)
    assert runs == [(good, False)] and _row(db.Lead, bad).status == "new"


# ---------- diligence ----------

def test_a_full_diligence_needs_its_five_dollars(world, monkeypatch):
    monkeypatch.setattr(brain, "diligence_budget_left", REAL["diligence_budget_left"])
    _money(monkeypatch, 50.0)
    assert not brain.diligence_budget_left()                # switched off, however much money there is
    monkeypatch.setattr("tradebot.config.load_yaml", lambda n: {"full_diligence": {"enabled": True}})
    _money(monkeypatch, 4.9)
    assert not brain.diligence_budget_left()
    _money(monkeypatch, 5.1)
    assert brain.diligence_budget_left()
    monkeypatch.setattr("tradebot.budget.left", lambda g=None: 3.7 if g == "readers" else 8.0)
    assert not brain.diligence_budget_left()                # the readers' money is not for it
    _money(monkeypatch, 5.1)
    monkeypatch.setattr(diligence, "run", lambda brief, fast=False: DIL)
    for i in range(3):
        brain._diligence("b", f"lead-{i}", fast=True)
    assert brain.diligence_budget_left()                    # fast runs do not use up the places of the full ones
    for i in range(2):
        brain._diligence("b", f"lead-{i}")
    assert not brain.diligence_budget_left()


def test_one_wrong_number_stops_an_idea_only_if_the_idea_hangs_on_it():
    D = diligence
    claims = [D.Claim(statement=s, value="1", source_url="u", source_type="other", material=m) for s, m in (("a", True), ("b", True), ("c", False), ("d", True), ("e", True))]
    ver = lambda *bad: D.Verification(checks=[D.ClaimCheck(index=i, status="wrong" if i in bad else "confirmed", correct_value="", note="") for i in range(5)])
    v = lambda *b: D.Verdict(tier="big", probability=.6, expected_move_pct=9, horizon_days=9, direction="long", reasoning="", what_would_upgrade=[], what_would_kill=[], broken_by=list(b))
    assert D.apply_caps(v(1), [], ver(1), claims) == ("watch", ["1 claim(s) wrong that the idea depends on"])
    assert D.apply_caps(v(), [], ver(1, 3), claims) == ("small", ["2 material claim(s) wrong, but the idea stands without them"])
    assert D.apply_caps(v(4, 77), [], ver(2), claims) == ("big", [])                       # what was found right breaks nothing, a side remark neither


def test_without_a_full_diligence_an_idea_is_at_most_small(world, monkeypatch):
    monkeypatch.setattr(brain, "tier_for", lambda t: "big")
    with db.session() as s:
        first, second = _pick(s, "XYZ", .9), _pick(s, "XYZ", .8, theme="other")
    assert _row(db.Thesis, brain.research_lead(first)).tier == "small"
    monkeypatch.setattr(brain, "diligence_budget_left", lambda: True)
    monkeypatch.setattr(diligence, "run", lambda brief: DIL)
    assert _row(db.Thesis, brain.research_lead(second)).tier == "big"


def test_a_diligence_that_breaks_off_is_tried_twice_at_most(world, monkeypatch):
    tried = []

    def run(brief):
        tried.append(brief)
        raise RuntimeError("cut off")
    monkeypatch.setattr(diligence, "run", run)
    monkeypatch.setattr(brain, "diligence_budget_left", lambda: True)
    _thesis("XYZ", fast=True)
    assert [brain.followup_diligence() for _ in range(4)] == [0] * 4 and len(tried) == 2
    with db.session() as s:
        for d in s.scalars(db.select(db.Decision)):
            d.ts -= dt.timedelta(days=9)
    assert brain.followup_diligence() == 0 and len(tried) == 2            # nor every week anew


def test_a_judge_who_sees_it_the_other_way_round_stops_the_trade(world, monkeypatch):
    other = DIL | {"verdict": DIL["verdict"] | {"direction": "short"}}
    monkeypatch.setattr(brain, "tier_for", lambda t: "standard")
    monkeypatch.setattr(brain, "diligence_budget_left", lambda: True)
    monkeypatch.setattr(diligence, "run", lambda brief, fast=False: other | {"cap_reasons": []})
    with db.session() as s:
        first, second = _pick(s, "XYZ", .9), _pick(s, "XYZ", .8, theme="other")
    for lid, fast in ((first, False), (second, True)):
        t = _row(db.Thesis, brain.research_lead(lid, fast=fast))
        assert t.tier == "watch" and t.direction == "long" and "other way round" in t.meta["diligence_run"]["cap_reasons"][0]
    held = _thesis("XYZ", fast=True)
    brain.followup_diligence()
    assert _row(db.Thesis, held).status == "killed"


# ---------- re-checks of watch ideas ----------

def test_one_recheck_a_day_and_the_price_decides_which(world, monkeypatch):
    moves = {"DOWN": -9.0, "UP": 3.0, "SHRT": -6.0}
    monkeypatch.setattr(market, "move_since", lambda t, since: moves[t])
    ids = {t: _old_watch(t, direction="short" if t == "SHRT" else "long") for t in moves}
    assert brain.recheck_watch() == 1 and brain.recheck_watch() == 0
    with db.session() as s:
        lead = s.scalars(db.select(db.Lead)).one()
        assert lead.tickers == ["SHRT"] and s.get(db.Thesis, ids["SHRT"]).status == "open"      # until Opus has looked
        pick = _pick(s, "ABC", 1.0)
        lead.created_at = db.utcnow() - dt.timedelta(days=3)
    brain.expire_queue()
    assert brain._queue("evaluated") == [lead.id, pick]


def test_a_finished_recheck_closes_the_old_idea_and_its_triggers(world, monkeypatch):
    fake, _ = world
    monkeypatch.setattr(fake, "research", lambda *a, **k: "note")
    for tier, status in (("none", "dismissed"), ("watch", "watch")):
        old = _old_watch()
        with db.session() as s:
            s.query(db.Lead).delete()
            s.add(db.ArmedOrder(thesis_id=old, ticker="XYZ", kind="price", direction="long", op="close_above", level=1e6, description="d",
                                tier="small", expires_at=db.utcnow() + dt.timedelta(days=9)))
        assert brain.recheck_watch() == 1
        monkeypatch.setattr(brain, "tier_for", lambda t: tier)
        monkeypatch.setattr(brain, "_today", lambda: db.utcnow() + dt.timedelta(days=1))        # tomorrow
        brain.research_lead(brain._queue("evaluated")[0])
        with db.session() as s:
            assert s.scalars(db.select(db.Lead)).one().status == status
            assert s.get(db.Thesis, old).status == "closed"
            assert s.scalars(db.select(db.ArmedOrder).where(db.ArmedOrder.thesis_id == old)).one().status == "cancelled"


def test_an_idea_without_a_recheck_in_two_weeks_is_closed_as_stale(world):
    old = _old_watch(days=15)
    assert brain.recheck_watch() == 0 and _row(db.Thesis, old).status == "closed"
    with db.session() as s:
        assert s.scalars(db.select(db.Decision).where(db.Decision.kind == "watch_stale")).one().ref == str(old)


def test_the_evaluator_leaves_a_waiting_recheck_in_its_place(world):
    _old_watch()
    brain.recheck_watch()
    _flag(kind="data")
    assert evaluate.run() == 0
    with db.session() as s:
        lead = s.get(db.Lead, brain._queue("evaluated")[0])
        text = s.get(db.Item, lead.item_id).text
        assert "WATCH THESIS" in text and "Record players" in text        # Opus gets Sonnet's new reason too


# ---------- dates, merges and flags ----------

def test_every_step_is_told_the_dates(world, monkeypatch):
    fake, _ = world
    said = {}
    parse, research = fake.parse, fake.research
    monkeypatch.setattr(fake, "parse", lambda purpose, model, system, user, schema, **k: said.setdefault(purpose, user) and parse(purpose, model, system, user, schema, **k))
    monkeypatch.setattr(fake, "research", lambda purpose, model, system, user, **k: said.setdefault(purpose, user) and research(purpose, model, system, user, **k))
    monkeypatch.setattr(diligence, "run", lambda brief: said.setdefault("diligence", brief) and DIL)
    monkeypatch.setattr(brain, "diligence_budget_left", lambda: True)
    monkeypatch.setattr(brain, "tier_for", lambda t: "small")
    out = db.utcnow() - dt.timedelta(days=3)
    with db.session() as s:
        s.add(db.Item(source="news", source_tier=1, external_id="1", title="XYZ record", text="x", published_at=out))
    brain.triage_pending()
    pick = fake.parse

    def picks(purpose, *a, **k):
        r = pick(purpose, *a, **k)
        if purpose == "evaluate":
            r.candidates[0].from_leads = [1]
        return r
    monkeypatch.setattr(fake, "parse", picks)
    evaluate.run()
    tid = brain.research_top()[0]
    assert f"PUBLISHED: {out:%d %b %Y}, TODAY: {db.utcnow():%d %b %Y}" in said["triage"]
    for step in ("research", "diligence"):
        assert f"first published {out:%d %B %Y}" in said[step] and f"Now: {db.utcnow():%d %B %Y}" in said[step], step
    assert f"published {out:%d %b %Y}" in said["evaluate"] and "NOW: " in said["evaluate"]
    assert _row(db.Thesis, tid).meta["news_at"] == out.isoformat()


def test_a_merged_pick_keeps_the_paid_note_and_the_first_date(world):
    first = "2026-12-01T08:00:00"
    with db.session() as s:
        old = _pick(s, "XYZ", .6)
        s.get(db.Item, s.get(db.Lead, old).item_id).meta = {"news_at": first}
        db.kv_set(s, f"research_note_{old}", "note of a dollar")
        s.get(db.Lead, old).notes = "interrupted interrupted"
    _flag(kind="data")
    assert evaluate.run() == 1
    with db.session() as s:
        new = s.get(db.Lead, brain._queue("evaluated")[0])
        assert new.id != old and db.kv_get(s, f"research_note_{new.id}") == "note of a dollar" and not db.kv_get(s, f"research_note_{old}")
        assert s.get(db.Item, new.item_id).meta["news_at"] == first
        assert new.notes.count("interrupted") == 2                  # or a pick that is refused every time gets four new tries a day


def test_reviews_that_were_finished_are_no_reason_to_trade_without_one(world, monkeypatch):
    """Two full reviews said "watch". The third idea on the stock got no review, and was bought."""
    refused = DIL | {"final_tier": "watch"}
    monkeypatch.setattr(brain, "tier_for", lambda t: "standard")
    monkeypatch.setattr(brain, "diligence_budget_left", lambda: True)
    monkeypatch.setattr(diligence, "run", lambda brief, fast=False: refused)
    for i in range(6):
        with db.session() as s:
            lid = _pick(s, "XYZ", .9, theme=f"t{i}")
        assert _row(db.Thesis, brain.research_lead(lid, fast=i > 2)).tier == "watch"


def test_a_stock_picked_again_has_no_new_tries_at_its_diligence(world, monkeypatch):
    tried = []
    monkeypatch.setattr(brain, "tier_for", lambda t: "standard")
    monkeypatch.setattr(brain, "diligence_budget_left", lambda: True)
    monkeypatch.setattr(diligence, "run", lambda brief: tried.append(1) or 1 / 0)
    for i in range(4):
        with db.session() as s:
            lid = _pick(s, "XYZ", .9, theme=f"t{i}")
        assert _row(db.Thesis, brain.research_lead(lid)).tier == "small"
    assert len(tried) == 2


def test_flags_that_came_during_the_last_look_are_seen_in_the_next(world):
    lid = _flag(kind="data", created_at=db.utcnow() - dt.timedelta(minutes=5))
    with db.session() as s:
        db.kv_set(s, "evaluate_last", db.utcnow().isoformat())
    assert lid in evaluate._context(db.utcnow())[1]


def test_a_price_does_not_order_what_our_count_forbids(world, monkeypatch):
    """An idea our count speaks against is only watched. Its price trigger ordered it all the same a day later; an event that really happens still may."""
    price = brain.Trigger(kind="price", direction="long", op="close_above", level=10, description="closes above 10")
    event = brain.Trigger(kind="event", direction="long", keywords=["xyz", "contract", "signed"], description="the contract is signed")
    out = brain.ThesisOut(has_thesis=True, ticker="XYZ", security_type="t", driver="d", mechanism="m", direction="long", probability=.6, expected_move_pct=9, horizon_days=9, checks=[], catalysts=[],
                          kill_criteria=["k"], hedge_idea="", situation_updates=[], summary="s", should_happen="The ministry signs the contract with X", by_date="2027-01-20", count_says="nothing",
                          diligence=dict(filings_reviewed="", earnings_quality="", product_scope="", buyer_channel="", materiality="", competition="", consensus_and_guidance="", unverified=[]),
                          triggers=[price, event])
    armed_with = []
    from tradebot import armed
    monkeypatch.setattr(brain, "_extract", lambda note: out)
    monkeypatch.setattr(brain, "fill_rest", lambda o, n: o)
    monkeypatch.setattr(armed, "arm", lambda tid, triggers: armed_with.extend(triggers))
    with db.session() as s:
        lead = _pick(s, "XYZ", .9)
    tid = brain.research_lead(lead)
    with db.session() as s:
        assert s.get(db.Thesis, tid).tier == "watch"
    assert armed_with == [event]


def test_a_pick_opus_does_not_get_to_goes_to_the_two_readers(world, monkeypatch):
    from tradebot import cards
    got = []
    monkeypatch.setattr(cards, "add", lambda *a, **k: got.append((a, k)) or (1 / 0 if a[0] == "BAD" else 7))
    with db.session() as s:
        old, bad, fresh = _pick(s, "XYZ", .9), _pick(s, "BAD", .8, theme="other"), _pick(s, "NEW", .7, theme="third")
        for i, h in ((old, 21), (bad, 30), (fresh, 5)):
            s.get(db.Lead, i).created_at = db.utcnow() - dt.timedelta(hours=h)
        it = s.get(db.Item, s.get(db.Lead, old).item_id)
        it.meta = {"candidate": {"direction_lean": "short", "why_now": "the plant burned down"}, "news_at": "2026-12-27T10:00:00"}
    assert brain.expire_queue() == 2 and brain._queue("evaluated") == [fresh]            # a card that fails holds nobody up
    (tk, lean, found, via, _), k = next(x for x in got if x[0][0] == "XYZ")
    assert (lean, via, found["seen"], found["link"], k["lead_id"]) == ("short", "sonnet", "2026-12-27", "the plant burned down", old) and found["what"]
    assert brain.expire_queue() == 0 and len(got) == 2


def test_the_day_of_the_pick_is_not_the_day_of_the_news_and_a_rival_does_not_get_the_victims_direction(world, monkeypatch):
    from tradebot import cards
    got = {}
    monkeypatch.setattr(cards, "add", lambda tk, lean, found, *a, **k: got.update({tk: (lean, found["seen"], found["settles"])}) or 7)
    flag = dict(created_at=db.utcnow() - dt.timedelta(hours=22), signal_kind="emergency")
    with db.session() as s:
        pick = _pick(s, "XYZ", .9)
        s.get(db.Lead, pick).created_at = flag["created_at"]
        s.get(db.Item, s.get(db.Lead, pick).item_id).meta = {"candidate": {"direction_lean": "long", "should_happen": "a vote on 2027-01-20"}, "news_at": None}
    for tk in ("VICTIM", "RIVAL"):
        with db.session() as s:
            s.get(db.Item, s.get(db.Lead, _flag(tk, title=f"{tk} burns", **flag)).item_id).triage = {"tickers": ["VICTIM", "RIVAL"], "direction": "down"}
    assert brain.expire_queue() == 3
    assert got["XYZ"] == ("long", "", "a vote on 2027-01-20") and (got["VICTIM"][0], got["RIVAL"][0]) == ("short", "unclear") and got["RIVAL"][1]
    ctx, _ = evaluate._context(db.utcnow() - dt.timedelta(hours=1))
    assert "WENT TO THE TWO READERS" in ctx and "RIVAL burns" in ctx                      # Sonnet sees where its picks went, or it picks them again


def test_an_idea_that_left_the_queue_meanwhile_does_not_take_a_place(asked, monkeypatch):
    with db.session() as s:
        ids = [_pick(s, tk, p, theme=tk) for tk, p in (("ONE", .9), ("TWO", .8), ("SIX", .7))]
    ran = []

    def research(lid, fast=False):
        ran.append(lid)
        with db.session() as s:
            s.get(db.Lead, lid).status = "dismissed"
            s.get(db.Lead, ids[1]).status = "expired"
    monkeypatch.setattr(brain, "research_lead", research)
    monkeypatch.setattr(brain, "_refused", lambda lid: False)
    brain.research_top(2)
    assert ran == [ids[0], ids[2]]
