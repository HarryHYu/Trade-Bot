"""Armed orders: watch theses with machine-checkable triggers. A price trigger that fires turns the thesis into a small
trade at once; an event trigger (keywords in a new item) sends the idea back to Opus for a fast check. Every arming and
firing is announced on Telegram and recorded in the ledger."""
from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from .db import ArmedOrder, Item, Lead, Thesis, log_decision, select, session, utcnow

log = logging.getLogger(__name__)


def arm(thesis_id: int, triggers: list[Any], max_n: int = 3) -> int:
    n = 0
    with session() as db:
        th = db.get(Thesis, thesis_id)
        for tr in triggers[:max_n]:
            if tr.kind == "price" and (tr.op == "none" or tr.level is None):
                continue
            if tr.kind == "event" and len(tr.keywords) < 2:
                continue
            db.add(ArmedOrder(thesis_id=thesis_id, ticker=th.ticker, direction=tr.direction, kind=tr.kind,
                              op=tr.op if tr.kind == "price" else "", level=tr.level, keywords=[k.lower() for k in tr.keywords],
                              description=tr.description[:400],
                              expires_at=utcnow() + dt.timedelta(days=max(1, min(tr.expires_days, 60)))))
            n += 1
        if n:
            log_decision(db, "armed", thesis_id, ticker=th.ticker, n=n)
    if n:
        from .telegram import send
        send(f"ARMED {n} trigger(s) on {th.ticker} (thesis #{thesis_id}): " + "; ".join(t.description for t in triggers[:max_n]),
             topic="Research")
    return n


def _local_price(symbol: str) -> float:
    from .simbroker import fx_to_usd, quote
    return quote(symbol) / fx_to_usd(symbol)


def check() -> list[str]:
    """Every few minutes: expire old orders, fire price triggers on the latest price, event triggers on new items."""
    from . import execution, ledger, recorder
    from .simbroker import market_open
    events = []
    now = utcnow()
    with session() as db:
        for o in db.scalars(select(ArmedOrder).where(ArmedOrder.status == "armed", ArmedOrder.expires_at < now)):
            o.status = "expired"
        orders = [(o.id, o.thesis_id, o.ticker, o.direction, o.kind, o.op, o.level, o.keywords, o.tier, o.description,
                   o.created_at) for o in db.scalars(select(ArmedOrder).where(ArmedOrder.status == "armed")).all()]
    for oid, tid, tk, direction, kind, op, level, kws, tier, desc, created in orders:
        fired, note = False, ""
        if kind == "price":
            if not market_open(tk):
                continue
            try:
                px = _local_price(tk)
            except Exception:
                continue
            if (op == "close_above" and px > level) or (op == "close_below" and px < level):
                fired, note = True, f"price {px:.4g} {'above' if op == 'close_above' else 'below'} {level:.4g}"
        else:
            with session() as db:
                items = db.scalars(select(Item).where(Item.observed_at >= created).order_by(Item.id.desc()).limit(3000)).all()
                hit = next((i for i in items if all(k in f"{i.title or ''} {i.text[:2000]}".lower() for k in kws)), None)
                hit_info = (hit.id, hit.title, hit.url) if hit else None
            if hit_info:
                fired, note = True, f"news: {hit_info[1]} {hit_info[2] or ''}"
        if not fired:
            continue
        with session() as db:
            o = db.get(ArmedOrder, oid)
            o.status, o.fired_at, o.note = "fired", utcnow(), note[:500]
            # one fired trigger disarms the thesis's other triggers
            for other in db.scalars(select(ArmedOrder).where(ArmedOrder.thesis_id == tid, ArmedOrder.status == "armed")):
                other.status = "cancelled"
            th = db.get(Thesis, tid)
            log_decision(db, "armed_fired", tid, ticker=tk, trigger_kind=kind, note=note)
            if kind == "price":
                th.tier, th.direction, th.status = tier, direction, "open"
                th.meta = (th.meta or {}) | {"armed_fired": note}
            else:
                item = Item(source="armed_trigger", source_tier=1, external_id=f"armed-{oid}", title=f"Armed trigger fired: {tk}",
                            text=f"ARMED TRIGGER on watch thesis #{tid} fired. Trigger: {desc}. What happened: {note}\n"
                                 f"Earlier thesis: {th.driver}\n{((th.evidence or [{}])[0].get('note') or '')[:5000]}",
                            published_at=utcnow(), triaged=True)
                db.add(item)
                db.flush()
                db.add(Lead(item_id=item.id, tickers=[tk], theme=f"Trigger fired: {desc}", signal_kind="emergency",
                            priority=1.0, urgency="now", summary=note))
        from .telegram import send
        send(f"TRIGGER FIRED {tk} {direction} ({kind}): {desc}\n{note}", topic="Alerts")
        try:
            ledger.add_lead(tk, direction, ledger._today(), f"armed trigger fired: {desc}"[:240], source="opus_armed",
                            ref=ledger.last_close(tk)[1], thesis_id=tid)
        except Exception:
            log.exception("could not record armed fire")
        if kind == "price":
            try:
                execution.propose_for_thesis(tid)
            except Exception:
                log.exception("armed proposal failed for thesis %s", tid)
        else:
            from . import brain, budget
            if budget.left("research") <= 0:
                events.append(f"{tk}: fired but research budget used up today; Opus re-check waits for the queue")
                continue
            try:
                with session() as db:
                    lid = db.scalars(select(Lead.id).where(Lead.signal_kind == "emergency").order_by(Lead.id.desc())).first()
                new_tid = brain.research_lead(lid, fast=True)
                if new_tid:
                    execution.propose_for_thesis(new_tid)
            except Exception:
                log.exception("armed event re-check failed for %s", tk)
        events.append(f"{tk}: {note}")
    return events
