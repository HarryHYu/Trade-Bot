"""What the review of the repaired orders found: a pause that also stopped the lists and the exits of the rules, a window that knew no weekend, an idea that could be ordered twice."""
import datetime as dt
import threading

from test_cards import ASK, FULL, Reader, desk, get  # noqa: F401  (desk is a fixture)
from test_known_orders import _held, _news, _states, _while_another_writes
from test_pipeline import _thesis, _watch, world  # noqa: F401  (world is a fixture)

from tradebot import armed, brain, cards, db, execution, facts, fundrights, main, newshares, simbroker, telegram


def _only(monkeypatch, *keep):
    """rules_cycle with nothing but these rules."""
    from tradebot import hkdividends, hkunlock, insiders, payouts, recorder, scan, specials
    for m in (newshares, scan, insiders, specials, payouts, hkunlock, hkdividends, fundrights):
        if m not in keep:
            monkeypatch.setattr(m, "run", lambda: [])
    monkeypatch.setattr(recorder, "catch_up", lambda: None)


# ---------- /pause: no new trades, but exits and bans go on ----------

def test_a_short_whose_offer_is_called_off_is_closed_although_the_desk_is_paused(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(fundrights.borrow, "look", lambda tk: (5.0, 1_000_000))
    execution.propose_for_thesis(_thesis("XYZ", theme=fundrights.SOURCE, direction="short", source="fund_rights", max_borrow_fee_pct=50))
    execution.execute_approved()
    execution.sync_fills()
    assert _states() == [("filled", "")]
    monkeypatch.setattr(fundrights, "run", lambda: fundrights._drop("XYZ", "the offer is called off"))
    _only(monkeypatch, fundrights)
    telegram._command("/pause", "Chat")
    main.rules_cycle()
    execution.manage_exits()
    with db.session() as s:
        p = s.scalars(db.select(db.Proposal)).one()
        assert (p.state, p.exit_reason) == ("closed", "thesis_killed")          # "exits keep running" is what the answer to /pause promises


def _filing(monkeypatch):
    monkeypatch.setattr(newshares, "check", lambda *a, **k: {"wild": True, "swing": 9.0, "range": 45, "dv": 5e7, "price": 20.0, "why": ""})
    monkeypatch.setattr(newshares.borrow, "look", lambda tk: (5.0, 1_000_000))
    monkeypatch.setattr(newshares.cash, "plenty", lambda *a: "")
    _only(monkeypatch, newshares)
    with db.session() as s:
        s.add(db.Item(source="sec/S-1", source_tier=1, external_id="f1", title="S-1", text="", url="u", meta={"ticker": "XYZ", "form": "S-1"}, published_at=db.utcnow(), triaged=True))


def test_the_ban_on_buying_after_a_filing_is_kept_up_to_date_while_paused(world, monkeypatch):  # noqa: F811
    """The price triggers and the orders that wait go on trading during a pause: without the lists of the rules they buy what files for new shares or was halted."""
    _filing(monkeypatch)
    telegram._command("/pause", "Chat")
    main.rules_cycle()
    assert newshares.flag("XYZ") and facts.no_buy("XYZ")


def test_no_order_for_what_a_rule_finds_while_paused(world, monkeypatch):  # noqa: F811
    _filing(monkeypatch)
    telegram._command("/pause", "Chat")
    main.rules_cycle()
    with db.session() as s:
        assert s.scalars(db.select(db.Thesis.ticker)).all() == ["XYZ"] and s.scalars(db.select(db.Proposal)).all() == [] and db.rules_todo(s) == {}
        assert "paused" in str([d.payload for d in s.scalars(db.select(db.Decision).where(db.Decision.kind == "proposal_blocked"))])
    world[1]["ABC"] = 50.0
    assert len(execution.propose_for_thesis(_thesis("ABC", source="inbox"))) == 1          # what the owner wants is no rule's trade


def test_without_a_pause_it_is_ordered(world, monkeypatch):  # noqa: F811
    _filing(monkeypatch)
    main.rules_cycle()
    assert [x for x, _ in _states()] == ["approved"]


# ---------- one trade leaves, the next one comes ----------

def test_the_trade_that_leaves_on_monday_does_not_block_what_is_decided_on_friday(world, monkeypatch):  # noqa: F811
    """65 hours from the evening to the next opening, 88 over New Year: 17 only fit from Monday to Thursday."""
    for hours in (65, 88):
        monkeypatch.setattr(simbroker, "next_start", lambda s, now=None: db.utcnow() + dt.timedelta(hours=hours, seconds=5))
        with db.session() as s:
            s.query(db.Proposal).delete()
        simbroker.SimBroker().reset(10000)
        _held(hours=hours)
        assert len(execution.propose_for_thesis(_thesis("XYZ", direction="short"))) == 1
    with db.session() as s:                      # one that stays past that opening still does
        s.query(db.Proposal).delete()
    simbroker.SimBroker().reset(10000)
    _held(hours=90)
    assert execution.propose_for_thesis(_thesis("XYZ", direction="short")) == []


def test_an_idea_whose_own_trade_is_about_to_leave_is_not_ordered_again(world):  # noqa: F811
    """A second try after the first had made its order (the database was busy just then): stopped out in between, it would be bought again."""
    _held(hours=2)
    with db.session() as s:
        tid = s.scalars(db.select(db.Proposal.thesis_id)).one()
    assert execution.propose_for_thesis(tid) == [] and len(_states()) == 1


# ---------- an opening that is missed anyway costs no answer ----------

def _wanted(monkeypatch, minutes):
    """A card whose first reader wants the trade and has a question; `minutes` holds the time to the bell."""
    monkeypatch.setattr(simbroker, "next_start", lambda s, now=None: db.utcnow() + dt.timedelta(minutes=minutes[0]))
    monkeypatch.setattr(cards, "claude", lambda: Reader({"calls": []}, reader_card_a=dict(missing_fact=ASK, chance_it_turns=.5)))
    i = cards.add("CART", "short", FULL(), "free", 5)
    cards.advance()
    cards.read()
    return i


def test_two_minutes_before_the_bell_the_answer_is_waited_for(desk, monkeypatch):  # noqa: F811
    """The second reader needs longer than that: the trade would go out a day later, or on Monday, and without the fact."""
    minutes = [40]
    i = _wanted(monkeypatch, minutes)
    minutes[0] = 2                   # the round before took long
    cards.advance()
    assert get(i).status == "looking"


def test_two_minutes_before_the_bell_somebody_is_still_sent(desk, monkeypatch):  # noqa: F811
    assert get(_wanted(monkeypatch, [2])).status == "looking"


# ---------- the wait for an uptick belongs to one order ----------

def test_the_wait_of_an_order_that_was_called_off_is_not_counted_for_the_next(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(simbroker, "bid_ban", lambda s: True)
    monkeypatch.setattr(simbroker, "session_start", lambda sym, now=None: db.utcnow() - dt.timedelta(hours=2))
    first = _thesis("XYZ", direction="short")
    execution.propose_for_thesis(first)
    assert execution.execute_approved() == 0 and "XYZ" in simbroker._uptick          # looked at once, waits for a higher price
    simbroker._uptick["XYZ"] = [x - 20 * 3600 for x in simbroker._uptick["XYZ"][:2]] + [100.0]
    with db.session() as s:
        s.get(db.Thesis, first).status = "killed"
    execution.execute_approved()
    execution.propose_for_thesis(_thesis("XYZ", direction="short"))
    execution.execute_approved()
    world[1]["XYZ"] = 101.0
    assert execution.execute_approved() == 1 and [x for x, _ in _states()] == ["canceled", "submitted"]
    with db.session() as s:
        assert s.scalars(db.select(db.Decision).where(db.Decision.kind == "submitted")).one().payload["waited_for_uptick_min"] < 1


# ---------- what the tests of the repairs did not notice when a line was broken on purpose ----------

def test_a_trigger_that_was_replaced_while_the_prices_were_asked_does_not_fire(world, monkeypatch):  # noqa: F811
    tid = _watch()
    level = lambda x: [brain.Trigger(kind="price", direction="long", op="close_above", level=x, description="breaks out")]
    armed.arm(tid, level(80))

    def price(tk):                   # meanwhile the research job has set another level
        monkeypatch.setattr(armed, "_local_price", lambda tk: 100.0)
        armed.arm(tid, level(120))
        return 100.0
    monkeypatch.setattr(armed, "_local_price", price)
    assert armed.check() == [] and armed.check() == [] and _states() == []
    with db.session() as s:
        assert [o.status for o in s.scalars(db.select(db.ArmedOrder).order_by(db.ArmedOrder.id))] == ["superseded", "armed"]


def test_an_idea_that_becomes_a_trade_while_its_re_check_ends_is_not_closed(world):  # noqa: F811
    tid, inside, go = _watch(), threading.Event(), threading.Event()

    def fires():
        with db.session() as s:
            s.get(db.Thesis, tid).tier = "small"
            s.flush()
            inside.set()
            go.wait(5)
    t = threading.Thread(target=fires)
    u = threading.Thread(target=brain._recheck_done, args=(db.Item(source="watch_recheck", external_id=f"recheck-{tid}"), None))
    t.start()
    inside.wait(5)
    u.start()
    u.join(.5)
    go.set()
    t.join()
    u.join(40)
    with db.session() as s:
        assert (s.get(db.Thesis, tid).status, s.get(db.Thesis, tid).tier) == ("open", "small")          # or manage_exits sells it a minute later


def test_what_is_noted_while_the_message_about_an_idea_is_on_its_way_is_kept(world, monkeypatch):  # noqa: F811
    """With a second idea before it the messenger waits there, and reads this one afterwards: that shows nothing."""
    tid = _thesis("XYZ")
    monkeypatch.setattr(telegram, "send", lambda *a, **k: True)
    got = _while_another_writes(tid, telegram.announce_new_theses)
    assert got.get("other") and got.get("announced")


def test_a_trigger_from_the_news_ends_in_an_order(world, monkeypatch):  # noqa: F811
    """From the check of the triggers over the fast lane to the order, with nothing in between left out."""
    monkeypatch.setattr(armed, "_really_happened", lambda *a: armed.TriggerMatch(satisfied=True, reason="r"))
    monkeypatch.setattr(brain, "research_lead", lambda lid, fast=False: _thesis("XYZ", direction="short"))
    _news()
    armed.check()
    assert _states() == []
    main.fast_cycle()
    assert [x for x, _ in _states()] == ["approved"]
