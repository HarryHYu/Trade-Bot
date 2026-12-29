"""Mistakes in execution.py that no test noticed (mutation testing, 29 December 2026). Each test says what would have gone wrong."""
import datetime as dt

import pytest
from test_orders import _one, _open
from test_pipeline import _state, _thesis, world  # noqa: F401  (world is the fixture)

from tradebot import db, execution, hedge, market, simbroker


def _get(tid):
    with db.session() as s:
        return s.get(db.Thesis, tid)


def _set(tid, **kw):
    with db.session() as s:
        for k, v in kw.items():
            setattr(s.get(db.Thesis, tid), k, v)


def test_two_missing_prices_during_the_session_do_not_lose_the_trade(world, monkeypatch):
    """The order gets three more tries ten minutes apart, also while its market is open: giving up after the first of them loses the trade."""
    tid, calls = _thesis("XYZ"), []
    real = execution._propose
    monkeypatch.setattr(execution, "_propose", lambda t: (calls.append(t), real(t) if len(calls) > 3 else 1 / 0)[1])
    assert execution.propose(tid) == []
    for _ in range(3):
        execution.retry_orders()
    assert _one().state == "approved"


def test_last_nights_idea_gets_its_order_after_a_long_stop(world):
    """The program was away for most of a day: the idea of last night still waits for its order."""
    with db.session() as s:
        db.kv_set(s, "orders_checked_from", (db.utcnow() - dt.timedelta(days=9)).isoformat())
    night, old = _thesis("XYZ"), _thesis("ABC")
    _set(night, opened_at=db.utcnow() - dt.timedelta(hours=30)), _set(old, opened_at=db.utcnow() - dt.timedelta(hours=40))
    execution.recover()
    with db.session() as s:
        assert list(db.rules_todo(s)) == [str(night)]


def test_a_hand_written_case_of_a_rule_is_not_held_against_its_costs():
    """A case of a tested rule that came through the inbox (source claude_code) would be thrown away as "not worth its costs"."""
    th = db.Thesis(ticker="1234.HK", direction="short", tier="small", probability=.6, expected_move_pct=1, meta={"source": "claude_code", "rule": "hk_unlock"})
    assert execution._not_worth_its_costs(th, "claude_code", 124.0, 1.24) == []
    th.meta = {"source": "claude_code"}
    assert execution._not_worth_its_costs(th, "claude_code", 124.0, 1.24)


def test_while_the_desk_is_stopped_no_order_is_made(world):
    """An order made during /halt would go out by itself once the desk trades again."""
    tid = _thesis("XYZ")
    with db.session() as s:
        db.kv_set(s, "halted", "1")
    assert execution.propose_for_thesis(tid) == [] and _state("XYZ") == []


def test_an_idea_that_is_only_watched_is_never_traded(world):
    """A hand-written case of a rule brings the rule's size with it: with that size "watch" would be bought like "small"."""
    tid = _thesis("XYZ", exits={"risk_multiplier": 1.0, "stop_pct": 20})
    _set(tid, tier="watch")
    assert execution.propose_for_thesis(tid) == [] and _state("XYZ") == []
    _set(tid, tier="small")
    assert execution.propose_for_thesis(tid)


def test_a_good_day_does_not_stop_the_desk_and_a_bad_one_does(world):
    """With the sign of the day's result turned round, ideas would be refused after +3% and taken after -3%."""
    _, prices = world
    prices["ABC"] = 100.0
    simbroker.SimBroker().account()
    for was, tk, n in (("9500", "XYZ", 1), ("10500", "ABC", 0)):
        with db.session() as s:
            db.kv_set(s, "sim_last_equity", was)
        assert len(execution.propose_for_thesis(_thesis(tk))) == n


def test_a_reverse_split_stops_a_buy_and_not_a_short(world, monkeypatch):
    """The sentence of _just_split was tested, but not that anybody listens to it: such shares lag by 5 to 10% in a week, good for a short."""
    _, prices = world
    prices["ABC"] = 100.0
    monkeypatch.setattr(market, "splits", lambda s: [(db.utcnow().date() - dt.timedelta(days=3), 0.1)])
    assert execution.propose_for_thesis(_thesis("XYZ")) == []
    assert execution.propose_for_thesis(_thesis("ABC", direction="short"))


def test_a_buy_of_the_readers_in_a_falling_market_is_halved_however_wild_the_share(world, monkeypatch):
    """Only their SHORTS in wild shares were tested in both kinds of market. Without that word a buy in a wild share keeps its full size while the index falls."""
    from tradebot import risk
    _, prices = world
    prices["ABC"] = 100.0
    monkeypatch.setattr(risk, "regime_multiplier", lambda way, bars, cfg=None: (.5, "index below") if way == "long" else (1.0, ""))
    execution.propose_for_thesis(_thesis("XYZ", source="readers", swing=5.0))
    monkeypatch.setattr(risk, "regime_multiplier", lambda way, bars, cfg=None: (1.0, ""))
    execution.propose_for_thesis(_thesis("ABC", source="readers", swing=5.0))
    assert _one("XYZ").qty == pytest.approx(_one("ABC").qty / 2, rel=1e-2)


def test_the_index_halves_an_opinion_with_its_money_and_its_risk_and_never_a_rule(world, monkeypatch):
    """A rule was tested in every market: halved it would only pay fees. Where the size is halved, money and risk go with it: from them the last check before buying
    and the distance of every later stop are worked out."""
    from tradebot import borrow, risk
    _, prices = world
    monkeypatch.setattr(borrow, "table", lambda *a, **k: {})
    monkeypatch.setattr(risk, "regime_multiplier", lambda *a, **k: (.5, "index: size cut"))
    prices |= {"RULE": 100.0, "MIND": 100.0}
    for tk, src in (("RULE", "halted"), ("MIND", "claude_code")):
        execution.propose_for_thesis(_thesis(tk, direction="short", source=src))
    rule, mind = _one("RULE"), _one("MIND")
    assert mind.qty == pytest.approx(rule.qty / 2, rel=1e-2)
    for p in (rule, mind):
        assert p.notional == pytest.approx(p.qty * 100, rel=1e-3) and p.risk_usd / p.qty == pytest.approx(p.stop_price - 100, rel=1e-3)


def test_the_hedge_takes_no_place_and_nobody_trades_against_it(world, monkeypatch):
    """The index position of the hedge would use up a place and 8% of the money, and an idea on the same fund would cancel part of the hedge."""
    from tradebot import risk
    _, prices = world
    prices |= {"VOO": 100.0}
    simbroker.SimBroker().submit_bracket("VOO", "sell", 10, None, None, "hedge-1")
    real = execution.load_yaml
    monkeypatch.setattr(risk, "load_yaml", lambda n: real(n) | ({"max_open_positions": 1} if n == "risk.yaml" else {}))
    assert hedge.symbol() == "VOO" and execution.propose_for_thesis(_thesis("XYZ"))
    with db.session() as s:
        s.delete(s.scalars(db.select(db.Proposal)).one())
    assert execution.propose_for_thesis(_thesis("VOO")) == []


def test_only_what_leaves_at_the_next_opening_frees_a_place(world, monkeypatch):
    """The evening's Hong Kong rule may count on places that become free at the same bell: not on one that is free in three days, nor on a share that should have
    left last week and cannot be sold. The readers may not count on it at all: they decide in the middle of a session too."""
    from tradebot import borrow
    _, prices = world
    monkeypatch.setattr(borrow, "table", lambda *a, **k: {})
    monkeypatch.setattr(borrow, "abroad", lambda *a, **k: {})
    monkeypatch.setattr(borrow, "allowed_hk", lambda s: True)
    prices |= {"1111.HK": 100.0, "2222.HK": 100.0, "AAA": 100.0, "BBB": 100.0}
    real = execution.load_yaml
    monkeypatch.setattr(execution, "load_yaml", lambda n: real(n) | ({"max_reader_positions": 1} if n == "risk.yaml" else {"hk_unlock": {"max_open": 1}} if n == "strategy.yaml" else {}))
    _open("1111.HK", source="hk_unlock"), _open("AAA", source="readers")
    second, reader = _thesis("2222.HK", source="hk_unlock"), _thesis("BBB", source="readers")

    def leaves_in(**k):
        with db.session() as s:
            for p in s.scalars(db.select(db.Proposal).where(db.Proposal.state == "filled")):
                p.hold_until = db.utcnow() + dt.timedelta(**k)
    leaves_in(hours=60)
    assert execution.propose_for_thesis(second) == []
    leaves_in(days=-3)
    assert execution.propose_for_thesis(second) == []
    leaves_in(hours=10)
    assert execution.propose_for_thesis(reader) == [] and execution.propose_for_thesis(second)


def test_cards_on_a_theme_do_not_keep_a_tested_reader_out(world, monkeypatch):
    """Three finds from cards on one theme would fill the theme's places and turn the readers' trade away."""
    _, prices = world
    real = execution.load_yaml
    monkeypatch.setattr(execution, "load_yaml", lambda n: real(n) | ({"cards": {"max_share_pct": 99, "leave_free_pct": 0}} if n == "flow.yaml" else {}))
    prices |= {f"T{i}": 100.0 for i in range(4)} | {"RDR": 100.0, "CRD": 100.0}
    for i in range(3):
        assert execution.propose_for_thesis(_thesis(f"T{i}", "ai power demand", source="cards"))
    assert execution.propose_for_thesis(_thesis("RDR", "ai power demand", source="readers"))
    assert execution.propose_for_thesis(_thesis("CRD", "ai power demand", source="cards")) == []


def test_three_buys_on_a_theme_do_not_stop_the_first_short_on_it(world, monkeypatch):
    """The limit is on bets that lose together. A short on the same theme is the opposite bet: refused, it would be the best counterweight lost."""
    from tradebot import borrow
    _, prices = world
    monkeypatch.setattr(borrow, "table", lambda *a, **k: {})
    prices |= {f"T{i}": 100.0 for i in range(4)}
    for i in range(3):
        assert execution.propose_for_thesis(_thesis(f"T{i}", "ai power demand", source="readers"))
    assert execution.propose_for_thesis(_thesis("T3", "ai power demand", direction="short", source="readers", swing=5.0))


def _bars(swing, price=100.0, n=80, now=None):
    """Completed sessions that end at `price` and move `swing` per cent a day, stamped like the broker's."""
    c = [price * (1 + swing / 100 * (i % 2)) for i in range(n)][::-1]
    now = now or db.utcnow()
    return [dict(t=(now - dt.timedelta(days=n - i, hours=1)).isoformat(), o=x, h=x * 1.01, l=x * .99, c=x, v=1e6) for i, x in enumerate(c)]


@pytest.fixture
def asked(world, monkeypatch):
    """The desk as it would be with somebody asked before every trade."""
    from tradebot.config import Settings
    s = Settings(approval_mode="manual", broker="sim", paper_autotrade=False)
    monkeypatch.setattr(execution, "get_settings", lambda: s)
    return s


def test_only_small_orders_go_through_without_being_asked(asked):
    """Mode "threshold": the wrong way round, the LARGE orders would go out by themselves and the small ones would be asked about."""
    asked.approval_mode = "threshold"
    pid = execution.propose_for_thesis(_thesis("XYZ"))[0]
    asked.auto_approve_max_usd = _one().notional - 1
    execution.auto_approve([pid])
    first = _one().state
    asked.auto_approve_max_usd = _one().notional + 1
    execution.auto_approve([pid])
    assert (first, _one().state) == ("proposed", "approved")


def test_a_no_is_a_no_and_cannot_be_taken_back_by_a_second_press(asked):
    """The buttons under a proposal: "reject" must not approve, and an old button must not wake an order that was refused or is already filled."""
    pid = execution.propose_for_thesis(_thesis("XYZ"))[0]
    assert _one().state == "proposed" and execution.execute_approved() == 0
    execution.decide(pid, False, "owner")
    assert _one().state == "rejected"
    assert "not awaiting" in execution.decide(pid, True, "owner") and _one().state == "rejected" and execution.execute_approved() == 0


def test_a_wild_share_that_opens_far_higher_is_dropped_at_the_open(world, monkeypatch):
    """The rule of opening.md had a test of its own sentence only; nobody noticed when the last check before buying no longer asked it."""
    _, prices = world
    prices["CALM"] = 100.0
    bars = {"XYZ": _bars(9), "CALM": _bars(1)}
    monkeypatch.setattr(simbroker.SimBroker, "daily_bars", lambda self, sym, limit=120: bars.get(sym, _bars(1)))
    for tk in ("XYZ", "CALM"):
        assert execution.propose_for_thesis(_thesis(tk))
        prices[tk] = 112.0
    execution.execute_approved()
    assert _one("XYZ").state == "canceled" and "wild share" in _one("XYZ").note and _one("CALM").state == "submitted"


def test_a_dropped_idea_frees_its_place_although_its_price_never_came(world):
    """An order that waits for its worst price would go on holding a place, and keep a better idea on the same share out, for five days after its idea was dropped."""
    _, prices = world
    tid = _thesis("XYZ", entry_limit=90.0)
    execution.propose_for_thesis(tid)
    assert execution.execute_approved() == 0 and _one().state == "approved"
    _set(tid, status="killed")
    execution.execute_approved()
    assert _one().state == "canceled"


def test_a_share_that_more_than_doubled_overnight_is_no_longer_the_short_that_was_judged(world, monkeypatch):
    """Only the fall to less than half was tested. A short sent after a doubling is a different trade: a take-over, a squeeze, or bad data."""
    from tradebot import borrow
    _, prices = world
    monkeypatch.setattr(borrow, "table", lambda *a, **k: {})
    execution.propose_for_thesis(_thesis("XYZ", direction="short"))
    prices["XYZ"] = 210.0
    assert execution.execute_approved() == 0 and _one().state == "canceled" and "2.10 times" in _one().note


def test_an_order_made_on_the_morning_of_a_split_is_dropped(world, monkeypatch):
    """A 3-for-2 split counts from the bell. An order sized at breakfast has the old price and buys a third too little; the price check alone lets it through."""
    _, prices = world
    execution.propose_for_thesis(_thesis("XYZ"))
    day = (db.utcnow() - dt.timedelta(days=1)).date()
    with db.session() as s:
        s.scalars(db.select(db.Proposal)).one().created_at = dt.datetime.combine(day, dt.time(13, 0))          # 8 or 9 in New York
    monkeypatch.setattr(market, "splits", lambda s: [(day, 1.5)])
    prices["XYZ"] = 66.7
    assert execution.execute_approved() == 0 and "split" in _one().note


def test_the_hedge_does_not_use_up_the_last_place_at_the_open(world, monkeypatch):
    """The hedge is traded in between: counted at the last check before buying, it would throw out the order that had a place the evening before."""
    from tradebot import risk
    _, prices = world
    prices["VOO"] = 100.0
    real = execution.load_yaml
    monkeypatch.setattr(risk, "load_yaml", lambda n: real(n) | ({"max_open_positions": 1} if n == "risk.yaml" else {}))
    execution.propose_for_thesis(_thesis("XYZ"))
    simbroker.SimBroker().submit_bracket("VOO", "sell", 10, None, None, "hedge-1")
    assert execution.execute_approved() == 1


def test_the_cash_reserve_is_looked_at_again_at_the_moment_of_buying(world, monkeypatch):
    """Ideas of one night are checked against what was held then, not against each other. Bought together they would use the reserve that only a "big" idea may touch."""
    from tradebot import risk
    _, prices = world
    prices |= {"AAA": 100.0, "BBB": 100.0}
    execution.propose_for_thesis(_thesis("AAA")), execution.propose_for_thesis(_thesis("BBB"))
    one = _one("AAA").notional / 100                                   # % of the account
    real = execution.load_yaml
    monkeypatch.setattr(risk, "load_yaml", lambda n: real(n) | ({"dry_powder_pct": 100 - 1.5 * one} if n == "risk.yaml" else {}))
    assert execution.execute_approved() == 1 and sorted(x[0][0] for x in (_state("AAA"), _state("BBB"))) == ["canceled", "submitted"]


def test_a_question_nobody_answered_in_time_lapses_and_a_fresh_one_waits(asked, world):
    """Turned round, every new question would lapse at once, and one from yesterday could still be pressed at yesterday's price."""
    _, prices = world
    prices["ABC"] = 100.0
    old, new = (execution.propose_for_thesis(_thesis(tk))[0] for tk in ("XYZ", "ABC"))
    with db.session() as s:
        s.get(db.Proposal, old).expires_at = db.utcnow() - dt.timedelta(minutes=1)
    execution.execute_approved()
    assert (_one("XYZ").state, _one("ABC").state) == ("expired", "proposed")
    execution.decide(old, True, "owner"), execution.decide(new, True, "owner")
    assert execution.execute_approved() == 1 and _one("ABC").state == "submitted"


def test_no_order_is_sent_while_the_price_is_still_yesterdays(world, monkeypatch):
    """In the first minutes after the bell the latest price is last night's. An order sent then passes every check against that price, waits at the broker, and fills at whatever comes."""
    execution.propose_for_thesis(_thesis("XYZ"))
    monkeypatch.setattr(simbroker, "_traded_at", {"XYZ": 1.0})
    assert execution.execute_approved() == 0 and _one().state == "approved"
    monkeypatch.setattr(simbroker, "_traded_at", {})
    assert execution.execute_approved() == 1


def test_a_trade_for_a_fixed_day_is_not_begun_on_its_eve(world):
    """The sentence was tested, not that the last check asks for it: a share would be bought for a dividend in the evening and sold the next morning."""
    execution.propose_for_thesis(_thesis("XYZ", source="special_dividend", out=(db.utcnow() - dt.timedelta(days=1)).date().isoformat()))
    assert execution.execute_approved() == 0 and _one().state == "canceled" and "too late" in _one().note


def test_the_last_whole_session_before_the_day_still_counts(monkeypatch):
    """A special dividend declared late leaves one session: in at its opening, out at the next. The rule takes it, so the last check must not throw it out."""
    th = db.Thesis(ticker="XYZ", direction="long", meta={"out": "2027-01-06"})
    for at, near in ((dt.datetime(2027, 1, 5, 14, 31), False), (dt.datetime(2027, 1, 6, 14, 29), True)):
        monkeypatch.setattr(execution, "utcnow", lambda: at)
        assert bool(execution._day_is_near(th)) is near


def test_an_idea_without_days_of_its_own_gets_the_desks(world):
    """default_time_stop_days in config/strategy.yaml: not asked for, such ideas would be closed after half the time."""
    _open("XYZ")
    days = execution.load_yaml("strategy.yaml")["default_time_stop_days"]
    p = _one()
    assert days != 5 and p.hold_until == execution._hold_until("XYZ", p.filled_at, days)


def test_a_rules_short_that_had_to_wait_for_its_price_still_leaves_with_the_bell(world, monkeypatch):
    """Sold at 11:05 because nobody could sell at the bid before: the rule was tested from opening to opening, so it goes at the opening and not at 11:05 of its last day."""
    for m in (execution, db, simbroker):
        monkeypatch.setattr(m, "utcnow", lambda: dt.datetime(2026, 12, 8, 16, 5))
    monkeypatch.setattr(simbroker, "session_start", lambda s, now=None: dt.datetime(2026, 12, 8, 14, 30))
    tid = _thesis("XYZ", enter="next_open", time_stop_days=5)
    _set(tid, opened_at=dt.datetime(2026, 12, 8, 1, 0))
    execution.propose_for_thesis(tid), execution.execute_approved(), execution.sync_fills()
    assert _one().hold_until == dt.datetime(2026, 12, 15, 14, 30)


def test_a_position_that_is_gone_from_the_account_is_not_open_for_good(world):
    """The program stopped between the closing order and its own note of it, or the broker closed it: without this the trade blocks its name and a place for ever."""
    _open("XYZ")
    simbroker.SimBroker().close_position("XYZ")
    execution.sync_fills()
    assert _one().state == "closed"


def test_flatten_does_not_buy_a_short_back_at_the_price_after_a_split(world, monkeypatch):
    """A 1-for-10 reverse split that is not listed yet: the holding is valued at 100, the market asks 1,000. Bought back now, the short loses nine times its size."""
    from tradebot import borrow
    _, prices = world
    monkeypatch.setattr(borrow, "table", lambda *a, **k: {})
    execution.propose_for_thesis(_thesis("XYZ", direction="short")), execution.execute_approved(), execution.sync_fills()
    br = simbroker.SimBroker()
    before = float(br.account()["equity"])
    br.adjust_splits()
    prices["XYZ"] = 1000.0
    assert "NOT closed: XYZ" in execution.halt(flatten=True)
    assert _one().state == "filled" and float(br.account()["equity"]) == pytest.approx(before, abs=1)


def test_no_stop_fires_while_the_market_is_shut_or_a_jump_is_unexplained(world, monkeypatch):
    """The dearest of all: SimBroker.clock says "closed" for a share that is halted, shut, or may just have been split, but nothing noticed when the exits stopped asking it.
    Every short in a share with a reverse split would be bought back at ten times its price that night."""
    from tradebot import borrow
    _, prices = world
    monkeypatch.setattr(borrow, "table", lambda *a, **k: {})
    prices["ABC"] = 100.0
    for tk in ("XYZ", "ABC"):
        execution.propose_for_thesis(_thesis(tk, direction="short"))
    execution.execute_approved(), execution.sync_fills()
    br = simbroker.SimBroker()
    br.adjust_splits()
    prices["XYZ"] = 1000.0                                             # ten for one, not listed yet
    br.adjust_splits()
    assert execution.manage_exits() == 0 and _one().state == "filled"
    monkeypatch.setattr(simbroker, "market_open", lambda sym=None, now=None: False)
    prices["ABC"] = 120.0
    assert execution.manage_exits() == 0 and _one("ABC").state == "filled"
    monkeypatch.setattr(simbroker, "market_open", lambda sym=None, now=None: True)
    assert execution.manage_exits() == 1 and _one("ABC").exit_reason == "stop" and _one().state == "filled"


def test_a_position_whose_reason_is_gone_is_closed(world):
    """An offer called off, a file with "close", a killed thesis: the word was handed on in the unit test only. Without it the position runs on to its stop."""
    tid = _thesis("XYZ")
    execution.propose_for_thesis(tid), execution.execute_approved(), execution.sync_fills()
    assert execution.manage_exits() == 0
    _set(tid, status="killed")
    assert execution.manage_exits() == 1 and _one().exit_reason == "thesis_killed"


def test_each_trade_is_left_by_its_own_rules(world):
    """The readers' trades and all rules were tested without a move to breakeven and without a trailing stop. With the desk's usual exits a rise of 1R and a fall back closes them:
    on 493 trades that made +0.6% instead of +1.4%."""
    _, prices = world
    prices["ABC"] = 100.0
    _open("XYZ", exits={"stop_atr_mult": 3.5, "breakeven_at_r": 99, "trail_activate_r": 99}), _open("ABC")
    first = _one("XYZ").stop_price
    prices["XYZ"] = prices["ABC"] = 108.0
    assert execution.manage_exits() == 0 and _one("XYZ").stop_price == first and _one("ABC").stop_price > 100


def test_the_stop_climbs_with_the_first_risk_and_the_best_price_is_remembered(world):
    """After the move to breakeven the distance to the stop is zero: measured from there, a trailing stop two thirds of the usual distance away would begin at once and throw the trade out.
    And a trade that was up 1R is no dead money, though it has come back a little: with its best price forgotten it would be closed on its last day."""
    _, prices = world
    _open("XYZ")
    p = _one()
    r = p.fill_price - p.stop_price
    for up in (.8, .95):
        prices["XYZ"] = p.fill_price + up * r
        assert execution.manage_exits() == 0 and _one().stop_price == p.fill_price
    prices["XYZ"] = p.fill_price + 1.1 * r
    assert execution.manage_exits() == 0 and _one().stop_price > p.fill_price
    with db.session() as s:
        s.scalars(db.select(db.Proposal)).one().hold_until = db.utcnow() - dt.timedelta(minutes=1)
    prices["XYZ"] = p.fill_price + .6 * r
    assert execution.manage_exits() == 0 and _one().state == "filled"


def test_only_paper_money_trades_without_being_asked(asked):
    """paper_autotrade lets the desk trade by itself in the simulator. With a real broker the same setting must not send a single order."""
    asked.broker, asked.paper_autotrade = "alpaca", True
    pid = execution.propose_for_thesis(_thesis("XYZ"))[0]
    execution.auto_approve([pid])
    assert _one().state == "proposed"
    asked.broker = "sim"
    execution.auto_approve([pid])
    assert _one().state == "approved"
