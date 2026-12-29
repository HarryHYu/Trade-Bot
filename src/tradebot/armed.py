"""Armed orders: watch theses with machine-checkable triggers. A price trigger that fires turns the thesis into a small
trade at once; an event trigger (keywords in a new item) sends the idea back to Opus for a fast check. Every arming and
firing is announced on Telegram and recorded in the ledger."""
from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from pydantic import BaseModel

from .db import ArmedOrder, Decision, Item, Lead, Thesis, kv_get, log_decision, select, session, utcnow
from .llm import NoAnswer

log = logging.getLogger(__name__)

# Items the bot writes for itself. They quote trigger texts, so matching them would make a trigger fire itself.
INTERNAL_SOURCES = {"evaluator", "watch_recheck", "armed_trigger"}
_failed: dict[tuple[int, int], int] = {}
COOLDOWN_HOURS = 24   # at most one event re-check per ticker per day


class TriggerMatch(BaseModel):
    satisfied: bool
    reason: str


def _really_happened(desc: str, direction: str, item: tuple, set_on: dt.datetime) -> TriggerMatch:
    """Keywords only say the words appear. Haiku reads the item and says whether the condition itself became true after the trigger was set."""
    from .config import get_settings
    from .llm import claude
    _, title, url, text, published = item
    return claude().parse(
        "evaluate_trigger", get_settings().triage_model,
        "You check whether a news item satisfies a trading trigger. satisfied=true only if the item reports that the "
        "condition HAS happened, for the company the trigger is about, as new information. False if it is denied, only "
        "expected, called for, proposed, conditional, unconfirmed or possible, if it concerns another company, or if it is old news. News sites "
        "and the search tool often serve articles that are months or years old: the event must have happened after the trigger was set. When "
        "the item has no publication date and its text does not show when the event happened, satisfied=false.",
        f"TODAY {utcnow():%d %B %Y}. TRIGGER set on {set_on:%d %B %Y} ({direction}): {desc}\n\nITEM published {published or '(date unknown)'}\n{title}\n{url or ''}\n{(text or '')[:3000]}",
        TriggerMatch, max_tokens=1000)


def arm(thesis_id: int, triggers: list[Any], max_n: int = 3) -> int:
    n = 0
    with session() as db:
        th = db.get(Thesis, thesis_id)
        for old in db.scalars(select(ArmedOrder).where(ArmedOrder.ticker == th.ticker, ArmedOrder.status == "armed")):
            old.status, old.note = "superseded", f"replaced by thesis #{thesis_id}"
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
        from .telegram import send_later
        send_later(f"ARMED {n} trigger(s) on {th.ticker} (thesis #{thesis_id}): " + "; ".join(t.description for t in triggers[:max_n]),
             topic="Research")
    return n


def _local_price(symbol: str) -> float:
    from .simbroker import fx_to_usd, quote
    return quote(symbol) / fx_to_usd(symbol)


def _after_split(tk: str, created: dt.datetime, level: float) -> float:
    """The trigger's level in today's shares. Without this a 4-for-1 split "buys the dip" at a quarter of the price."""
    from . import market
    for day, k in market.splits(tk):
        if day > created.date():
            level /= k
    return level


def check() -> list[str]:
    """Every few minutes: expire old orders, fire price triggers on the latest price, event triggers on new items. While the owner has paused
    the models, only the price triggers."""
    from . import execution, ledger
    from .simbroker import market_open
    events = []
    now = utcnow()
    with session() as db:
        for o in db.scalars(select(ArmedOrder).where(ArmedOrder.status == "armed", ArmedOrder.expires_at < now)):
            o.status = "expired"
        for o in db.scalars(select(ArmedOrder).join(Thesis, Thesis.id == ArmedOrder.thesis_id).where(ArmedOrder.status == "armed", Thesis.status != "open")):
            o.status, o.note = "cancelled", "its idea is closed"        # or a price could reopen and trade what was given up
        paused = kv_get(db, "research_paused", "0") == "1"
        orders = [(o.id, o.thesis_id, o.ticker, o.direction, o.kind, o.op, o.level, o.keywords, o.tier, o.description,
                   o.created_at) for o in db.scalars(select(ArmedOrder).where(ArmedOrder.status == "armed").order_by(ArmedOrder.kind == "event", ArmedOrder.id)).all()]      # prices first: they wait for no model
    for oid, tid, tk, direction, kind, op, level, kws, tier, desc, created in orders:
        fired, note = False, ""
        if kind == "price":
            if not market_open(tk):
                continue
            try:
                px = _local_price(tk)
                hit = lambda: (op == "close_above" and px > level) or (op == "close_below" and px < level)
                if hit() or not .55 < px / level < 1.8:
                    level = _after_split(tk, created, level)
            except Exception:                       # no price, or no word on splits: again on the next pass
                continue
            if hit():
                fired, note = True, f"price {px:.4g} {'above' if op == 'close_above' else 'below'} {level:.4g}"
        elif paused:
            continue
        else:
            with session() as db:
                if db.scalars(select(Decision.id).where(Decision.kind == "armed_fired", Decision.ref == str(tid),
                                                        Decision.ts >= now - dt.timedelta(hours=COOLDOWN_HOURS))).first() or \
                   db.scalars(select(ArmedOrder.id).where(ArmedOrder.ticker == tk, ArmedOrder.kind == "event",
                                                          ArmedOrder.status == "fired",
                                                          ArmedOrder.fired_at >= now - dt.timedelta(hours=COOLDOWN_HOURS))).first():
                    continue
                seen = set((db.get(ArmedOrder, oid).note or "").split(",")) - {""}   # items already checked and refused
                items = db.scalars(select(Item).where(Item.observed_at >= created, Item.source.not_in(INTERNAL_SOURCES))
                                   .order_by(Item.id.desc()).limit(3000)).all()
                hits = [(i.id, i.title, i.url, i.text, i.published_at) for i in items
                        if str(i.id) not in seen and (i.published_at is None or i.published_at >= created - dt.timedelta(days=1))
                        and all(k in f"{i.title or ''} {i.text[:2000]}".lower() for k in kws)][:3]
            for h in hits:
                try:
                    m = _really_happened(desc, direction, h, created)
                except Exception as e:
                    log.exception("trigger check failed for armed order %s", oid)
                    _failed[oid, h[0]] = _failed.get((oid, h[0]), 0) + 1
                    paused = not isinstance(e, (NoAnswer, ValueError))         # the API is away: not asked for every other order too, while the prices wait for the next pass
                    if paused or _failed[oid, h[0]] < 3:
                        break
                    m = TriggerMatch(satisfied=False, reason="no usable answer")       # or it is asked, and paid, every three minutes for ever, and no later news is looked at
                if m.satisfied:
                    fired, note = True, f"news: {h[1]} {h[2] or ''} ({m.reason[:150]})"
                    break
                with session() as db:
                    o = db.get(ArmedOrder, oid)
                    o.note = ",".join([x for x in (o.note or "").split(",") if x][-60:] + [str(h[0])])
        if not fired:
            continue
        lid = None
        with session() as db:
            o = db.get(ArmedOrder, oid)
            o.status, o.fired_at, o.note = "fired", utcnow(), note[:500]
            # one fired trigger disarms the thesis's other triggers
            for other in db.scalars(select(ArmedOrder).where(ArmedOrder.thesis_id == tid, ArmedOrder.status == "armed")):
                other.status = "cancelled"
            th = db.get(Thesis, tid)
            log_decision(db, "armed_fired", tid, ticker=tk, trigger_kind=kind, note=note)
            if kind == "price":
                th.meta = {"opened_as": [th.tier, th.direction]} | (th.meta or {}) | {"armed_fired": note}      # the ninth test counts what Opus said, whatever came of it
                th.tier, th.direction, th.status = tier, direction, "open"
            else:
                item = Item(source="armed_trigger", source_tier=1, external_id=f"armed-{oid}", title=f"Armed trigger fired: {tk}",
                            text=f"ARMED TRIGGER on watch thesis #{tid} fired. Trigger: {desc}. What happened: {note}\n"
                                 f"Earlier thesis: {th.driver}\n{((th.evidence or [{}])[0].get('note') or '')[:5000]}",
                            published_at=utcnow(), triaged=True)
                db.add(item)
                db.flush()
                lead = Lead(item_id=item.id, tickers=[tk], theme=f"Trigger fired: {desc}", signal_kind="emergency",
                            priority=1.0, urgency="now", summary=note)
                db.add(lead)
                db.flush()
                lid = lead.id
        from .telegram import send_later        # with Telegram down the trade must still be made
        send_later(f"TRIGGER FIRED {tk} {direction} ({kind}): {desc}\n{note}", topic="Alerts")
        try:
            ledger.add_lead(tk, direction, ledger._today(), f"armed trigger fired: {desc}"[:240], source="opus_armed",
                            ref=ledger.last_close(tk)[1], thesis_id=tid)
        except Exception:
            log.exception("could not record armed fire")
        if kind == "price":
            execution.propose(tid)
        else:
            from . import brain, budget
            if budget.left("research") <= 0:
                events.append(f"{tk}: fired but research budget used up today; Opus re-check waits for the queue")
                continue
            try:
                new_tid = brain.research_lead(lid, fast=True)
                if new_tid:
                    execution.propose(new_tid)
            except Exception:
                log.exception("armed event re-check failed for %s", tk)
        events.append(f"{tk}: {note}")
    return events
