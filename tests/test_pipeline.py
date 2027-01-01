"""End to end with fake models and prices: Haiku flag -> Sonnet shortlist -> Opus thesis -> paper trade -> exit -> ledger."""
import datetime as dt
import shutil
from pathlib import Path

import pytest

from tradebot import brain, db, evaluate, execution, ledger, review, simbroker
from tradebot.config import Settings

REPO = Path(__file__).resolve().parents[1]
CHECKS = ["real_and_size", "noticed", "transmission", "reversal", "override", "reaction"]


class FakeClaude:
    def __init__(self):
        self.calls = []

    def parse(self, purpose, model, system, user, schema, **kw):
        self.calls.append((purpose, model))
        if purpose == "triage":
            return brain.TriageOut(kind="data", tickers=["XYZ"], driver="Record players for XYZ's new game",
                                   novelty=0.9, materiality=0.8, urgency="soon", reason="first-hand counts")
        if purpose == "evaluate":
            return evaluate.Shortlist(candidates=[evaluate.Candidate(
                tickers=["XYZ"], direction_lean="long", driver="Record players for XYZ's new game", why_now="week 2 still rising",
                angle="check revenue share vs size", measurable_by="Steam player counts", sources=["https://example.com/a"],
                urgency="soon", priority=4)], passed_on=[])
        if purpose == "thesis_extract":
            return brain.ThesisOut(
                has_thesis=True, ticker="XYZ", security_type="consumer-gaming", driver="Record players", mechanism="sales",
                direction="long", probability=0.6, expected_move_pct=20, horizon_days=10,
                checks=[brain.Check(name=n, verdict="pass", reasoning="") for n in CHECKS], catalysts=["update"],
                kill_criteria=["players fade"], hedge_idea="", monitor=[], situation_updates=[], summary="buy XYZ",
                diligence=brain.Diligence(filings_reviewed="x", earnings_quality="x", product_scope="x", buyer_channel="x",
                                          materiality="x", competition="x", consensus_and_guidance="x", unverified=[]))
        raise AssertionError(purpose)

    def research(self, purpose, model, system, user, **kw):
        self.calls.append((purpose, model))
        assert "EVALUATOR SHORTLIST" in user   # Opus sees Sonnet's angle
        assert "FACT SHEET XYZ" in user        # and the look-ups done by code
        return "note: thesis holds"


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    shutil.copytree(REPO / "config", tmp_path / "config")
    (tmp_path / "knowledge").mkdir()
    s = Settings(pipeline_budget_usd_month=300, knowledge_dir=tmp_path / "knowledge", ledger_dir=tmp_path / "ledger")
    for mod in ("tradebot.config", "tradebot.brain", "tradebot.evaluate", "tradebot.execution", "tradebot.budget",
                "tradebot.broker", "tradebot.simbroker", "tradebot.ledger", "tradebot.review"):
        monkeypatch.setattr(f"{mod}.get_settings", lambda: s, raising=False)
    db.init_db(f"sqlite:///{tmp_path}/p.db")
    fake = FakeClaude()
    monkeypatch.setattr(brain, "claude", lambda: fake)
    monkeypatch.setattr(evaluate, "claude", lambda: fake)
    monkeypatch.setattr(brain, "diligence_budget_left", lambda: False)
    monkeypatch.setattr(brain, "untradable", lambda t, since=None, least=None: None)
    monkeypatch.setattr(brain, "no_prices_at_all", lambda: False)
    prices = {"XYZ": 100.0, "SPY": 500.0}
    monkeypatch.setattr(simbroker, "quote", lambda sym: prices[sym])
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda sym: 1.0)
    monkeypatch.setattr(simbroker, "market_open", lambda sym=None, now=None: True)
    monkeypatch.setattr(simbroker, "session_start", lambda sym, now=None: db.utcnow() - dt.timedelta(hours=5))      # past every wait for a place or a loan
    monkeypatch.setattr(simbroker.SimBroker, "daily_bars", lambda self, sym, limit=120: [dict(h=101, l=99, c=100)] * 30)
    monkeypatch.setattr("tradebot.market.snapshot", lambda t: {"symbol": t, "last": prices[t]})
    monkeypatch.setattr("tradebot.market.move_since", lambda t, since: 0.0)
    monkeypatch.setattr("tradebot.facts.sheet", lambda t, since: f"FACT SHEET {t}")
    monkeypatch.setattr("tradebot.facts.brief", lambda rows: {r: "price 100, 5d +0.0%" for r in rows})
    bars = tuple((f"2026-11-{d:02d}", 100, 101, 99, 100) for d in range(1, 28))
    monkeypatch.setattr(ledger, "history", lambda sym: bars)
    monkeypatch.setattr("tradebot.telegram.send", lambda *a, **k: None)
    simbroker.SimBroker().reset(10000)
    with db.session() as x:
        db.kv_set(x, "sim_reset_day", "")           # the account did not begin today
    return fake, prices


def test_full_autonomous_chain(world):
    fake, prices = world
    with db.session() as s:
        s.add(db.Item(source="steam", source_tier=1, external_id="1", title="XYZ game record", text="players 170k"))
    assert brain.triage_pending() == 1
    assert evaluate.run() == 1
    with db.session() as s:
        raw = s.scalars(db.select(db.Lead).where(db.Lead.signal_kind != "evaluated")).one()
        assert raw.status == "reviewed"          # Haiku's flag was looked at by Sonnet
    tids = brain.research_top()
    assert len(tids) == 1
    models = {p: m for p, m in fake.calls}
    assert models["triage"].startswith("claude-haiku") and models["evaluate"].startswith("claude-sonnet")
    assert models["research"].startswith("claude-opus")
    # the thesis is on the record before any trade
    leads = {l["source"]: l for l in ledger.load("leads")}
    assert leads["sonnet"]["stance"] == "watch_long" and leads["sonnet"]["via"] == "feed"         # Sonnet's pick is scored on its own
    assert "- sonnet from feed: none finished yet (1 still running)" in ledger.source_summary()
    assert leads["opus"]["thesis_id"] == tids[0]
    assert ledger.load("predictions")[0]["auto"]["op"] == "move_pct_ge"
    ids = execution.propose_for_thesis(tids[0])
    assert execution.execute_approved() == 1      # paper autotrade: no human needed
    execution.sync_fills()
    trade = ledger.load("trades")[0]
    opus = next(l for l in ledger.load("leads") if l["source"] == "opus")
    assert trade["status"] == "open" and trade["managed_by"] == "bot" and opus["acted"] is True
    with db.session() as s:
        stop = s.get(db.Proposal, ids[0]).stop_price
    prices["XYZ"] = stop - 1
    assert execution.manage_exits() == 1
    trade = ledger.load("trades")[0]
    assert trade["status"] == "closed" and trade["exit_reason"] == "stop"
    text = review.build()
    assert "sonnet" in ledger.source_summary() and "opus" in ledger.source_summary()
    assert "DAILY REVIEW" in text and "1 new theses" in text and "(Opus)" in text and "Scorecard: 1 closed" in text
    short = review.brief()
    assert "Paper account $" in short and "Closed 1:\n  XYZ: -$" in short and "we said it rises (hit its stop)" in short and "Opened 1:\n  XYZ rises (Opus): " in short and "Finished trades: 1, none of them made money." in short
    assert len(short) < 1100 and "resolved" not in short


def test_profit_of_a_trade_is_what_the_account_made(world, monkeypatch):
    fake, prices = world
    monkeypatch.setattr(simbroker, "_slippage", lambda s: .004)
    monkeypatch.setattr("tradebot.borrow.look", lambda s: (100.0, 9000))
    monkeypatch.setattr("tradebot.borrow.refusal", lambda s, q: None)
    br = simbroker.SimBroker()
    pid = execution.propose_for_thesis(_thesis("XYZ", direction="short"))[0]
    execution.execute_approved(), execution.sync_fills()
    with db.session() as s:
        db.kv_set(s, "sim_borrow_date", (dt.datetime.now(simbroker.NY).date() - dt.timedelta(days=2)).isoformat())
    assert br.charge_borrowing() > 0
    prices["XYZ"] = 150.0
    assert execution.manage_exits() == 1
    with db.session() as s:
        p = s.get(db.Proposal, pid)
        assert p.exit_price == pytest.approx(150.6) and p.pnl_usd == pytest.approx(float(br.account()["equity"]) - 10000)
        assert db.kv_get(s, "sim_borrow_paid") == "{}"


def _pick(db_, ticker, priority, hours_ago=0.0, theme="driver", notes=""):
    item = db.Item(source="evaluator", source_tier=2, external_id=f"{ticker}{priority}{hours_ago}{theme}", title="t", text="EVALUATOR SHORTLIST", triaged=True)
    db_.add(item)
    db_.flush()
    lead = db.Lead(item_id=item.id, tickers=[ticker], theme=theme, signal_kind="evaluated", priority=priority, urgency="soon", notes=notes,
                   created_at=db.utcnow() - dt.timedelta(hours=hours_ago))
    db_.add(lead)
    db_.flush()
    return lead.id


def test_queue_takes_fresh_ideas_first_and_drops_old_ones(world, monkeypatch):
    with db.session() as s:
        ids = dict(old=_pick(s, "OLD", 1.0, 25), waited=_pick(s, "WAIT", 0.9, 18), fresh=_pick(s, "NEW", 0.9, 1), weak=_pick(s, "WEAK", 0.7),
                   broken=_pick(s, "BRK", 1.0, 1, notes="interrupted"))
    seen = []
    monkeypatch.setattr(brain, "research_lead", lambda lid, fast=False: seen.append(lid))
    monkeypatch.setattr("tradebot.budget.left_now", lambda g: 5.0)
    brain.research_top(8)
    assert seen == [ids["fresh"], ids["waited"], ids["weak"], ids["broken"]]
    with db.session() as s:
        assert s.get(db.Lead, ids["old"]).status == "expired"


def test_interrupted_research_is_not_lost_and_the_note_is_paid_once(world, monkeypatch):
    fake, _ = world
    monkeypatch.setattr(brain, "_fact_sheet", lambda t, i: f"FACT SHEET {t}")
    with db.session() as s:
        lid = _pick(s, "XYZ", 0.9)
    good, broken = fake.parse, [True] * 3
    def parse(purpose, *a, **k):
        if purpose == "thesis_extract" and broken:
            broken.pop()
            raise RuntimeError("cut off")
        return good(purpose, *a, **k)
    monkeypatch.setattr(fake, "parse", parse)
    monkeypatch.setattr("tradebot.budget.left_now", lambda g: 5.0)
    assert brain.research_top(1) == []
    with db.session() as s:
        assert s.get(db.Lead, lid).status == "new"
    assert len(brain.research_top(1)) == 1
    assert [p for p, _ in fake.calls].count("research") == 1
    with db.session() as s:
        s.get(db.Lead, lid).status = "researching"              # a restart in the middle
    brain.recover()
    with db.session() as s:
        assert s.get(db.Lead, lid).status == "new"


def test_a_stock_waits_in_the_queue_once(world):
    with db.session() as s:
        first = _pick(s, "XYZ", 0.6, 5, theme="the older reason")
        s.add(db.Lead(item_id=1, tickers=["XYZ"], theme="flag", signal_kind="data", priority=0.5))
    ctx, _ = evaluate._context(db.utcnow() - dt.timedelta(hours=1))
    assert "WAITING FOR THE ANALYST" in ctx and "the older reason" in ctx
    assert evaluate.run() == 1
    with db.session() as s:
        new = [l for l in s.scalars(db.select(db.Lead).where(db.Lead.signal_kind == "evaluated", db.Lead.status == "new"))]
        assert len(new) == 1 and new[0].id != first and s.get(db.Lead, first).status == "merged"
        assert "the older reason" in s.get(db.Item, new[0].item_id).text


def test_watch_theses_go_back_to_opus(tmp_path, monkeypatch):
    import datetime as dt
    db.init_db(f"sqlite:///{tmp_path}/w.db")
    monkeypatch.setattr(brain, "untradable", lambda t: None)
    monkeypatch.setattr("tradebot.market.move_since", lambda t, since: 1.0)
    with db.session() as s:
        s.add(db.Thesis(ticker="BRBR", driver="whey costs easing", mechanism="m", direction="long", probability=0.5,
                        expected_move_pct=20, horizon_days=20, tier="watch", checks=[], summary="s",
                        catalysts=["Nov 17 report"], opened_at=db.utcnow() - dt.timedelta(days=6)))
    assert brain.recheck_watch() == 1
    assert brain.recheck_watch() == 0     # only once
    with db.session() as s:
        lead = s.scalars(db.select(db.Lead)).one()
        assert lead.signal_kind == "evaluated" and lead.tickers == ["BRBR"]


def test_rejections_are_paper_tracked_at_every_stage(world, monkeypatch):
    fake, prices = world

    def parse(purpose, model, system, user, schema, **kw):
        if purpose == "triage":
            return brain.TriageOut(kind="data", tickers=["XYZ"], driver="weak hint", novelty=0.5, materiality=0.4,
                                   urgency="slow", reason="minor", direction="up")
        if purpose == "evaluate":
            return evaluate.Shortlist(candidates=[], passed_on=[evaluate.Passed(ticker="ABC", lean="short",
                                                                                reason="down 12% in the two sessions since 3 December", kind="moved", idea="ABC loses share", should_happen="ABC reports sales down 5% or more on 2027-02-03 in its quarterly report")])
        return FakeClaude.parse(fake, purpose, model, system, user, schema, **kw)
    monkeypatch.setattr(fake, "parse", parse)
    with db.session() as s:
        s.add(db.Item(source="news", source_tier=4, external_id="2", title="t", text="x"))
    brain.triage_pending()                  # priority below the bar -> Haiku discard, tracked
    prices["ABC"] = 50.0
    with db.session() as s:
        s.add(db.Lead(item_id=1, tickers=["XYZ"], theme="t", signal_kind="data", priority=0.3, urgency="soon"))
    evaluate.run()                          # Sonnet passes on ABC and quietly drops XYZ
    stages = sorted((l["stage"], l["ticker"], l.get("implied")) for l in ledger.load("leads") if l["stance"] == "rejected")
    assert ("haiku", "XYZ", "long") in stages and ("sonnet", "ABC", "short") in stages and ("sonnet", "XYZ", "long") in stages
    abc = next(x for x in ledger.load("leads") if x["ticker"] == "ABC")
    assert abc["by"] == "2027-02-03" and "sales down 5%" in abc["should"]          # somebody can check it later
    assert "still running" in ledger.rejection_summary() or "without a direction" in ledger.rejection_summary()


def test_untradable_filters_illiquid_and_repeats(world, monkeypatch):
    import datetime as dt
    monkeypatch.undo()   # use the real filter, with fake bars
    from tradebot import market, simbroker
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.0)
    monkeypatch.setattr(market, "bars", lambda s, r="3mo": [dict(c=0.5 if s == "PENNY" else 50, v=10_000 if s == "THIN" else 1_000_000)] * 30)
    assert "below floor" in brain.untradable("PENNY")
    assert "illiquid" in brain.untradable("THIN") and brain.untradable("THIN", least=1) is None
    assert brain.untradable("BIG") is None
    with db.session() as s:
        s.add(db.Thesis(ticker="BIG", driver="d", mechanism="m", direction="long", probability=0.5, expected_move_pct=10,
                        horizon_days=10, tier="watch", checks=[], summary="s"))
    assert "already researched" in brain.untradable("BIG")


def test_emergency_lane_goes_through_sonnet_then_opus(world, monkeypatch):
    fake, prices = world
    seen = []

    def parse(purpose, model, system, user, schema, **kw):
        seen.append((purpose, model))
        if purpose == "triage":
            return brain.TriageOut(kind="official", tickers=["XYZ"], driver="FDA approves XYZ drug early", novelty=0.9,
                                   materiality=0.9, urgency="now", reason="breaking", direction="up")
        if purpose == "evaluate_emergency":
            lid = int(user.split("lead#")[1].split(" ")[0])
            return evaluate.EmergencyCheck(verdicts=[evaluate.Emergency(lead_id=lid, emergency=True, tickers=["XYZ"],
                                                                        direction_lean="long", why="surprise approval",
                                                                        angle="check label scope")])
        return FakeClaude.parse(fake, purpose, model, system, user, schema, **kw)
    monkeypatch.setattr(fake, "parse", parse)
    monkeypatch.setattr(fake, "research", lambda purpose, model, system, user, **kw: seen.append((purpose, model)) or "note")
    monkeypatch.setattr("tradebot.diligence.run", lambda brief, fast=False: {
        "final_tier": "small", "verdict": {"probability": 0.6, "expected_move_pct": 20, "horizon_days": 5}, "cap_reasons": []})
    with db.session() as s:
        s.add(db.Item(source="fda", source_tier=1, external_id="e1", title="FDA approves", text="approved"))
    brain.triage_pending()
    tids = brain.fast_lane()
    assert len(tids) == 1
    order = [p for p, _ in seen]
    assert order.index("evaluate_emergency") < order.index("research_fast")
    assert dict(seen)["evaluate_emergency"].startswith("claude-sonnet") and dict(seen)["research_fast"].startswith("claude-opus")
    assert brain.fast_lane() == []          # the same flag is never re-checked


def test_armed_price_trigger_turns_watch_into_trade(world, monkeypatch):
    fake, prices = world
    from tradebot import armed
    monkeypatch.setattr(armed, "_local_price", lambda s: prices[s])
    with db.session() as s:
        th = db.Thesis(ticker="XYZ", driver="credit stress", mechanism="m", direction="short", probability=0.4,
                       expected_move_pct=15, horizon_days=10, tier="watch", checks=[], summary="s", meta={"origin": "claude_code_session"})
        s.add(th)
        s.flush()
        tid = th.id
    assert armed.arm(tid, [brain.Trigger(kind="price", direction="short", op="close_below", level=95,
                                         description="breaks 95 support"),
                           brain.Trigger(kind="event", direction="short", keywords=["xyz", "loan", "pulled"],
                                         description="loan pulled")]) == 2
    assert armed.check() == []               # 100 > 95: nothing fires
    prices["XYZ"] = 94.0
    assert len(armed.check()) == 1
    with db.session() as s:
        statuses = sorted(o.status for o in s.scalars(db.select(db.ArmedOrder)))
        assert statuses == ["cancelled", "fired"]
        p = s.scalars(db.select(db.Proposal)).one()
        assert p.side == "sell" and p.state == "approved"
    assert any(l["source"] == "opus_armed" for l in ledger.load("leads"))


def test_a_price_trigger_of_opus_is_only_written_down(world, monkeypatch):
    """Its "watch, and sell below 95" lost 6% a time in the old cases: twenty more on paper before one trades."""
    from tradebot import armed, ledger
    _, prices = world
    monkeypatch.setattr(armed, "_local_price", lambda s: prices[s])
    said = []
    monkeypatch.setattr("tradebot.telegram.send_later", lambda text, **k: said.append(text))
    monkeypatch.setattr(ledger, "add_lead", lambda *a, **k: said.append(k["source"]))
    tid = _watch()
    armed.arm(tid, [brain.Trigger(kind="price", direction="short", op="close_below", level=95, description="breaks 95")])
    prices["XYZ"] = 94.0
    assert len(armed.check()) == 1 and armed.check() == []
    with db.session() as s:
        th = s.get(db.Thesis, tid)
        assert (th.tier, th.status) == ("watch", "open") and "below 95" in th.meta["armed_fired"] and not s.scalars(db.select(db.Proposal)).all()
    assert "opus_armed" in said and any("only on paper" in x for x in said)


def _watch(ticker="XYZ", **meta):
    with db.session() as s:
        th = db.Thesis(ticker=ticker, driver="d", mechanism="m", direction="short", probability=0.4, expected_move_pct=15,
                       horizon_days=10, tier="watch", checks=[], summary="s", meta={"fast": True} | meta)
        s.add(th)
        s.flush()
        return th.id


def test_event_trigger_ignores_own_items_and_denials(world, monkeypatch):
    from tradebot import armed
    checked = []

    def happened(desc, direction, item, set_on):
        checked.append(item[1])
        return armed.TriggerMatch(satisfied="pulled" in item[1] and "not" not in item[1], reason="r")
    monkeypatch.setattr(armed, "_really_happened", happened)
    monkeypatch.setattr(brain, "research_lead", lambda lid, fast=False: None)
    tid = _watch()
    armed.arm(tid, [brain.Trigger(kind="event", direction="short", keywords=["xyz", "loan"], description="XYZ loan pulled")])

    def item(src, title, n):
        with db.session() as s:
            s.add(db.Item(source=src, source_tier=2, external_id=f"{src}{n}", title=title, text="", published_at=db.utcnow()))
    for n, src in enumerate(sorted(armed.INTERNAL_SOURCES)):
        item(src, "Armed trigger fired: XYZ loan pulled", n)
    assert armed.check() == [] and checked == []                 # the bot's own notes never count
    item("news", "XYZ says loan not pulled", 1)
    assert armed.check() == [] and len(checked) == 1
    assert armed.check() == [] and len(checked) == 1             # a refused item is not paid for twice
    item("news", "XYZ loan pulled by lenders", 2)
    assert len(armed.check()) == 1
    tid2 = _watch()
    armed.arm(tid2, [brain.Trigger(kind="event", direction="short", keywords=["xyz", "loan"], description="again")])
    assert armed.check() == []                                   # one re-check per ticker per day


def test_the_reader_of_a_trigger_knows_the_dates(world, monkeypatch):
    import datetime as dt
    from types import SimpleNamespace
    from tradebot import armed, llm
    said = []
    monkeypatch.setattr(llm, "claude", lambda: SimpleNamespace(parse=lambda *a, **k: said.append(a) or armed.TriggerMatch(satisfied=False, reason="old")))
    armed._really_happened("XYZ stock offering", "short", (1, "XYZ equity rights offering", None, "December 2023", None), dt.datetime(2026, 12, 20))
    assert "TRIGGER set on 20 December 2026" in said[0][3] and "ITEM published (date unknown)" in said[0][3]


def test_watch_ideas_do_not_get_the_full_diligence(world, monkeypatch):
    called = []
    monkeypatch.setattr("tradebot.diligence.run", lambda brief, fast=False: called.append(brief))
    monkeypatch.setattr(brain, "diligence_budget_left", lambda: True)
    _watch()
    assert brain.followup_diligence() == 0 and called == []


def test_small_account_can_take_a_small_position_in_an_expensive_stock(world):
    from tradebot import risk
    bars = [dict(h=850, l=800, c=825)] * 30
    sz = risk.size("small", "long", 830, 10_000, bars, 8.7)
    assert sz and 0 < sz.qty < 1 and sz.risk_usd <= 25.01


def _thesis(tk, theme="single company", direction="long", **meta):
    with db.session() as s:
        t = db.Thesis(ticker=tk, security_type=theme, driver="d", mechanism="m", direction=direction, probability=.6, expected_move_pct=10,
                      horizon_days=9, tier="small", checks=[], summary="s", meta=meta)
        s.add(t)
        s.flush()
        return t.id


def _state(symbol):
    with db.session() as s:
        return [(p.state, p.note) for p in s.scalars(db.select(db.Proposal).where(db.Proposal.symbol == symbol))]


def test_the_end_of_tax_selling_is_one_bet_whatever_the_label(world):
    fake, prices = world
    prices.update({f"TX{i}": 100.0 for i in range(6)})
    ids = [_thesis(f"TX{i}", th, "short" if i == 4 else "long", source="readers") for i, th in enumerate(["activist turnaround", "AI data center financing", "refinery deal", "critical minerals", "fund flows", "gene therapy"])]
    with db.session() as s:
        for i, text in zip(ids, ["Year-end tax selling should fade", "Tax-loss pressure is ending", "tax selling ends within days", "tax loss sales are nearly over", "Year-end selling helps", "a new contract"]):
            s.get(db.Thesis, i).mechanism = text
    got = [bool(execution.propose_for_thesis(i)) for i in ids]
    assert got == [True, True, True, False, True, True]             # the fourth buy is one too many; a short and another reason are not
    with db.session() as s:
        assert "end of tax selling" in str(s.scalars(db.select(db.Decision).where(db.Decision.kind == "proposal_blocked")).all()[-1].payload)


def test_no_more_than_three_reader_positions_on_one_theme(world):
    fake, prices = world
    prices |= {f"TH{i}": 100.0 for i in range(9)}
    themes = ["AI credit stress", "ai memory rebound", "AI capex unwind", "ai power demand", "single company", "single company"]
    ids = [_thesis(f"TH{i}", th, source="readers") for i, th in enumerate(themes)]
    assert [bool(execution.propose_for_thesis(i)) for i in ids] == [True, True, True, False, True, True]
    # the research desk writes a kind of stock there, not a bet: four biotechs are four ideas
    assert all(execution.propose_for_thesis(_thesis(f"TH{i}", "biotech-binary")) for i in (6, 7, 8))


def test_readers_keep_places_for_shorts_in_volatile_stocks(world):
    fake, prices = world
    prices |= {f"TH{i}": 100.0 for i in range(13)}
    go = lambda i, d, swing: bool(execution.propose_for_thesis(_thesis(f"TH{i}", "single company", direction=d, source="readers", swing=swing)))
    assert [go(i, "long", 6.0) for i in range(5)] == [True] * 5 and [go(i, "short", 2.0) for i in range(5, 9)] == [True] * 3 + [False]
    assert not go(9, "long", 6.0) and go(10, "short", 4.4)
    assert execution.propose_for_thesis(_thesis("TH11", "biotech"))            # the research desk's own longs are not counted


def test_one_position_per_name(world):
    assert execution.propose_for_thesis(_thesis("XYZ"))
    assert not execution.propose_for_thesis(_thesis("XYZ"))
    assert not execution.propose_for_thesis(_thesis("XYZ", direction="short"))


def test_a_gap_at_the_open_cancels_a_waiting_buy(world, monkeypatch):
    fake, prices = world
    monkeypatch.setattr(simbroker, "market_open", lambda sym=None, now=None: False)
    execution.propose_for_thesis(_thesis("XYZ"))
    assert execution.execute_approved() == 0 and _state("XYZ")[0][0] == "approved"
    monkeypatch.setattr(simbroker, "market_open", lambda sym=None, now=None: True)
    prices["XYZ"] = 140.0
    assert execution.execute_approved() == 0
    assert _state("XYZ")[0][0] == "canceled" and "not chasing" in _state("XYZ")[0][1]


def test_a_short_nobody_lends_is_cancelled_with_the_reason(world, monkeypatch):
    from tradebot import borrow
    monkeypatch.setattr(borrow, "table", lambda: {"XYZ": (320.0, 0)})
    execution.propose_for_thesis(_thesis("XYZ", direction="short"))
    assert execution.execute_approved() == 0
    assert _state("XYZ")[0][0] == "canceled" and "cannot be borrowed" in _state("XYZ")[0][1]


def test_shares_nobody_lends_at_the_bell_are_asked_for_until_the_early_afternoon(world, monkeypatch):
    """On 29 December 2026 the year's first short in Hong Kong was gone a minute after the opening."""
    from tradebot import borrow
    lent = {"XYZ": (320.0, 0), "NEVER": (5.0, 0), "FAST": (5.0, 10**6)}
    world[1].update(NEVER=100.0, FAST=100.0)
    monkeypatch.setattr(borrow, "table", lambda: lent)
    opened = [db.utcnow() - dt.timedelta(minutes=1)]
    monkeypatch.setattr(simbroker, "session_start", lambda sym, now=None: opened[0])
    for tk in ("XYZ", "NEVER", "FAST"):
        execution.propose_for_thesis(_thesis(tk, direction="short"))
    assert execution.execute_approved() == 1 and _state("FAST")[0][0] == "submitted" and _state("XYZ")[0][0] == _state("NEVER")[0][0] == "approved"
    lent["XYZ"] = (12.0, 50_000)
    opened[0] -= dt.timedelta(hours=2)
    assert execution.execute_approved() == 1 and _state("XYZ")[0][0] == "submitted" and _state("NEVER")[0][0] == "approved"
    opened[0] -= dt.timedelta(hours=1)
    assert execution.execute_approved() == 0 and _state("NEVER")[0][0] == "canceled" and "cannot be borrowed: 0 shares" in _state("NEVER")[0][1]


def test_stop_and_target_keep_their_distance_from_the_real_fill(world):
    fake, prices = world
    execution.propose_for_thesis(_thesis("XYZ"))
    with db.session() as s:
        p = s.scalars(db.select(db.Proposal)).one()
        plan = p.stop_price / p.entry_ref_price, p.take_profit / p.entry_ref_price
    prices["XYZ"] = 110.0
    execution.execute_approved()
    execution.sync_fills()
    with db.session() as s:
        p = s.scalars(db.select(db.Proposal)).one()
        assert p.state == "filled" and p.fill_price > 110
        assert (p.stop_price / p.fill_price, p.take_profit / p.fill_price) == pytest.approx(plan)
        assert p.risk_usd == pytest.approx(p.qty * (p.fill_price - p.stop_price), rel=1e-3)
    assert execution.manage_exits() == 0      # used to sell at once at a target planned from the old price


def test_reader_trades_wait_for_the_next_open(world, monkeypatch):
    import datetime as dt
    execution.propose_for_thesis(_thesis("XYZ", enter="next_open"))
    start = db.utcnow() - dt.timedelta(hours=2)
    monkeypatch.setattr(simbroker, "session_start", lambda s, now=None: start)
    assert execution.execute_approved() == 0 and _state("XYZ")[0][0] == "approved"
    start = db.utcnow() + dt.timedelta(minutes=1)                    # the next session has begun after the idea was written
    assert execution.execute_approved() == 1


def test_a_stock_banned_overnight_is_not_bought_at_the_open(world, monkeypatch):
    from tradebot import facts
    pid = execution.propose_for_thesis(_thesis("XYZ"))
    monkeypatch.setattr(facts, "no_buy", lambda t: ["the company filed for new shares"])
    assert pid and execution.execute_approved() == 0
    assert _state("XYZ")[0][0] == "canceled"


def test_an_order_that_cannot_fill_gives_its_slot_back(world, monkeypatch):
    import datetime as dt
    monkeypatch.setattr(simbroker, "market_open", lambda sym=None, now=None: False)
    execution.propose_for_thesis(_thesis("XYZ"))
    with db.session() as s:
        s.scalars(db.select(db.Proposal)).one().created_at = db.utcnow() - dt.timedelta(days=6)
    execution.execute_approved()
    assert _state("XYZ")[0][0] == "canceled" and execution.propose_for_thesis(_thesis("XYZ"))


def test_the_evaluator_sees_the_release_and_the_terms(world):
    with db.session() as s:
        it = db.Item(source="sec/8-K", source_tier=1, external_id="two", title="8-K - Abc (ABC)", text="RELEASE: " + "glad " * 520 + "\n\nTHE REPORT ITSELF: Item 3.02 sold at $1.05 a share " + "x " * 900, triage={})
        s.add(it)
        s.flush()
        s.add(db.Lead(item_id=it.id, tickers=["ABC"], theme="flag", signal_kind="official", priority=0.5))
    line = next(l for l in evaluate._context(db.utcnow() - dt.timedelta(hours=1))[0].split("\n") if "text: RELEASE" in l)
    assert "THE REPORT ITSELF: Item 3.02 sold at $1.05" in line and len(line) < 1300


def _bet_on_a_report(monkeypatch, exits):
    said = []
    tid = _thesis("XYZ", source="earnings", enter="next_open", first="2027-02-04", out="2027-02-08", exits=exits)
    with db.session() as s:
        s.get(db.Thesis, tid).opened_at = db.utcnow() - dt.timedelta(hours=9)
    monkeypatch.setattr(execution, "utcnow", lambda: dt.datetime(2027, 2, 4, 15, 0))
    [pid] = execution.propose_for_thesis(tid)
    with db.session() as s:
        s.get(db.Proposal, pid).created_at = dt.datetime(2027, 2, 4, 6)
    assert execution.execute_approved() == 1
    execution.sync_fills()
    monkeypatch.setattr("tradebot.telegram.send_later", lambda t, topic="": said.append(t))
    return pid, said


def test_a_bet_on_a_report_is_held_through_it_and_sold_on_its_day(world, monkeypatch):
    """With the desk's own exits it was sold at its entry price the day before the report, or kept for weeks after a good one."""
    from tradebot import earnings
    pid, said = _bet_on_a_report(monkeypatch, earnings._exits(18.0))
    for at, px, sold in ((dt.datetime(2027, 2, 4, 16), 112, 0), (dt.datetime(2027, 2, 4, 20), 99, 0), (dt.datetime(2027, 2, 5, 14, 31), 130, 0), (dt.datetime(2027, 2, 5, 20), 119, 0),
                         (dt.datetime(2027, 2, 8, 14, 31), 121, 1)):
        world[1]["XYZ"] = px
        monkeypatch.setattr(execution, "utcnow", lambda at=at: at)
        assert execution.manage_exits() == sold
    with db.session() as s:
        assert s.get(db.Proposal, pid).exit_reason == "time_stop"
    assert "EXIT XYZ" in said[-1] and "dividend" not in said[-1]


@pytest.mark.parametrize("at, sent", [(dt.datetime(2027, 2, 4, 20, 55), 1), (dt.datetime(2027, 2, 4, 21, 0), 0), (dt.datetime(2027, 2, 5, 15, 0), 0)])
def test_an_order_left_over_from_the_day_before_the_report_is_called_off(world, monkeypatch, at, sent):
    tid = _thesis("XYZ", source="earnings", enter="next_open", first="2027-02-04", out="2027-02-08")
    with db.session() as s:
        s.get(db.Thesis, tid).opened_at = dt.datetime(2027, 2, 4, 6)
    monkeypatch.setattr(execution, "utcnow", lambda: dt.datetime(2027, 2, 4, 6))
    [pid] = execution.propose_for_thesis(tid)
    with db.session() as s:
        s.get(db.Proposal, pid).created_at = dt.datetime(2027, 2, 4, 6)
    monkeypatch.setattr(execution, "utcnow", lambda: at)
    monkeypatch.setattr(simbroker, "session_start", lambda sym, now=None: at.replace(hour=14, minute=30))
    assert execution.execute_approved() == sent
    with db.session() as s:
        p = s.get(db.Proposal, pid)
        assert p.state == ("submitted" if sent else "canceled") and (sent or p.note == "too late: the report it is about may be out since 2027-02-04")
