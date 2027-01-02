"""Thesis -> Proposal(s) -> approval gate -> broker. Every transition is logged.
proposed -> approved | rejected | expired -> submitted -> filled -> closed"""
from __future__ import annotations

import datetime as dt
import json
import logging
import time
import uuid
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func

from . import borrow, facts, hedge, simbroker
from .broker import get_broker
from .config import get_settings, load_yaml
from .db import Proposal, Thesis, is_halted, kv_get, locked, log_decision, select, session, utcnow
from .risk import check_portfolio, exit_decision, size
from .simbroker import ACTING

log = logging.getLogger(__name__)
WAIT_FOR_ROOM = dt.timedelta(minutes=30)                 # after the open: the trades that leave then make room for those that come in
WAIT_FOR_LOAN = dt.timedelta(hours=3)          # shares nobody lends at the bell, or only at a price past the limit, are often lent again later in the day; waiting for an uptick may take as long
LIVE = ["proposed", "approved", "submitted", "filled"]   # proposal states that hold, or are about to hold, a position


RULES = ("new_shares", "doubled", "halted", "insiders", "hk_unlock", "special_dividend", "after_payout", "hk_dividend", "fund_rights")       # trades from a tested rule, without a model


def propose(thesis_id: int) -> list[int]:
    """propose_for_thesis for every job that is not the retry itself: when it fails (no prices, for example), the thesis is queued and
    main.rules_cycle tries again within ten minutes. Never raises, so the caller's other theses still get their turn."""
    from .db import rules_todo
    try:
        return propose_for_thesis(thesis_id)
    except Exception:
        log.exception("proposal failed for thesis %s", thesis_id)
    for wait in (2, 20, None):
        try:
            with session() as db:
                rules_todo(db, {thesis_id: 1})
            break
        except Exception:                               # the database was busy
            if wait is None:
                log.exception("thesis %s could not be queued for another try", thesis_id)
            else:
                time.sleep(wait)
    return []


def _soon(symbol: str) -> dt.datetime:
    """What is to be sold by then leaves at the next opening: on a Friday evening that is 65 hours away, before New Year 88."""
    return max(utcnow() + dt.timedelta(hours=17), simbroker.next_start(symbol) or utcnow())


def staying(db: Any) -> set[str]:
    """The shares we hold, or are about to, for longer than until the next opening. An idea about one that leaves then is read: its order is for that opening too, and _no_room looks again when it comes."""
    now = utcnow()
    return {sym for sym, state, role, out in db.execute(select(Proposal.symbol, Proposal.state, Proposal.role, Proposal.hold_until).where(Proposal.state.in_(LIVE)))
            if not (state == "filled" and role == "main" and out and now <= out <= _soon(sym))}


def _stale(symbol: str, since: dt.datetime) -> bool:
    """Five days old, and its market has been open on three of them: at Lunar New Year or in Tokyo's Golden Week an order was thrown away at the very opening it was made for."""
    from .market import sessions_later
    from .simbroker import NY, _exchange, closed_days
    ex = _exchange(symbol)
    us = bool(ex) and ZoneInfo(ex[0]) == NY
    return utcnow() - since > dt.timedelta(days=5) and sessions_later(since.date(), 3, us=us, closed=closed_days(symbol)) <= utcnow().date()


def retry_orders() -> None:
    """Theses whose order could not be made because prices did not come: every ten minutes three times, then every hour, until the market they are
    for has opened. An order is for the next open anyway, so nothing is lost by waiting; giving up after twenty minutes lost the trade."""
    from .db import rules_todo
    from .simbroker import market_open
    with session() as db:
        todo = rules_todo(db)
    for tid, tries in todo.items():
        with session() as db:
            th = db.get(Thesis, int(tid))
        start = simbroker.session_start(th.ticker) if th else None
        ours = th and not ((th.meta or {}).get("enter") == "next_open" and start and start <= th.opened_at)        # the session it is for, not the one it was made in
        late = tries >= 3 and (th is None or ours and market_open(th.ticker) or _stale(th.ticker, th.opened_at))
        left = tries + 1
        if tries < 3 or tries % 6 == 0 or late:         # once more before it is dropped
            try:
                propose_for_thesis(int(tid))
                left = None
            except Exception:
                log.exception("proposal failed for thesis %s", tid)
        if left and late:
            left = None
            if th:
                with session() as db:
                    log_decision(db, "proposal_blocked", tid, violations=["no prices to make the order with"])
                _risk_reject(th, "no prices to make the order with")
        with session() as db:
            rules_todo(db, {tid: left})


def recover() -> None:
    """After a start: a tradable thesis that got as far as the database but not to its order, because the program was stopped in between."""
    from .db import kv_get, kv_set, rules_todo
    with session() as db:
        since = kv_get(db, "orders_checked_from")
        if not since:
            kv_set(db, "orders_checked_from", utcnow().isoformat())       # older theses do not say whether they were looked at
            return
        start = max(dt.datetime.fromisoformat(since), utcnow() - dt.timedelta(hours=36))
        for th in db.scalars(select(Thesis).where(Thesis.opened_at >= start, Thesis.status == "open", Thesis.tier.in_(["small", "standard", "big"]))):
            if not (th.meta or {}).get("order_checked") and not db.scalar(select(Proposal.id).where(Proposal.thesis_id == th.id).limit(1)):
                log.warning("thesis %s has no order yet, making it now", th.id)
                rules_todo(db, {th.id: 0})


def propose_for_thesis(thesis_id: int) -> list[int]:
    """The order for a thesis, if the limits allow one. Raises when prices are missing."""
    out = _propose(thesis_id)
    with session() as db:
        th = locked(db, Thesis, thesis_id)
        th.meta = (th.meta or {}) | {"order_checked": True}
    return out


def _not_worth_its_costs(th: Thesis, src: str | None, notional: float, price: float) -> list[str]:
    """An opinion has to bring more than the broker takes: $124 in Hong Kong pay 3.7% in fees alone. The rules were tested with their costs, they decide for themselves."""
    if src in RULES or (th.meta or {}).get("rule") in RULES or not th.probability or not th.expected_move_pct:
        return []
    gain = abs(th.expected_move_pct) * (1.5 * th.probability - .5)          # the move if we are right, half of it back if we are wrong
    cost, least = 100 * simbroker.round_trip(th.ticker, notional, price), load_yaml("risk.yaml").get("min_gain_after_costs_pct", 1.5)
    # A trigger's chance was given for the time before it fired, when it was no trade yet. The readers are in a live test whose terms were fixed on 24 December: only what nobody can trade sensibly stays out of it.
    # A slow bet is a guess with a far end: its chance is that of an event, not of a move. It pays once for months and aims at 40% or more.
    if (th.meta or {}).get("armed_fired") or src in ("readers", "hunch"):
        return [f"not worth its costs: they take {cost:.1f}% of ${notional:,.0f}"] if cost > (5 if src == "hunch" else 2 * least) else []
    return [f"not worth its costs: they take {cost:.1f}% of ${notional:,.0f}, and the idea is good for {gain:.1f}%"] if gain - cost < least else []


def _propose(thesis_id: int) -> list[int]:
    s = get_settings()
    br = get_broker()
    with session() as db:
        th = db.get(Thesis, thesis_id)
        if th.tier in ("watch", "none") or th.status != "open" or is_halted(db):      # it may have been killed while it waited for prices
            return []
        waiting = list(db.scalars(select(Proposal.id).where(Proposal.thesis_id == thesis_id, Proposal.state == "proposed")))
    if waiting:                                          # a second try, after the first got no further than this
        auto_approve(waiting)
        return waiting
    acct = br.account()
    equity = float(acct["equity"])
    day_pnl_pct = (equity / float(acct["last_equity"]) - 1) * 100
    price = br.last_price(th.ticker)
    bars = br.daily_bars(th.ticker)
    from .risk import chasing
    chase = chasing(th.direction, bars, price, load_yaml("strategy.yaml").get("no_long_after_jump_pct", 25), wild_pct=load_yaml("strategy.yaml").get("no_long_after_jump_wild_pct"))
    chase = chase or (_just_split(th.ticker) if th.direction == "long" else None)
    if chase:
        _risk_reject(th, chase)
        return []
    sz = size(th.tier, th.direction, price, equity, bars, th.expected_move_pct, (th.meta or {}).get("exits"))
    if not sz:
        _risk_reject(th, "could not size the position (no stop distance or below minimum size)")
        return []
    from .risk import regime_multiplier
    src = (th.meta or {}).get("source")
    try:
        rcfg = load_yaml("risk.yaml")
        meta = th.meta or {}           # the readers' shorts of the two tested kinds paid whatever the index did, and halved once more they would only pay fees (cheap_shorts.md)
        # A slow bet is held for up to a year: whether the index stands above its 50-day average this week says nothing about that.
        by_test = src in (*RULES, "hunch") or meta.get("rule") in RULES or (src == "readers" and th.direction == "short" and ((meta.get("swing") or 0) >= 4 or meta.get("thin_short")))
        mult, why = (1.0, "") if by_test else regime_multiplier(   # tested in rising and falling markets alike
            th.direction, br.daily_bars(rcfg.get("regime", {}).get("index", "SPY")), rcfg)
    except Exception:
        mult, why = 1.0, ""
    if mult != 1.0:
        sz.qty = round(sz.qty * mult, 4) if sz.qty % 1 else max(int(sz.qty * mult), 1)
        sz.notional, sz.risk_usd = sz.notional * mult, sz.risk_usd * mult
        sz.reasons.append(why)
    own = [p for p in br.positions() if p["symbol"] != hedge.symbol()]   # the hedge takes no slot and lowers risk
    violations = check_portfolio(th.ticker, sz.notional, equity, own, day_pnl_pct, th.tier, th.direction) + _card_limit(th, sz.notional, equity, own)
    violations += _not_worth_its_costs(th, src, sz.notional, price)
    flagged = facts.no_buy(th.ticker) if th.direction == "long" else []
    with session() as db:
        from .risk import same_theme, tax_selling
        cap = load_yaml("risk.yaml").get("max_theme_positions", 3)
        live = db.execute(select(Thesis).join(Proposal, Proposal.thesis_id == Thesis.id)
                          .where(Proposal.state.in_(LIVE), Proposal.role != "hedge", Thesis.id != th.id)).scalars().unique().all()
        leaves = set(db.scalars(select(Proposal.thesis_id).where(Proposal.state == "filled", Proposal.role == "main", Proposal.hold_until.between(utcnow(), _soon(th.ticker)))))
        if set(db.scalars(select(Proposal.thesis_id).where(Proposal.symbol == th.ticker, Proposal.state.in_(LIVE), Proposal.role != "hedge"))) - (leaves - {th.id}):      # one that leaves at the next opening: _no_room looks again then. Its own trade counts always, or a second try would order it twice
            violations.append(f"already in {th.ticker}")   # one position per name: a second would double it or net against it
        if th.ticker == hedge.symbol():
            violations.append(f"{th.ticker} is the hedge")
        # A rule that sells at a fixed opening decides the evening before: what leaves at that same opening takes up no place (what should have left long ago, a halted share, does).
        gone = leaves if src in ("hk_unlock", "hk_dividend") else set()
        n = sum((x.meta or {}).get("source") == src and x.id not in gone for x in live)
        room = {"readers": load_yaml("risk.yaml").get("max_reader_positions", 12), "cards": (load_yaml("flow.yaml").get("cards") or {}).get("max_open", 5)} | {k: (load_yaml("strategy.yaml").get(k) or {}).get("max_open", 5) for k in (*RULES, "hunch")}
        risk = load_yaml("risk.yaml")
        # Shorts of the readers in cheap or little traded shares have places of their own: behind eight open buys, which never showed an edge, not one would have got in.
        thin = lambda x: (x.meta or {}).get("source") == "readers" and x.direction == "short" and bool((x.meta or {}).get("thin_short"))
        untested = lambda x: (x.meta or {}).get("source") == "readers" and not thin(x) and not (x.direction == "short" and ((x.meta or {}).get("swing") or 0) >= 4)
        if src in room and n >= room[src]:
            violations.append(f"already {n} open positions from {src}")
        elif thin(th) and sum(map(thin, live)) >= (most := risk.get("max_reader_thin_shorts", 4)):
            violations.append(f"already {most} open shorts in cheap or little traded shares from readers")
        elif untested(th) and sum(map(untested, live)) >= (rest := risk.get("max_reader_untested", 99)):
            violations.append(f"already {rest} open longs and calm shorts from readers, the rest of their places are for shorts in volatile stocks")
        if flagged:
            violations.append(f"not buying: {flagged[0]}")
        if src in RULES and kv_get(db, "research_paused", "0") == "1":        # /pause. An order that was made before goes its way: /halt stops those
            violations.append("the desk is paused: no new trades of the rules")
        # Only the readers label the theme; elsewhere security_type is a kind of stock ("biotech"), which is not one bet. The tested readers do not give up a place to a card.
        by_reader = lambda x: (x.meta or {}).get("source") in ("readers", "cards")[:1 if src == "readers" else 2]
        if by_reader(th) and sum(by_reader(x) and x.direction == th.direction and same_theme(x.security_type, th.security_type) for x in live) >= cap:
            violations.append(f"already {cap} open {th.direction} positions on the theme '{th.security_type}'")
        waits = lambda x: by_reader(x) and tax_selling(x.direction, f"{x.driver} {x.mechanism}")
        if waits(th) and sum(map(waits, live)) >= cap:
            violations.append(f"already {cap} open buys that wait for the end of tax selling")
        if violations:
            log_decision(db, "proposal_blocked", thesis_id, violations=violations)
            blocked = True
        else:
            blocked = False
    if blocked:
        _risk_reject(th, "; ".join(violations))
        return []
    with session() as db:
        expires = utcnow() + dt.timedelta(minutes=s.proposal_ttl_minutes)
        main = Proposal(thesis_id=thesis_id, symbol=th.ticker, side="buy" if th.direction == "long" else "sell",
                        qty=sz.qty, entry_ref_price=price, stop_price=sz.stop, take_profit=sz.take_profit,
                        notional=sz.notional, risk_usd=sz.risk_usd, rationale=th.summary,
                        client_order_id=f"tb-{uuid.uuid4().hex[:20]}", expires_at=expires)
        db.add(main)
        db.flush()
        ids = [main.id]
        log_decision(db, "proposed", thesis_id, proposals=ids, sizing=sz.__dict__)
    auto_approve(ids)
    return ids


def _risk_reject(th: Thesis, why: str) -> None:
    from . import ledger
    try:
        ledger.reject(th.ticker, th.direction, "risk", why, th.driver, thesis_id=th.id)
    except Exception:
        log.exception("could not record risk rejection")


def auto_approve(ids: list[int]) -> None:
    s = get_settings()
    with session() as db:
        mode = s.approval_mode
        if s.broker == "sim" and s.paper_autotrade:
            mode = "auto"   # paper money: the desk trades by itself and is judged by the ledger
        if mode == "manual":
            return
        for pid in ids:
            p = db.get(Proposal, pid)
            if mode == "auto" or (mode == "threshold" and p.notional <= s.auto_approve_max_usd):
                p.state, p.decided_at, p.decided_by = "approved", utcnow(), "auto"


def decide(proposal_id: int, approve: bool, by: str) -> str:
    with session() as db:
        p = db.get(Proposal, proposal_id)
        if p is None or p.state != "proposed":
            return f"#{proposal_id} is not awaiting a decision"
        group = [p] + list(db.scalars(select(Proposal).where(Proposal.parent_id == p.id)))
        for g in group:
            g.state, g.decided_at, g.decided_by = ("approved" if approve else "rejected"), utcnow(), by
        log_decision(db, "approved" if approve else "rejected", proposal_id, by=by)
    return f"#{proposal_id} {'approved' if approve else 'rejected'}"


def _made_this_session(th: Thesis) -> bool:
    """The idea, not its order: an order that came late because there were no prices is for the open that has just been."""
    start = simbroker.session_start(th.ticker)
    return bool(start and th.opened_at and th.opened_at >= start)


def _just_split(symbol: str) -> str | None:
    """Stocks that have just done a reverse split then lag similar ones by 5 to 10% in a week, in 2015 to 2021 as since (knowledge/replay/2026-12/lockups_splits.md)."""
    days = load_yaml("strategy.yaml").get("no_long_after_reverse_split_days", 14)
    from . import market
    try:
        last = [d for d, k in market.splits(symbol) if k < 1 and (utcnow().date() - d).days <= days]
    except Exception:
        return None
    return f"reverse split on {last[-1]}: not buying for {days} days" if last else None


def _chasing_now(br, p: Proposal) -> str | None:
    if p.side != "buy":
        return None
    from .risk import chasing, wild_gap
    try:
        cfg, bars, px = load_yaml("strategy.yaml"), br.daily_bars(p.symbol), br.last_price(p.symbol)
        return chasing("long", bars, px, cfg.get("no_long_after_jump_pct", 25), wild_pct=cfg.get("no_long_after_jump_wild_pct")) or wild_gap(bars, px, cfg.get("no_long_after_gap_pct", 8), utcnow())
    except Exception:
        log.exception("could not re-check %s before buying", p.symbol)
        return None


def _too_dear(br, p: Proposal, th: Thesis | None) -> bool:
    """Beyond the worst price the idea may be entered at. It is in the stock's own currency, like the prices in the idea; the broker's are in dollars."""
    limit = (th.meta or {}).get("entry_limit") if th and th.status == "open" else None
    if not limit:
        return False
    from .simbroker import fx_to_usd
    px = br.last_price(p.symbol) / (fx_to_usd(p.symbol) if get_settings().broker == "sim" else 1)
    return px > limit if p.side == "buy" else px < limit


def _out_of_reach(br, p: Proposal) -> str | None:
    """A price far from the one the order was sized at: a split, bad data, or a different trade from the one that was judged."""
    from . import market
    from .simbroker import _exchange
    try:
        k = br.last_price(p.symbol) / p.entry_ref_price
    except Exception:
        return None
    if not .5 < k < 2:
        return f"price is {k:.2f} times what it was when this was decided"
    try:
        ex = _exchange(p.symbol) or ("UTC", dt.time(0), dt.time(0))
        made = (p.created_at or utcnow()).replace(tzinfo=dt.UTC)      # a split counts from the opening bell of its day
        since = [d for d, _ in market.splits(p.symbol) if made < dt.datetime.combine(d, ex[1], ZoneInfo(ex[0])) <= dt.datetime.now(dt.UTC)]
    except Exception:
        return None
    return f"the stock was split on {since[-1]}, after this was decided" if since else None


def _card_limit(th: Thesis | None, notional: float, equity: float, own: list[dict[str, Any]]) -> list[str]:
    """Finds from cards are untested. Together they get a small share of the account, and only while it has room left for the next trades of the tested readers: both share one
    limit on what is held, and eight cards would have taken the money of six readers' trades."""
    if th is None or (th.meta or {}).get("source") != "cards":
        return []
    c = load_yaml("flow.yaml").get("cards") or {}
    with session() as db:
        rows = db.execute(select(Proposal.symbol, Proposal.notional, Thesis.meta).join(Thesis, Thesis.id == Proposal.thesis_id)
                          .where(Proposal.state.in_(LIVE), Proposal.role == "main", Proposal.thesis_id != th.id)).all()
    held = {x["symbol"] for x in own}
    mine = sum(n or 0 for _, n, meta in rows if (meta or {}).get("source") == "cards") + notional
    gross = sum(abs(float(x["market_value"])) for x in own) + sum(n or 0 for sym, n, _ in rows if sym not in held) + notional
    most, free = c.get("max_share_pct", 15), 100 - load_yaml("risk.yaml")["dry_powder_pct"] - c.get("leave_free_pct", 25)
    return ([f"cards would hold {mine / equity:.0%} of the account, {most}% is their share"] if mine / equity * 100 > most else []) \
        + ([f"the account would be {gross / equity:.0%} full; above {free}% the room is kept for the tested readers"] if gross / equity * 100 > free else [])


def _no_room(br: Any, p: Proposal, th: Thesis | None, waits: list[dict[str, Any]] | None = None) -> str | None:
    """The account's limits once more, at the moment of buying: a night's ideas were each checked against what was held then, not against each other.
    `waits`: shorts ahead of it in the row that may only be sold once the price ticks up. They keep their place."""
    acct = br.account()
    equity = float(acct["equity"])
    own = [x for x in br.positions() if x["symbol"] != hedge.symbol()] + (waits or [])
    found = check_portfolio(p.symbol, p.notional or 0, equity, own, (equity / float(acct["last_equity"]) - 1) * 100, th.tier if th else "small", "long" if p.side == "buy" else "short")
    found += [f"already in {p.symbol}"] if any(x["symbol"] == p.symbol for x in own) else []
    return "; ".join(found + _card_limit(th, p.notional or 0, equity, own)) or None


def _same_money(br: Any, p: Proposal) -> None:
    """The same amount of money when the price has risen since the order was made. With the old number of shares a short in a stock that gaps up by
    80% would be 80% too big, and it is the squeezed ones that gap."""
    fits = (p.notional or p.qty * p.entry_ref_price) / br.last_price(p.symbol)      # from the planned money: a second try must not shrink it twice
    if p.qty <= fits * 1.01:
        return
    with session() as db:
        row = db.get(Proposal, p.id)
        less = round(fits, 4) if load_yaml("risk.yaml").get("fractional_shares") or p.qty % 1 else max(int(fits), 1)
        row.risk_usd = p.risk_usd * less / p.qty if p.risk_usd else p.risk_usd         # sync_fills widens the stop with the price again
        row.qty = p.qty = less


def _parent_gone(p: Proposal) -> bool:
    """A hedge leg waits for its main leg, and is dropped with it."""
    with session() as db:
        main = db.get(Proposal, p.parent_id) if p.parent_id else None
        if main and main.state == "canceled":
            db.get(Proposal, p.id).state = "canceled"
        return bool(main and main.state not in ("submitted", "filled"))


def execute_approved() -> int:
    br = get_broker()
    n = 0
    with session() as db:
        if is_halted(db):
            return 0
        for p in db.scalars(select(Proposal).where(Proposal.state == "proposed", Proposal.expires_at < utcnow())):
            p.state = "expired"
        for p in db.scalars(select(Proposal).where(Proposal.state == "approved", Proposal.created_at < utcnow() - dt.timedelta(days=5))):
            if _stale(p.symbol, p.created_at):
                p.state, p.note = "canceled", "never filled within five days: its market did not trade, or a short found no price it may be sold at"
        approved = db.scalars(select(Proposal).where(Proposal.state == "approved")).all()
        cards = set(db.scalars(select(Thesis.id).where(Thesis.id.in_([p.thesis_id for p in approved]), func.json_extract(Thesis.meta, "$.source") == "cards")))
    waits: list[dict[str, Any]] = []
    for p in sorted(approved, key=lambda p: p.thesis_id in cards):        # at the open the tested trades take their places first
        if not br.clock(p.symbol)["is_open"]:
            continue   # each exchange on its own hours; the order waits for the open
        if getattr(br, "name", "") == "sim" and simbroker.price_is_older(p.symbol, p.created_at):
            continue   # and for the first price from after it was given
        with session() as db:
            th = db.get(Thesis, p.thesis_id) if p.thesis_id else None
        try:
            sent = br.order_by_client_id(p.client_order_id)
        except Exception:
            log.exception("could not ask for the order of %s", p.symbol)
            continue
        if sent:                        # the program stopped between sending it and noting that: it must not be dropped now, the position may exist
            with session() as db:
                db.get(Proposal, p.id).state = "submitted"
            n += 1
            continue
        if p.role == "main":
            if th and (th.meta or {}).get("enter") == "next_open" and _made_this_session(th):
                continue
            try:
                if _too_dear(br, p, th):    # like a limit order: it waits for its price, five days at most
                    continue
            except Exception:
                log.exception("no price to compare with the limit of %s, again on the next pass", p.symbol)
                continue
            try:
                why = ("its idea was dropped meanwhile" if th and th.status != "open" else None) or _day_is_near(th) or _chasing_now(br, p) or _out_of_reach(br, p)
                if not why and p.side == "sell":
                    why = _loan(p, th)
                    if why and not why.startswith("cannot be sold short") and utcnow() - (simbroker.session_start(p.symbol) or dt.datetime.min) < WAIT_FOR_LOAN:
                        continue
                why = why or (None if p.side == "sell" else next((f"not buying: {x}" for x in facts.no_buy(p.symbol)), None))
                full = None if why else _no_room(br, p, th, waits)
                if full and utcnow() - (simbroker.session_start(p.symbol) or dt.datetime.min) < WAIT_FOR_ROOM:
                    continue            # what leaves at the open has not all traded yet
                why = why or full
            except Exception:
                log.exception("last check of %s failed, again on the next pass", p.symbol)
                continue
            if why:   # it was fine when proposed, but the stock has jumped since (a gap at the open), or the company filed for new shares overnight
                with session() as db:
                    for row in db.scalars(select(Proposal).where((Proposal.id == p.id) | (Proposal.parent_id == p.id))):
                        row.state, row.note = "canceled", why
                    log_decision(db, "proposal_blocked", p.id, violations=[why])
                simbroker.waited_for_uptick(p.symbol)       # forgotten with the order: the next one in this share counts its own minutes
                if th:
                    _risk_reject(th, why)
                continue
        elif _parent_gone(p):
            continue
        try:
            if p.role == "main" and p.side == "sell" and getattr(br, "name", "") == "sim" and not simbroker.short_may_fill(p.symbol):
                waits.append({"symbol": p.symbol, "market_value": p.notional or 0})
                continue                # the exchange lets it be offered only above the bid: again on the next pass
        except Exception:
            log.exception("could not see whether %s may be sold short now, again on the next pass", p.symbol)
            continue
        if getattr(br, "name", "") == "sim" and not simbroker.market_open(p.symbol):
            continue                    # it shut while this pass was running: sent now, it would be filled tomorrow without any of these checks
        with ACTING:                    # /flatten waits for the order that is on its way, and sees it
            with session() as db:
                if is_halted(db):       # /halt or /flatten came while this pass was running
                    break
                if db.get(Proposal, p.id).state != "approved":          # or /resetpaper did
                    continue
            try:
                # Plain market entry. Stops, trailing, targets and time stops are managed by manage_exits.
                if p.role == "main" and p.entry_ref_price:
                    _same_money(br, p)
                o = br.submit_bracket(p.symbol, p.side, p.qty, None, None, p.client_order_id)
                with session() as db:
                    row = db.get(Proposal, p.id)
                    row.state, row.broker_order_id = "submitted", o["id"]
                    log_decision(db, "submitted", p.id, order=o["id"], borrow=borrow.look(p.symbol) if p.side == "sell" and p.role == "main" else None,
                                 waited_for_uptick_min=simbroker.waited_for_uptick(p.symbol))
                n += 1
            except Exception as e:
                log.exception("submit failed for %s", p.id)
                with session() as db:
                    db.get(Proposal, p.id).note = f"submit error: {e}"
    return n


def _loan(p: Proposal, th: Thesis | None) -> str | None:
    """Why the shares for a short cannot be borrowed as the order is about to go out. A rule decides in the evening: by the open the fee may be past its limit, and then the trade is no longer the tested one."""
    meta = (th.meta or {}) if th else {}
    limit = meta.get("max_borrow_fee_pct")
    lent = borrow.look(p.symbol) if limit else None
    if no := f"borrowing costs {lent[0]:.0f}% a year by now, the rule allows {limit:g}%" if lent and lent[0] > limit else borrow.refusal(p.symbol, p.qty):
        return no
    if meta.get("thin_short") or meta.get("source") == "fund_rights":            # trades only because the real list has the share: without the list there is no such trade
        least = meta.get("min_available") or 0
        return "no list of shares to borrow at the opening" if lent is None else f"only {lent[1]:,} shares to borrow by now, the rule asks for {least:,}" if lent[1] < least else None
    return None


def _hold_until(symbol: str, filled: dt.datetime, days: float, bell: bool = False, weekdays: bool = False) -> dt.datetime:
    """The same time of day so many sessions later. A fill of the first half hour leaves with the opening bell, so that its place is free for the
    orders of that open: at the very minute of its fill it left just after they had been turned away. `bell`: a trade tested
    from opening to opening leaves with it even if its short had to wait for the price. `weekdays`: holidays are already counted in `days`."""
    from .market import sessions_later
    from .simbroker import NY, _exchange, closed_days
    ex = _exchange(symbol)
    tz = ZoneInfo(ex[0] if ex else "UTC")
    at = filled.replace(tzinfo=dt.UTC).astimezone(tz)
    clock = at.time()
    if ex and (bell or dt.timedelta(0) <= at - dt.datetime.combine(at.date(), ex[1], tz) < WAIT_FOR_ROOM):
        clock = ex[1]
    closed = () if weekdays else closed_days(symbol)
    return dt.datetime.combine(sessions_later(at.date(), round(days), us=tz == NY, closed=closed), clock, tz).astimezone(dt.UTC).replace(tzinfo=None)


def _day_is_near(th: Thesis | None) -> str | None:
    """A trade that ends on a fixed date is not begun the day before it or later: what it was bought for has happened by then. A bet on a report also has a last day to begin (`first`):
    an order left over from it, because the server was down or a short found no price, would have been filled after the report."""
    first, out = ((th.meta or {}).get(k) if th else None for k in ("first", "out"))
    if first and utcnow() >= _opening(first, th.ticker, 2):
        return f"too late: the report it is about may be out since {first}"
    return f"too late: it is to be sold on {out}" if out and utcnow() >= _opening(out, th.ticker) - dt.timedelta(hours=12) else None


def _opening(day: str, symbol: str, bell: int = 1) -> dt.datetime:
    """The opening of that day where the share trades (bell 2: its close): for a trade that ends on a fixed date, however late it was filled."""
    from .simbroker import _exchange
    ex = _exchange(symbol)
    return dt.datetime.combine(dt.date.fromisoformat(day), ex[bell] if ex else dt.time(0), ZoneInfo(ex[0] if ex else "UTC")).astimezone(dt.UTC).replace(tzinfo=None)


def sync_fills() -> None:
    from . import recorder
    with ACTING:                        # not while another thread buys or closes: what it holds and what is on file would not match
        filled, closed = _book_fills(get_broker())
    _tell_fills(filled)
    for pid in closed:
        recorder.on_close(pid)


def _book_fills(br: Any) -> tuple[list[int], list[int]]:
    held = br.symbols() if hasattr(br, "symbols") else {p["symbol"] for p in br.positions()}
    filled, closed, orders, sold = [], [], {}, {}
    with session() as db:
        rows = db.execute(select(Proposal.id, Proposal.client_order_id, Proposal.symbol, Proposal.filled_at, Proposal.state).where(Proposal.state.in_(["submitted", "filled"]))).all()
    for pid, cid, symbol, since, state in rows:               # outside any write: the simulator may fill one now, and needs the database for that itself
        try:
            orders[pid] = br.order_by_client_id(cid)
            if state == "filled" and symbol not in held and hasattr(br, "closing"):
                sold[pid] = br.closing(symbol, since)
        except Exception:
            log.exception("could not ask for the order of proposal %s", pid)
    with session() as db:
        for p in db.scalars(select(Proposal).where(Proposal.id.in_([k for k, o in orders.items() if o]), Proposal.state.in_(["submitted", "filled"]))):
            o = orders[p.id]
            if p.state == "submitted" and o["status"] == "filled":
                p.state, p.fill_price = "filled", float(o["filled_avg_price"])
                p.filled_at, p.peak_price = utcnow(), p.fill_price
                if p.role == "main" and p.entry_ref_price:   # keep the planned distances: an order can fill far from the price it was planned at
                    k = p.fill_price / p.entry_ref_price
                    p.stop_price, p.take_profit, p.risk_usd = (x * k if x else x for x in (p.stop_price, p.take_profit, p.risk_usd))
                th = db.get(Thesis, p.thesis_id) if p.thesis_id else None
                days = ((th.meta or {}).get("time_stop_days") if th else None) or load_yaml("strategy.yaml").get("default_time_stop_days", 5)
                p.hold_until = _opening((th.meta or {})["out"], p.symbol) if th and (th.meta or {}).get("out") else _hold_until(
                    p.symbol, p.filled_at, days, bell=bool(th and (th.meta or {}).get("enter") == "next_open"),
                    weekdays=bool(th and "hk_unlock" in ((th.meta or {}).get("source"), (th.meta or {}).get("rule"))))      # that rule counts Hong Kong's holidays into its days (hkunlock.run)
                filled.append(p.id)
            elif p.state == "submitted" and o["status"] in ("canceled", "expired", "rejected"):
                p.state = "canceled"
            elif p.state == "filled" and p.symbol not in held:
                p.state, p.closed_at = "closed", utcnow()
                legs = [l for l in (o.get("legs") or []) if l.get("status") == "filled"]
                if legs and p.fill_price:
                    p.exit_price = float(legs[0]["filled_avg_price"])
                    sign = 1 if p.side == "buy" else -1
                    p.pnl_usd = (p.exit_price - p.fill_price) * p.qty * sign
                elif (out := sold.get(p.id)) and p.fill_price:      # the program stopped between the sale and its booking (_close): the money was right, the trade would be missing from every count
                    p.exit_price, p.exit_reason = float(out["filled_avg_price"]), "restart"
                    p.pnl_usd = (p.exit_price - p.fill_price) * p.qty * (1 if p.side == "buy" else -1) - (out.get("commission") or 0) - (out.get("borrowing") or 0) - (o.get("commission") or 0)
                log_decision(db, "closed", p.id, pnl=p.pnl_usd)
                closed.append(p.id)
    return filled, closed


def _tell_fills(filled: list[int]) -> None:
    from . import recorder
    for pid in filled:
        recorder.on_fill(pid)
        try:
            from .telegram import send_later
            with session() as db:
                p = db.get(Proposal, pid)
                th = db.get(Thesis, p.thesis_id) if p.thesis_id else None
                msg = (f"PAPER {'BUY' if p.side == 'buy' else 'SHORT'} {p.symbol} {p.qty:g} @ {p.fill_price:.2f} "
                       f"(${p.notional or 0:,.0f}, stop {p.stop_price or 0:.2f}, target {p.take_profit or 0:.2f})"
                       + (f"\n[{th.tier}] {th.driver[:200]}" if th else ""))
            if p.role == "main":
                send_later(msg, topic="Alerts")
        except Exception:
            log.exception("fill alert failed")


def halt(flatten: bool = False) -> str:
    """No new orders. With flatten, close everything too, one by one: a holding without a price must not keep the others open."""
    from .db import kv_set
    with session() as db:
        kv_set(db, "halted", "1")
        log_decision(db, "halt", "", flatten=flatten)
    if not flatten:
        return ""
    br = get_broker()
    if not hasattr(br, "lost"):                 # a real broker closes everything itself; sync_fills books it
        br.close_all()
        return "Flattening all positions."
    done, left = [], {}
    try:
        br.adjust_splits()
    except Exception:
        log.exception("splits not looked up before flattening")
    from .simbroker import SimOrder, quote
    with ACTING, session() as db:               # an order that is on its way is finished first, and closed with the rest
        for o in db.scalars(select(SimOrder).where(SimOrder.status == "new")):
            o.status = "canceled"
    sync_fills()
    with session() as db:
        rows = {p.symbol: p for p in db.scalars(select(Proposal).where(Proposal.state == "filled", Proposal.role == "main"))}
    for h in br.positions():
        s = h["symbol"]
        try:
            if not .7 < quote(s) / float(h["current_price"]) < 1.43:
                raise ValueError("its price jumped, perhaps a split")
            if not simbroker.tradable_now(s):               # sold now, it would get a price of yesterday that nobody pays any more
                raise ValueError("its market is shut")
            if s in rows:
                _close(br, rows[s], "flattened", float(h["current_price"]))
            else:
                br.close_position(s)
            done.append(s)
        except Exception as e:
            log.exception("could not flatten %s", s)
            left[s] = str(e)
    return f"Closed {len(done)}: {', '.join(done) or 'nothing was open'}." + (
        f"\nNOT closed: {', '.join(left)} (market shut, or no sure price right now). Their stops keep running; send /flatten again when it is open." if left else "")


def manage_exits() -> int:
    """Every minute while the market is open: update best price, move stops to breakeven and trail them,
    and exit on stop, trailing stop, target, time stop, or a killed thesis. Hedge legs close with their main leg."""
    br = get_broker()
    st = load_yaml("strategy.yaml")
    held = {p["symbol"]: p for p in br.positions()}
    lost = br.lost() if hasattr(br, "lost") else {}
    n = 0
    with session() as db:
        rows = db.scalars(select(Proposal).where(Proposal.state == "filled", Proposal.role == "main")).all()
        gave = json.loads(kv_get(db, "sim_ex_days", "{}"))
    _close_legs(br)
    for p in rows:
        gone = p.symbol in lost
        if p.symbol not in held or not p.fill_price or not (gone or br.clock(p.symbol)["is_open"]):
            continue
        px = float(held[p.symbol]["current_price"])
        with session() as db:
            th = db.get(Thesis, p.thesis_id) if p.thesis_id else None
            alive = th is None or th.status == "open"
        entry = p.fill_price * (1 - (gave.get(str(p.id)) or {}).get("paid", 0))       # less the dividends since then: or a short would count as ahead by them and get a tight stop, and a long that is ahead as dead money
        reason, new_stop, peak = exit_decision(p.side, entry, p.stop_price or entry * (0.97 if p.side == "buy" else 1.03),
                                               p.take_profit, p.peak_price or entry, px, utcnow(),
                                               p.hold_until, alive, st | ((th.meta or {}).get("exits") or {} if th else {}),
                                               r=(p.risk_usd / p.qty) if p.risk_usd and p.qty else None)
        reason = "no_price" if gone else reason
        with session() as db:
            row = db.get(Proposal, p.id)
            if new_stop != row.stop_price:
                log_decision(db, "stop_moved", p.id, old=row.stop_price, new=new_stop, price=px)
            row.stop_price, row.peak_price = new_stop, peak
        if not reason:
            continue
        try:
            _close(br, p, reason, px, lost.get(p.symbol))
            n += 1
        except Exception:                       # one that cannot be closed now must not keep the stops of the others from working
            log.exception("could not close %s", p.symbol)
    return n


def _close_legs(br: Any) -> None:
    """Hedge legs whose main trade is closed. Outside the write that closed it: this asks for prices and writes to the database itself."""
    with session() as db:
        legs = [(h.id, h.symbol, db.get(Proposal, h.parent_id)) for h in db.scalars(select(Proposal).where(Proposal.role == "hedge", Proposal.state == "filled"))]
    for hid, symbol, main in legs:
        if not main or main.state != "closed":
            continue
        try:
            br.close_position(symbol)
        except Exception:
            log.exception("hedge close failed %s, again on the next pass", symbol)
            continue
        with session() as db:
            h = db.get(Proposal, hid)
            h.state, h.closed_at, h.exit_reason = "closed", utcnow(), f"main_{main.exit_reason}"


def _close(br: Any, p: Proposal, reason: str, px: float, at: float | None = None) -> None:
    """Close a trade and its hedge leg, book what the account really made, and say so. `at`: the price for one that has no market any more."""
    with ACTING:
        with session() as db:
            if db.get(Proposal, p.id).state != "filled":            # a stop and /flatten at the same moment: the other one was faster
                return
        out = br.close_position(p.symbol, at) if at else br.close_position(p.symbol)
        out = out if isinstance(out, dict) else {}
        px = out.get("filled_avg_price") or px
        fees = (out.get("commission") or 0) + (out.get("borrowing") or 0) + ((br.order_by_client_id(p.client_order_id) or {}).get("commission") or 0)
        with session() as db:
            row = db.get(Proposal, p.id)
            row.exit_price, row.exit_reason = px, reason
            row.pnl_usd = net = (px - row.fill_price) * row.qty * (1 if row.side == "buy" else -1) - fees
            row.state, row.closed_at = "closed", utcnow()
            log_decision(db, "closed", p.id, reason=reason, price=px, pnl=row.pnl_usd)
        _close_legs(br)
    from . import recorder
    recorder.on_close(p.id)
    from .telegram import send_later
    with session() as db:
        th = db.get(Thesis, p.thesis_id) if p.thesis_id else None
        waits = bool(th and th.direction == "long" and (th.meta or {}).get("source") in ("special_dividend", "hk_dividend")) and reason == "time_stop"
    send_later(f"EXIT {p.symbol} ({reason}) @ {px:.2f}  pnl ${net:,.0f}" + (" (without the dividend it was held for: that is booked at noon in New York)" if waits else ""), topic="Alerts")


manage_stops = manage_exits  # backwards-compatible name
