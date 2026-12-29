"""Faults that earlier reviews wrote down and left: a question that costs the opening, a check that waits for a model, two jobs that write into one row, a paused desk that goes on trading."""
import datetime as dt
import threading

import pytest
from test_cards import ASK, FULL, Reader, desk, get  # noqa: F401  (desk is a fixture)
from test_pipeline import _thesis, _watch, world  # noqa: F401  (world is a fixture)

from tradebot import armed, brain, cards, db, execution, main, plain, simbroker, telegram

UTC = lambda *a: dt.datetime(*a, tzinfo=dt.UTC)


# ---------- 1. a question does not cost the opening ----------

@pytest.mark.parametrize("symbol,now,bell", [
    ("CART", UTC(2026, 12, 29, 13, 40), dt.datetime(2026, 12, 29, 14, 30)), ("CART", UTC(2026, 12, 29, 14, 30), dt.datetime(2026, 12, 30, 14, 30)),
    ("CART", UTC(2026, 12, 31, 21, 50), dt.datetime(2027, 1, 4, 14, 30)), ("7203.T", UTC(2026, 12, 28, 21, 50), dt.datetime(2026, 12, 29, 0, 0)),
    ("7203.T", UTC(2026, 12, 30, 21, 50), dt.datetime(2027, 1, 4, 0, 0)), ("BTC-USD", UTC(2026, 12, 29, 13, 40), None)])
def test_the_next_opening(symbol, now, bell):
    assert simbroker.next_start(symbol, now) == bell


def _asked(monkeypatch, bell_in, **first):
    """A card whose first reader has asked for one fact twenty minutes ago; its share opens in `bell_in` minutes."""
    log, left = {"calls": []}, [bell_in + 20]
    monkeypatch.setattr(simbroker, "next_start", lambda s, now=None: db.utcnow() + dt.timedelta(minutes=left[0]), raising=False)
    monkeypatch.setattr(cards, "claude", lambda: Reader(log, reader_card_a=dict(missing_fact=ASK, chance_it_turns=.5) | first))
    i = cards.add("CART", "short", FULL(), "free", 5)
    cards.advance()
    cards.read()
    assert get(i).status == "looking"
    with db.session() as s:
        s.get(db.Mission, get(i).lookup_id).created_at = db.utcnow() - dt.timedelta(minutes=20)
    left[0] = bell_in
    cards.advance()
    return get(i), [p for p, _ in log["calls"]]


def test_a_question_does_not_cost_the_opening_the_trade_was_made_for(desk, monkeypatch):  # noqa: F811
    """Asked at 13:40 UTC, up to three hours of waiting: New York opens at 14:30."""
    c, calls = _asked(monkeypatch, bell_in=29)
    assert c.status == "traded" and calls == ["reader_card_a", "reader_card_b"]           # he wanted it as it stood; the second reader decides
    with db.session() as s:
        assert list(db.rules_todo(s)) == [str(c.thesis_id)] and s.get(db.Mission, c.lookup_id).status == "expired"


def test_with_time_before_the_opening_the_fact_is_waited_for(desk, monkeypatch):  # noqa: F811
    assert _asked(monkeypatch, bell_in=45)[0].status == "looking"


def test_a_no_waits_for_its_fact_although_the_market_opens(desk, monkeypatch):  # noqa: F811
    assert _asked(monkeypatch, bell_in=29, trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%")[0].status == "looking"        # without the fact it is no trade: nothing is lost


def test_nobody_is_sent_when_the_market_is_about_to_open(desk, monkeypatch):  # noqa: F811
    log = {"calls": []}
    monkeypatch.setattr(simbroker, "next_start", lambda s, now=None: db.utcnow() + dt.timedelta(minutes=20), raising=False)
    monkeypatch.setattr(cards, "claude", lambda: Reader(log, reader_card_a=dict(missing_fact=ASK, chance_it_turns=.5)))
    i = cards.add("CART", "short", FULL(), "free", 5)
    cards.advance()
    assert len(cards.read()) == 1 and get(i).status == "traded" and "asked" not in get(i).boxes


# ---------- 2. what nobody checks is said ----------

def test_the_page_says_that_a_longer_promise_is_not_looked_up():
    why = plain.of(db.Thesis(meta={"source": "hk_unlock"}))["why"]
    assert "not checked" in why.lower() and "promised" in why and len(why) <= 200


# ---------- 3. the check of the triggers waits for no research ----------

def _news(tk="XYZ"):
    armed.arm(_watch(tk), [brain.Trigger(kind="event", direction="short", keywords=[tk.lower(), "loan"], description=f"{tk} loan pulled")])
    with db.session() as s:
        s.add(db.Item(source="news", source_tier=2, external_id=tk, title=f"{tk} loan pulled by lenders", text="", published_at=db.utcnow(), triaged=True))


def test_a_trigger_from_the_news_leaves_its_research_to_the_fast_lane(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(armed, "_really_happened", lambda *a: armed.TriggerMatch(satisfied=True, reason="r"))
    ran = []

    def research(lid, fast=False):
        ran.append((lid, fast))
        with db.session() as s:
            s.get(db.Lead, lid).status = "watch"
    monkeypatch.setattr(brain, "research_lead", research)
    _news()
    assert len(armed.check()) == 1 and ran == []             # the prices of the other ideas are looked at again in three minutes, not after the research
    brain.fast_lane()
    assert len(ran) == 1 and ran[0][1] is True
    assert armed.check() == []
    brain.fast_lane()
    brain.research_top(2)
    assert len(ran) == 1


# ---------- 4. two jobs, one row ----------

def test_an_idea_given_up_while_the_prices_are_asked_is_not_traded(world, monkeypatch):  # noqa: F811
    tid = _watch()
    armed.arm(tid, [brain.Trigger(kind="price", direction="long", op="close_above", level=80, description="breaks out")])

    def price(tk):                   # meanwhile the research job rules on the idea
        brain._recheck_done(db.Item(source="watch_recheck", external_id=f"recheck-{tid}"), None)
        return 100.0
    monkeypatch.setattr(armed, "_local_price", price)
    assert armed.check() == []
    with db.session() as s:
        t, o = s.get(db.Thesis, tid), s.scalars(db.select(db.ArmedOrder)).one()
        assert (t.status, t.tier, o.status) == ("closed", "watch", "cancelled") and s.scalars(db.select(db.Proposal)).all() == []


def test_an_idea_killed_while_the_prices_are_asked_is_not_opened_again(world, monkeypatch):  # noqa: F811
    tid = _watch()
    armed.arm(tid, [brain.Trigger(kind="price", direction="long", op="close_above", level=80, description="breaks out")])

    def price(tk):
        with db.session() as s:
            s.get(db.Thesis, tid).status = "killed"
        return 100.0
    monkeypatch.setattr(armed, "_local_price", price)
    assert armed.check() == []
    with db.session() as s:
        assert s.get(db.Thesis, tid).status == "killed"
    armed.check()
    with db.session() as s:
        assert s.scalars(db.select(db.ArmedOrder.status)).one() == "cancelled"


def _while_another_writes(tid, job):
    """The other job holds the database with a note of its own in the same row; `job` starts meanwhile."""
    inside, go = threading.Event(), threading.Event()

    def other():
        with db.session() as s:
            s.get(db.Thesis, tid).meta = (s.get(db.Thesis, tid).meta or {}) | {"other": True}
            s.flush()
            inside.set()
            go.wait(5)
    t, u = threading.Thread(target=other), threading.Thread(target=job)
    t.start()
    inside.wait(5)
    u.start()
    u.join(.5)                       # it has read what it reads by now, and waits for the other one
    go.set()
    t.join()
    u.join(40)
    with db.session() as s:
        return s.get(db.Thesis, tid).meta


def test_what_another_job_writes_into_an_idea_at_the_same_time_is_kept(world, monkeypatch):  # noqa: F811
    tid = _thesis("XYZ")
    monkeypatch.setattr(execution, "_propose", lambda t: [])
    got = _while_another_writes(tid, lambda: execution.propose_for_thesis(tid))
    assert got.get("other") and got.get("order_checked")
    tid = _thesis("ABC")
    monkeypatch.setattr(telegram, "send", lambda *a, **k: True)
    got = _while_another_writes(tid, telegram.announce_new_theses)
    assert got.get("other") and got.get("announced")


def test_nor_is_it_lost_to_the_plain_words(world, monkeypatch):  # noqa: F811
    tid = _thesis("XYZ")
    with db.session() as s:
        s.add(db.Proposal(thesis_id=tid, symbol="XYZ", side="buy", qty=1, notional=100, entry_ref_price=100, state="approved", role="main", client_order_id="c", rationale="r", expires_at=db.utcnow()))
    said = plain.Plain(why="w", right_if="r", counted="", agrees=True, old="")
    monkeypatch.setattr(plain, "_tries", {})
    monkeypatch.setattr(plain, "claude", lambda: type("C", (), {"parse": lambda self, *a, **k: said})())
    got = _while_another_writes(tid, plain.fill)
    assert got.get("other") and got.get("plain")


def test_nor_to_the_full_review(world, monkeypatch):  # noqa: F811
    tid = _thesis("XYZ", fast=True)
    monkeypatch.setattr(brain, "diligence_budget_left", lambda: True)
    monkeypatch.setattr(brain, "_diligence", lambda *a: {})
    monkeypatch.setattr(brain, "_judged", lambda *a: "small")
    got = _while_another_writes(tid, brain.followup_diligence)
    assert got.get("other") and got.get("full_diligence_done")


# ---------- 5. small things at the opening ----------

def test_the_wait_for_an_uptick_counts_from_its_first_day(monkeypatch):
    monkeypatch.setattr(simbroker, "bid_ban", lambda s: True)
    monkeypatch.setattr(simbroker, "quote", lambda s: 50.0)
    now = simbroker.time.time()
    simbroker._uptick["XYZ"] = [now - 24 * 3600, now - 18 * 3600, 40.0]
    assert simbroker.short_may_fill("XYZ") is False and simbroker.waited_for_uptick("XYZ") == pytest.approx(1440, abs=1)
    simbroker._uptick["XYZ"] = [now - 9 * 86400, now - 8 * 86400, 40.0]                # another order's
    assert simbroker.short_may_fill("XYZ") is False and simbroker.waited_for_uptick("XYZ") < 1


def _held(hours):
    execution.propose_for_thesis(_thesis("XYZ"))
    execution.execute_approved()
    execution.sync_fills()
    with db.session() as s:
        s.scalars(db.select(db.Proposal)).one().hold_until = db.utcnow() + dt.timedelta(hours=hours)


def _states():
    with db.session() as s:
        return [(p.state, p.note) for p in s.scalars(db.select(db.Proposal).order_by(db.Proposal.id))]


def test_a_bet_for_the_opening_at_which_another_trade_in_the_share_leaves(world, monkeypatch):  # noqa: F811
    _held(hours=2)
    assert len(execution.propose_for_thesis(_thesis("XYZ", direction="short"))) == 1
    monkeypatch.setattr(simbroker, "session_start", lambda sym, now=None: db.utcnow())
    assert execution.execute_approved() == 0 and [x for x, _ in _states()] == ["filled", "approved"]                 # the other one is still there: it waits half an hour
    monkeypatch.setattr(simbroker, "session_start", lambda sym, now=None: db.utcnow() - dt.timedelta(hours=1))
    execution.execute_approved()
    assert _states()[1] == ("canceled", "already in XYZ")


def test_the_bet_goes_on_once_the_other_one_has_left(world):  # noqa: F811
    _held(hours=2)
    execution.propose_for_thesis(_thesis("XYZ", direction="short"))
    with db.session() as s:
        s.scalars(db.select(db.Proposal).where(db.Proposal.state == "filled")).one().hold_until = db.utcnow()
    execution.manage_exits()
    assert execution.execute_approved() == 1 and [x for x, _ in _states()] == ["closed", "submitted"]


def test_a_share_that_is_kept_for_days_is_not_bought_twice(world):  # noqa: F811
    _held(hours=40)
    assert execution.propose_for_thesis(_thesis("XYZ")) == [] and len(_states()) == 1


# ---------- 6. /pause ----------

def test_a_paused_desk_opens_no_new_trade_of_a_rule(world, monkeypatch):  # noqa: F811
    from tradebot import fundrights, hkdividends, hkunlock, insiders, newshares, payouts, recorder, scan, specials
    ran = []
    world[1]["ABC"] = 50.0
    for m in (newshares, scan, insiders, specials, payouts, hkunlock, hkdividends, fundrights):
        monkeypatch.setattr(m, "run", lambda m=m: ran.append(m.__name__))
    monkeypatch.setattr(recorder, "catch_up", lambda: None)
    execution.propose_for_thesis(_thesis("XYZ", source="insiders"))
    telegram._command("/pause", "Chat")
    main.rules_cycle()
    assert len(ran) == 8                                     # their lists and their exits are needed in a pause too (test_reviewed_orders)
    assert execution.propose_for_thesis(_thesis("ABC", source="insiders")) == []
    assert execution.execute_approved() == 1                 # an order that was made before still goes its way; /halt stops those
    telegram._command("/unpause", "Chat")
    assert len(execution.propose_for_thesis(_thesis("ABC", source="insiders"))) == 1
