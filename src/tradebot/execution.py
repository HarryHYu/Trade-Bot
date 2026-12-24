"""Thesis -> Proposal(s) -> approval gate -> broker. Every transition is logged.
proposed -> approved | rejected | expired -> submitted -> filled -> closed"""
from __future__ import annotations

import datetime as dt
import logging
import time
import uuid
from zoneinfo import ZoneInfo

from . import borrow, facts, hedge
from .broker import get_broker
from .config import get_settings, load_yaml
from .db import Proposal, Thesis, is_halted, log_decision, select, session, utcnow
from .risk import check_portfolio, exit_decision, size

log = logging.getLogger(__name__)
LIVE = ["proposed", "approved", "submitted", "filled"]   # proposal states that hold, or are about to hold, a position


RULES = ("new_shares", "doubled", "halted", "insiders")       # trades from a tested rule, without a model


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


def propose_for_thesis(thesis_id: int) -> list[int]:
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
    chase = chasing(th.direction, bars, price, load_yaml("strategy.yaml").get("no_long_after_jump_pct", 25))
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
        mult, why = (1.0, "") if src in RULES else regime_multiplier(   # tested in rising and falling markets alike
            th.direction, br.daily_bars(rcfg.get("regime", {}).get("index", "SPY")), rcfg)
    except Exception:
        mult, why = 1.0, ""
    if mult != 1.0:
        sz.qty = round(sz.qty * mult, 4) if sz.qty % 1 else max(int(sz.qty * mult), 1)
        sz.notional, sz.risk_usd = sz.notional * mult, sz.risk_usd * mult
        sz.reasons.append(why)
    own = [p for p in br.positions() if p["symbol"] != hedge.symbol()]   # the hedge takes no slot and lowers risk
    violations = check_portfolio(th.ticker, sz.notional, equity, own, day_pnl_pct, th.tier, th.direction)
    flagged = facts.no_buy(th.ticker) if th.direction == "long" else []
    with session() as db:
        from .risk import same_theme
        cap = load_yaml("risk.yaml").get("max_theme_positions", 3)
        live = db.execute(select(Thesis).join(Proposal, Proposal.thesis_id == Thesis.id)
                          .where(Proposal.state.in_(LIVE), Proposal.role != "hedge", Thesis.id != th.id)).scalars().unique().all()
        if db.scalar(select(Proposal.id).where(Proposal.symbol == th.ticker, Proposal.state.in_(LIVE), Proposal.role != "hedge").limit(1)):
            violations.append(f"already in {th.ticker}")   # one position per name: a second would double it or net against it
        if th.ticker == hedge.symbol():
            violations.append(f"{th.ticker} is the hedge")
        n = sum((x.meta or {}).get("source") == src for x in live)
        room = {"readers": load_yaml("risk.yaml").get("max_reader_positions", 12)} | {k: (load_yaml("strategy.yaml").get(k) or {}).get("max_open", 5) for k in RULES}
        rest = load_yaml("risk.yaml").get("max_reader_untested", 99)
        untested = lambda x: (x.meta or {}).get("source") == "readers" and not (x.direction == "short" and ((x.meta or {}).get("swing") or 0) >= 4)
        if src in room and n >= room[src]:
            violations.append(f"already {n} open positions from {src}")
        elif untested(th) and sum(map(untested, live)) >= rest:
            violations.append(f"already {rest} open longs and calm shorts from readers, the rest of their places are for shorts in volatile stocks")
        if flagged:
            violations.append(f"not buying: {flagged[0]}")
        # Only the readers label the theme; elsewhere security_type is a kind of stock ("biotech"), which is not one bet.
        by_reader = lambda x: (x.meta or {}).get("source") == "readers"
        if by_reader(th) and sum(by_reader(x) and x.direction == th.direction and same_theme(x.security_type, th.security_type) for x in live) >= cap:
            violations.append(f"already {cap} open {th.direction} positions on the theme '{th.security_type}'")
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
    from .db import kv_get
    s = get_settings()
    with session() as db:
        mode = kv_get(db, "approval_mode", s.approval_mode)  # /mode from Telegram overrides .env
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


def _created_this_session(p: Proposal) -> bool:
    from .simbroker import session_start
    start = session_start(p.symbol)
    return bool(start and p.created_at and p.created_at >= start)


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
    from .risk import chasing
    try:
        return chasing("long", br.daily_bars(p.symbol), br.last_price(p.symbol), load_yaml("strategy.yaml").get("no_long_after_jump_pct", 25))
    except Exception:
        log.exception("could not re-check %s before buying", p.symbol)
        return None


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
            p.state, p.note = "canceled", "never filled: its market did not trade within five days"
        approved = db.scalars(select(Proposal).where(Proposal.state == "approved")).all()
    for p in approved:
        if not br.clock(p.symbol)["is_open"]:
            continue   # each exchange on its own hours; the order waits for the open
        if p.role == "main":
            with session() as db:
                th = db.get(Thesis, p.thesis_id) if p.thesis_id else None
            if th and (th.meta or {}).get("enter") == "next_open" and _created_this_session(p):
                continue
            try:
                why = _chasing_now(br, p) or _out_of_reach(br, p) or (borrow.refusal(p.symbol, p.qty) if p.side == "sell" else next((f"not buying: {x}" for x in facts.no_buy(p.symbol)), None))
            except Exception:
                log.exception("last check of %s failed, again on the next pass", p.symbol)
                continue
            if why:   # it was fine when proposed, but the stock has jumped since (a gap at the open), or the company filed for new shares overnight
                with session() as db:
                    for row in db.scalars(select(Proposal).where((Proposal.id == p.id) | (Proposal.parent_id == p.id))):
                        row.state, row.note = "canceled", why
                    log_decision(db, "proposal_blocked", p.id, violations=[why])
                if th:
                    _risk_reject(th, why)
                continue
        elif _parent_gone(p):
            continue
        try:
            # Plain market entry. Stops, trailing, targets and time stops are managed by manage_exits.
            o = br.submit_bracket(p.symbol, p.side, p.qty, None, None, p.client_order_id)
            with session() as db:
                row = db.get(Proposal, p.id)
                row.state, row.broker_order_id = "submitted", o["id"]
                log_decision(db, "submitted", p.id, order=o["id"], borrow=borrow.look(p.symbol) if p.side == "sell" and p.role == "main" else None)
            n += 1
        except Exception as e:
            log.exception("submit failed for %s", p.id)
            with session() as db:
                db.get(Proposal, p.id).note = f"submit error: {e}"
    return n


def sync_fills() -> None:
    from . import recorder
    br = get_broker()
    held = {p["symbol"] for p in br.positions()}
    filled, closed = [], []
    with session() as db:
        for p in db.scalars(select(Proposal).where(Proposal.state.in_(["submitted", "filled"]))):
            o = br.order_by_client_id(p.client_order_id)
            if not o:
                continue
            if p.state == "submitted" and o["status"] == "filled":
                p.state, p.fill_price = "filled", float(o["filled_avg_price"])
                p.filled_at, p.peak_price = utcnow(), p.fill_price
                if p.role == "main" and p.entry_ref_price:   # keep the planned distances: an order can fill far from the price it was planned at
                    k = p.fill_price / p.entry_ref_price
                    p.stop_price, p.take_profit, p.risk_usd = (x * k if x else x for x in (p.stop_price, p.take_profit, p.risk_usd))
                th = db.get(Thesis, p.thesis_id) if p.thesis_id else None
                days = ((th.meta or {}).get("time_stop_days") if th else None) or load_yaml("strategy.yaml").get("default_time_stop_days", 5)
                p.hold_until = p.filled_at + dt.timedelta(days=round(days * 7 / 5))  # trading days -> calendar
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
                log_decision(db, "closed", p.id, pnl=p.pnl_usd)
                closed.append(p.id)
    for pid in filled:
        recorder.on_fill(pid)
        try:
            from .telegram import send
            with session() as db:
                p = db.get(Proposal, pid)
                th = db.get(Thesis, p.thesis_id) if p.thesis_id else None
                msg = (f"PAPER {'BUY' if p.side == 'buy' else 'SHORT'} {p.symbol} {p.qty:g} @ {p.fill_price:.2f} "
                       f"(${p.notional or 0:,.0f}, stop {p.stop_price or 0:.2f}, target {p.take_profit or 0:.2f})"
                       + (f"\n[{th.tier}] {th.driver[:200]}" if th else ""))
            if p.role == "main":
                send(msg, topic="Alerts")
        except Exception:
            log.exception("fill alert failed")
    for pid in closed:
        recorder.on_close(pid)


def halt(flatten: bool = False) -> None:
    from .db import kv_set
    with session() as db:
        kv_set(db, "halted", "1")
        log_decision(db, "halt", "", flatten=flatten)
    if flatten:
        get_broker().close_all()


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
    for p in rows:
        gone = p.symbol in lost
        if p.symbol not in held or not p.fill_price or not (gone or br.clock(p.symbol)["is_open"]):
            continue
        px = float(held[p.symbol]["current_price"])
        with session() as db:
            th = db.get(Thesis, p.thesis_id) if p.thesis_id else None
            alive = th is None or th.status == "open"
        reason, new_stop, peak = exit_decision(p.side, p.fill_price, p.stop_price or p.fill_price * 0.97,
                                               p.take_profit, p.peak_price or p.fill_price, px, utcnow(),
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
        out = br.close_position(p.symbol, lost[p.symbol]) if gone else br.close_position(p.symbol)
        out = out if isinstance(out, dict) else {}
        px = out.get("filled_avg_price") or px
        fees = (out.get("commission") or 0) + (out.get("borrowing") or 0) + ((br.order_by_client_id(p.client_order_id) or {}).get("commission") or 0)
        with session() as db:
            row = db.get(Proposal, p.id)
            row.exit_price, row.exit_reason = px, reason
            row.pnl_usd = net = (px - row.fill_price) * row.qty * (1 if row.side == "buy" else -1) - fees          # what the account really made
            row.state, row.closed_at = "closed", utcnow()
            log_decision(db, "closed", p.id, reason=reason, price=px, pnl=row.pnl_usd)
            for h in db.scalars(select(Proposal).where(Proposal.parent_id == p.id, Proposal.state == "filled")):
                try:
                    br.close_position(h.symbol)
                except Exception:
                    log.exception("hedge close failed %s", h.symbol)
                h.state, h.closed_at, h.exit_reason = "closed", utcnow(), f"main_{reason}"
        from . import recorder
        recorder.on_close(p.id)
        from .telegram import send
        send(f"EXIT {p.symbol} ({reason}) @ {px:.2f}  pnl ${net:,.0f}",
             topic="Alerts")
        n += 1
    return n


manage_stops = manage_exits  # backwards-compatible name
