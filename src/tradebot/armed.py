"""Armed orders: watch theses with machine-checkable triggers. A price trigger that fires turns an idea made by hand
into a small trade at once and is only written down for the others; an event trigger (keywords in a new item) sends the idea back to Opus for a fast check. Every arming and
firing is announced on Telegram and recorded in the ledger."""
from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from pydantic import BaseModel
from sqlalchemy import update

from .config import load_yaml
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
    from .brain import clean
    from .config import get_settings
    from .llm import claude
    _, title, url, text, published = item
    return claude().parse(
        "evaluate_trigger", get_settings().triage_model,
        "You check whether a news item satisfies a trading trigger. satisfied=true only if the item reports that the "
        "condition HAS happened, for the company the trigger names (the share we would trade can be another one), as new information. False if it is denied, only "
        "expected, called for, proposed, conditional, unconfirmed or possible, if it concerns another company than the trigger names, or if it is old news. News sites "
        "and the search tool often serve articles that are months or years old: the event must have happened after the trigger was set. When "
        "the item has no publication date and its text does not show when the event happened, satisfied=false.",
        f"TODAY {utcnow():%d %B %Y, %H:%M} UTC. TRIGGER set on {set_on:%d %B %Y, %H:%M} UTC ({direction}): {desc}\n\nITEM published {f'{published:%d %B %Y, %H:%M} UTC' if published else '(date unknown)'}\n{title}\n{url or ''}\n{clean(text)[:3000]}",
        TriggerMatch, max_tokens=1000)


def arm(thesis_id: int, triggers: list[Any], max_n: int = 3) -> int:
    n = 0
    with session() as db:
        th = db.get(Thesis, thesis_id)
        for old in db.scalars(select(ArmedOrder).where(ArmedOrder.ticker == th.ticker, ArmedOrder.status == "armed")):
            old.status, old.note = "superseded", f"replaced by thesis #{thesis_id}"
        for tr in triggers[:max_n]:
            if tr.kind == "price" and (tr.op == "none" or not tr.level):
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


def true_already(tk: str, tr: Any) -> bool:
    """A price trigger that waits for nothing: its condition holds while it is set and the exchange is open, or its level is in another unit (pounds for a price in pence). It would trade three minutes after "no trade today"."""
    from .simbroker import market_open
    try:
        px = _local_price(tk)
        found = (px > tr.level if tr.op == "close_above" else px < tr.level) and (market_open(tk) or not .2 < px / tr.level < 5)      # with the exchange shut the last close may be old news: "short if the jump fades below X"
    except Exception:                               # no price, or a trigger that arm() leaves out anyway
        return False
    if found:
        log.warning("%s: trigger not set, it is true already at %.4g: %s", tk, px, tr.description)
    return found


def _after_split(tk: str, created: dt.datetime, level: float) -> float:
    """The trigger's level in today's shares. Without this a 4-for-1 split "buys the dip" at a quarter of the price."""
    from . import market
    for day, k in market.splits(tk):
        if day > created.date():
            level /= k
    return level


def _on_paper(th: Thesis) -> bool:
    """Opus says "watch, and buy below 5": in eight old cases that lost 6% against the market. The price is written down in the ledger and trades
    nothing until twenty of them are finished (diary: watch-price-triggers). What the desk armed by hand trades."""
    return load_yaml("risk.yaml").get("watch_price_triggers", "paper") == "paper" and th.tier == "watch" and (th.meta or {}).get("origin") != "claude_code_session"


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
        fired, note, news = False, "", None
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
                if db.scalars(select(Decision.id).where(Decision.kind == "armed_fired", Decision.ref == str(tid), Decision.payload["trigger_kind"].as_string() == "event",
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
                    m = _really_happened(f"{desc} [the share we would trade: {tk}]", direction, h, created)
                except Exception as e:
                    log.exception("trigger check failed for armed order %s", oid)
                    _failed[oid, h[0]] = _failed.get((oid, h[0]), 0) + 1
                    paused = not isinstance(e, (NoAnswer, ValueError))         # the API is away: not asked for every other order too, while the prices wait for the next pass
                    if paused or _failed[oid, h[0]] < 3:
                        break
                    m = TriggerMatch(satisfied=False, reason="no usable answer")       # or it is asked, and paid, every three minutes for ever, and no later news is looked at
                if m.satisfied:
                    fired, news, note = True, h, f"news: {h[1]} {h[2] or ''} ({m.reason[:150]})"
                    break
                with session() as db:
                    o = db.get(ArmedOrder, oid)
                    o.note = ",".join([x for x in (o.note or "").split(",") if x][-60:] + [str(h[0])])
        if not fired:
            continue
        with session() as db:
            # The prices and the model took their time: an idea that another job has closed or armed anew meanwhile stays as that one left it.
            if not db.execute(update(ArmedOrder).where(ArmedOrder.id == oid, ArmedOrder.status == "armed", select(Thesis.id).where(Thesis.id == tid, Thesis.status == "open").exists())
                              .values(status="fired", fired_at=utcnow(), note=note[:500])).rowcount:
                continue
            th = db.get(Thesis, tid)
            paper = kind == "price" and _on_paper(th)
            # One fired trigger disarms the thesis's other triggers. One on paper only the other prices: nobody has looked at the idea again, and the news it waits for, often the reason why the price moved, must still reach Opus.
            for other in db.scalars(select(ArmedOrder).where(ArmedOrder.thesis_id == tid, ArmedOrder.status == "armed", *([ArmedOrder.kind == "price"] if paper else []))):
                other.status = "cancelled"
            log_decision(db, "armed_fired", tid, ticker=tk, trigger_kind=kind, note=note)
            if kind == "price":
                th.meta = {"opened_as": [th.tier, th.direction]} | (th.meta or {}) | {"armed_fired": note}      # the ninth test counts what Opus said, whatever came of it
                if not paper:
                    th.tier, th.direction, th.status = tier, direction, "open"
            else:
                from .brain import clean, shorter
                item = Item(source="armed_trigger", source_tier=1, external_id=f"armed-{oid}", title=f"Armed trigger fired: {tk}", url=news[2],
                            text=f"ARMED TRIGGER on watch thesis #{tid} fired. Trigger: {desc.rstrip('.')}. What happened: {note}\nTHE NEWS ITSELF: {clean(news[3])[:2500]}\n"
                                 f"Earlier thesis: {th.driver}\n{shorter((th.evidence or [{}])[0].get('note') or '', 5000)}",
                            published_at=news[4], triaged=True)          # when the news came out, not when we saw it: the fact sheet said "no full session since, so not priced in" about news of the day before
                db.add(item)
                db.flush()
                # Opus gets it from the fast lane, within three minutes: a research here kept the prices of all the other ideas waiting until it was done.
                db.add(Lead(item_id=item.id, tickers=[tk], theme=f"Trigger fired: {desc}", signal_kind="emergency",
                            priority=1.0, urgency="now", summary=note))
        from .telegram import send_later        # with Telegram down the trade must still be made
        send_later(f"TRIGGER FIRED {tk} {direction} ({kind}{', only on paper' if paper else ''}): {desc}\n{note}", topic="Alerts")
        try:
            ledger.add_lead(tk, direction, ledger._today(), f"armed trigger fired: {desc}"[:240], source="opus_armed",
                            ref=ledger.last_close(tk)[1], thesis_id=tid)
        except Exception:
            log.exception("could not record armed fire")
        if kind == "price" and not paper:
            execution.propose(tid)
        events.append(f"{tk}: {note}")
    return events
