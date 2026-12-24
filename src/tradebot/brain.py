"""Triage (Haiku, cheap, every item) -> Lead -> Research (Opus, web tools) -> Thesis.
A thesis is one driver plus the interrogation: every check gets a verdict, so post-mortems can say
exactly which check failed."""
from __future__ import annotations

import datetime as dt
import json
import logging
from typing import Literal

from pydantic import BaseModel, Field

from .config import get_settings
from .db import Item, Lead, Thesis, kv_get, kv_set, log_decision, select, session, utcnow
from .knowledge import profile_context, append_lesson
from .llm import claude

log = logging.getLogger(__name__)

TRIAGE_SYSTEM = """You triage raw items for a research-driven trading desk. The edge is noticing real-world
drivers before they are priced in, especially from niche communities and first-party data.

For each item decide:
- kind: witness (first-hand observation, original media, concrete specifics), analysis (interpretation of
  public info), recap_or_promo (rehash, course-selling, engagement bait), rumour (second-hand, no specifics),
  official (company/government/regulator), data (a metric reading).
- driver: one sentence naming the real-world thing and its mechanism (what is happening, who it touches), if any.
  Empty if there is none. Think things-first: a shortage, outbreak, viral product, collapse, ruling or data spike
  matters even if you cannot name a ticker.
- tickers: listed securities plausibly affected at first or second order (suppliers, buyers, competitors,
  substitutes, landlords, lenders), any exchange (e.g. MYR.AX, TBLD.L). May be empty.
- novelty 0-1: how unlikely it is that the market already knows. Mainstream wire coverage = low.
- materiality 0-1: size of the effect relative to the affected company's business.
- urgency: now (breaking, confirmed, tradable today), soon, slow.
- direction: up or down for the first ticker if the driver clearly implies one, else unclear.
Be harsh. Most items are noise; noise gets materiality near 0. Never invent tickers. Prefer drivers measurable in first-hand data."""


class TriageOut(BaseModel):
    kind: Literal["witness", "analysis", "recap_or_promo", "rumour", "official", "data"]
    tickers: list[str]
    driver: str
    novelty: float = Field(ge=0, le=1)
    materiality: float = Field(ge=0, le=1)
    urgency: Literal["now", "soon", "slow"]
    reason: str
    direction: Literal["up", "down", "unclear"] = "unclear"


TIER_WEIGHT = {1: 1.0, 2: 0.8, 3: 0.7, 4: 0.45}
KIND_WEIGHT = {"official": 1.0, "data": 1.0, "witness": 0.9, "analysis": 0.6, "rumour": 0.35, "recap_or_promo": 0.0}


def triage_pending(limit: int = 200) -> int:
    s = get_settings()
    with session() as db:
        items = db.scalars(select(Item).where(Item.triaged.is_(False)).order_by(Item.observed_at).limit(limit)).all()
    made = 0
    discards: list[tuple] = []
    for it in items:
        body = f"SOURCE: {it.source} (tier {it.source_tier})\nTITLE: {it.title}\nMETA: {json.dumps(it.meta)[:500]}\n\n{it.text[:6000 if it.source.startswith('sec/') else 3000]}"
        try:
            t = claude().parse("triage", s.triage_model, TRIAGE_SYSTEM, body, TriageOut, max_tokens=2000)
        except Exception as e:
            log.warning("triage failed on item %s: %s", it.id, e)
            continue
        priority = t.novelty * t.materiality * TIER_WEIGHT.get(it.source_tier, 0.4) * KIND_WEIGHT[t.kind]
        with session() as db:
            row = db.get(Item, it.id)
            row.triaged, row.triage = True, t.model_dump()
            # Ticker-less drivers are kept too: the collator and the research sessions trace the links.
            if t.driver and priority >= (0.12 if t.tickers else 0.2):
                db.add(Lead(item_id=it.id, tickers=t.tickers, theme=t.driver, signal_kind=t.kind,
                            priority=priority, urgency=t.urgency, summary=t.reason))
                made += 1
            elif t.driver and t.tickers and priority >= 0.05:
                discards.append((t.tickers[0], t.direction, priority, t.driver, t.reason))
    _track_discards(discards)
    return made


def _track_discards(discards: list[tuple], per_day: int = 30) -> None:
    """Paper-track the best of what Haiku threw away (a driver and a ticker, but below the bar), capped per day."""
    from . import ledger
    from .db import kv_get, kv_set
    key = f"haiku_discards:{utcnow():%Y-%m-%d}"
    with session() as db:
        used = int(kv_get(db, key, "0"))
    for tk, d, pr, driver, reason in sorted(discards, key=lambda x: -x[2])[: max(per_day - used, 0)]:
        implied = {"up": "long", "down": "short"}.get(d)
        if ledger.reject(tk.upper(), implied, "haiku", f"priority {pr:.2f} below bar: {reason}", driver):
            used += 1
    with session() as db:
        kv_set(db, key, str(used))


RESEARCH_SYSTEM = """You are the research lead of a small, disciplined trading desk that takes LOTS of trades on drivers
acting NOW. The model trade: a real-world driver is visibly happening (a game exploding, an outbreak spreading, a
shortage biting), the market has not fully priced it, and the stock reprices over days to a few weeks. Buy as it
starts, ride it while it holds, sell when it fades. A thesis only counts if the driver is already observable today
and the repricing is underway or likely within about six weeks; put that in horizon_days. Ideas that need a future
event months away (next quarter's launch, a 2027 product) are not theses here: opportunity cost is the enemy. You are given a lead: a possible
real-world driver for a security. Your job is to find out whether ONE clear driver exists and whether it will
go through to the price, and to say so honestly. Most leads die here; that is correct.

Method:
1. State the driver as a mechanism: what is happening, the channel into the company's reported numbers or
   valuation, rough size relative to the business, and timeline. If you cannot, there is no thesis.
2. Corroborate. Search primary sources first (company, filings, government, raw data), then established
   reporting, then independent first-hand witnesses. Reposts of one original are one source.
3. Interrogate the driver against the company's current situation. Answer every check with a verdict:
   - real_and_size: is it real, and is it big enough to matter for this company?
   - noticed: has the market already got it? (coverage, price move since it began, options, analyst notes). If the driver
     is public data (player counts, app ranks, prices) and the stock already re-rated on it, the confirming announcement
     is usually sell-the-news: compare the price with broker targets and the move since the data first showed.
   - transmission: does it actually reach the reported numbers/price, and when?
   - reversal: will it fade or reverse before the catalyst?
   - override: is a bigger force acting on this company that swamps it?
   - reaction: when the market does see it, how will it interpret it? For binary events (FDA, court, licence) weigh the
     record (advisory votes, prior rejections, rescue changes to the filing): they are rarely coin flips. A stock drifting
     lower into a dated catalyst whose leading data is strong is a setup, not a reason to stay away.
4. Name the catalyst that forces repricing, and the kill criteria that would prove you wrong.
5. List what the desk should keep watching for this driver (monitor): news search queries and specific URLs
   (status pages, trackers, regulator pages) whose changes would confirm or kill it.
6. If the verdict is watch (not yet, but could be), arm it: give up to 3 concrete triggers that would turn it into a
   trade, each checkable by a machine. Price triggers: a close above/below a level (in the stock's own currency) with
   the direction to trade. Event triggers: 2-4 keywords that would all appear in the headline of the news that fires it
   (e.g. "CoreWeave", "loan", "pulled"), with the direction. A price trigger trades automatically at small size; an
   event trigger sends the idea straight back to you for a fast check. Do not arm ideas you would never trade.

Rules from the desk's look-back at 409 past ideas (each one was checked against the cases where it would have hurt):
- Open the filing and its press-release exhibit before judging it. Never reject as "no terms", "unknown" or "unverified" without
  naming the document you opened and quoting its key number.
- "Priced in" is a claim about numbers: the last close before the news and the price now (fact sheet), after-hours included,
  against what the driver is worth. It is never a reason when no full session has closed since the news.
- List every dated event in the next six weeks for the company, its partner and its biggest holder. A date is not a direction,
  and no date is not a rejection.
- If a drug company or its partner has a trial result or a regulator's decision due while we would hold, do not trade older news
  on it. Trade only the event itself, sized for a 50% gap.
- Share issues, conversions, share-paid deals: divide new and issuable shares by shares outstanding (fact sheet). Over 50% and not
  yet all delivered, never reject the short as priced in; only borrow cost, volume or squeeze risk can stop it.
- Before a short on funding stress, list cash, undrawn credit and money just raised against debt due, spending and deal payments.
  Covered: drop the short. Not covered: expect a share sale and avoid longs.
- A short based on another company's trouble needs the affected share of THIS company's sales or profit from a filing. Under 10%
  or unknown: drop it and look at the most exposed company.
- Takeovers: confirm the bid is live, then today's offer value, the gain to it, the fall to the pre-bid price and the next decision
  date. Skip if the gain does not justify the fall.
- If this desk already ruled on the name (fact sheet), say what is new since then.

What years of US prices say about the next five sessions, against similar stocks. Start from these and say why this case differs:
- A stock that stood still while its closest relatives rose 5%+ in a week does not catch up (21,800 cases since 2021: 0.0%), and one that held up while they
  fell does not follow them down. "It has not moved yet" is no edge in an obvious link. Name what the market has not seen or has misread.
- After a results day, up or down, small or big: no further drift that held up. The first reaction is not a reason by itself.
- Buying after a big run loses: -3% after +25% in a day, -4% after +50% in five days, -12% after a double. So does buying after a trading halt for
  moving too fast, up or down (-9 to -11%), after a reverse split (-5 to -10%) or, in stocks that swing 6%+ a day, after a filing to issue new shares (-3 to -6%) or a resale
  prospectus (-3%). A notice that it breaks a listing rule: -3 to -4%.
- Insiders buying on the open market and forward splits: nothing that held up on their own.

MANDATORY DILIGENCE before any tier above watch. Do these from primary sources, not headlines, and
fill every diligence field. If you cannot verify one, say "unverified" and the thesis caps at small.
- filings: every filing since the last results (8-K, 10-Q, 13D/13G, Form 4, proxy). Who is buying, who is
  agitating, what changed.
- earnings quality: was the last profit or beat real, or from one-offs (accounting releases, gains)?
- product scope: exactly what the product is cleared/approved/licensed for, and where it can be sold
  (label limits, which regulators, which markets).
- buyer channel: who actually pays, and are they allowed to buy it (procurement lists, tenders,
  contracts databases). A real driver with no buyer is not revenue.
- materiality: the driver's plausible revenue against the company's revenue and market value, in numbers.
- competition: who else can serve the same demand right now.
- consensus and guidance: what is already expected, and whether guidance was set before the driver.

Use the security profile and situation provided; they hold what the desk has learned. Write a concise
research note, then end with this block. Fill in every line with your honest estimate even when the verdict is watch or
no thesis: a missing or zero number is scored as a zero and the idea is lost.
VERDICT
- has_thesis: yes or no
- ticker, security type, direction (long or short; your best lean if there is no thesis)
- probability: chance the driver goes through to the price, 0 to 1
- expected_move_pct: size of the move if it does, in percent
- horizon_days: calendar days until most of that move should be done
- next 5 sessions: long or short against the market, calibrated probability (0.5 = no view), move in percent if right
- checks: real_and_size, noticed, transmission, reversal, override, reaction, each pass, concern or fail with the reason
- catalysts, kill criteria, triggers, monitor, and the diligence items you could not verify"""


class Check(BaseModel):
    name: Literal["real_and_size", "noticed", "transmission", "reversal", "override", "reaction"]
    verdict: Literal["pass", "concern", "fail"]
    reasoning: str


class Diligence(BaseModel):
    filings_reviewed: str = Field(description="filings since last results and what they show")
    earnings_quality: str
    product_scope: str = Field(description="exact label/clearance/licence limits and markets")
    buyer_channel: str = Field(description="who pays and whether they can buy it; evidence")
    materiality: str = Field(description="driver revenue vs company revenue and market cap, in numbers")
    competition: str
    consensus_and_guidance: str
    unverified: list[str] = Field(description="diligence items that could not be verified")


class Trigger(BaseModel):
    kind: Literal["price", "event"]
    direction: Literal["long", "short"]
    op: Literal["close_above", "close_below", "none"] = "none"
    level: float | None = None
    keywords: list[str] = Field(default_factory=list)
    description: str
    expires_days: int = 30


class ThesisOut(BaseModel):
    has_thesis: bool
    ticker: str
    security_type: str = Field(description="e.g. consumer-gaming, energy-commodity, biotech-binary")
    driver: str
    mechanism: str
    direction: Literal["long", "short"]
    probability: float = Field(ge=0, le=1, description="probability the driver goes through to price")
    expected_move_pct: float = Field(description="expected move if it goes through, positive number")
    horizon_days: int
    direction_5d: Literal["long", "short", "not stated"] = "not stated"
    p_beat_5d: float = Field(default=0.5, ge=0, le=1, description="probability of beating the market over the next 5 sessions in direction_5d")
    exp_move_5d_pct: float = 0
    checks: list[Check]
    catalysts: list[str]
    kill_criteria: list[str]
    hedge_idea: str
    monitor: list[str] = Field(default_factory=list, description="news search queries or URLs to keep watching for this driver")
    triggers: list[Trigger] = Field(default_factory=list, description="armed triggers for a watch verdict (see the note's section 6)")
    diligence: Diligence
    situation_updates: list[str] = Field(description="new forces acting on the company to add to its situation doc")
    summary: str


class Numbers(BaseModel):
    direction: Literal["long", "short"]
    probability: float = Field(gt=0, lt=1, description="chance the driver goes through to the price")
    expected_move_pct: float = Field(gt=0, description="size of the move in percent if it does")
    horizon_days: int = Field(ge=1)


def fill_numbers(out: ThesisOut, note: str) -> ThesisOut:
    """A note without a probability or a move used to be stored as zero, which can never become a trade (81 of the first
    95 theses). The researcher is asked again, for the numbers only."""
    if not out.has_thesis or (out.probability > 0 and out.expected_move_pct > 0 and out.horizon_days > 0):
        return out
    try:
        n = claude().parse("thesis_numbers", get_settings().research_model,
                           "You wrote this research note but left out the numbers. Give your honest estimate of each from the "
                           "note's own evidence. A weak idea gets a low probability, not a zero.", note[-16000:], Numbers, max_tokens=1500)
    except Exception:
        log.exception("no numbers for %s", out.ticker)
        return out
    return out.model_copy(update=n.model_dump())


def tier_for(t: ThesisOut) -> str:
    """Conviction tier. Big requires every check to pass: independent confirmation, not crowded.
    Short-term desk: anything expected to take longer than max_hold_trading_days is watch only."""
    if not t.has_thesis:
        return "none"
    from .config import load_yaml as _ly
    max_days = _ly("strategy.yaml").get("max_hold_trading_days", 10)
    if t.horizon_days > max_days * 7 / 5:
        return "watch"
    verdicts = {c.name: c.verdict for c in t.checks}
    if "fail" in verdicts.values():
        return "watch"
    capped = bool(t.diligence.unverified)  # any unverified diligence item caps conviction at small
    ev = t.probability * t.expected_move_pct - (1 - t.probability) * t.expected_move_pct * 0.5
    concerns = sum(v == "concern" for v in verdicts.values())
    if not capped and ev >= 12 and concerns == 0 and len(verdicts) == 6:
        return "big"
    if not capped and ev >= 6 and concerns <= 1:
        return "standard"
    if ev >= 3:
        return "small"
    return "watch"


def diligence_budget_left() -> bool:
    import datetime as _dt
    from .db import Decision
    start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    with session() as db:
        n = len(db.scalars(select(Decision.id).where(Decision.kind == "diligence_run", Decision.ts >= start)).all())
    return n < get_settings().max_diligence_per_day


def _movers_context() -> str:
    from .ledger import movers_digest
    md = movers_digest()
    out = f"\n\nWHAT HAS REALLY MOVED STOCKS BEFORE (desk's movers bank; check for these early signs):\n{md}" if md else ""
    from pathlib import Path
    ext = Path(get_settings().knowledge_dir) / "external_factors.md"
    if ext.exists():
        out += ("\n\nEXTERNAL FACTORS THAT SWAMPED CORRECT THESES BEFORE (size and time entries with these in mind):\n"
                + "\n".join(l for l in ext.read_text().splitlines() if l.startswith(("- What swamped", "- Look for")))[-2000:])
    return out


def _fact_sheet(ticker: str, item: Item) -> str:
    from . import facts
    try:
        return facts.sheet(ticker, item.published_at if item.source != "evaluator" else (item.meta or {}).get("news_at") and
                           dt.datetime.fromisoformat(item.meta["news_at"]))
    except Exception:
        log.exception("fact sheet failed for %s", ticker)
        return ""


MAX_TRIES = 4


def put_back(lead_id: int) -> None:
    """An idea whose research broke off (API error, restart) goes back in the queue, behind the ones not tried yet."""
    with session() as db:
        lead = db.get(Lead, lead_id)
        if lead is not None and lead.status == "researching":
            lead.notes = f"{lead.notes or ''} interrupted".strip()
            tries = lead.notes.count("interrupted")
            lead.status = "new" if tries < MAX_TRIES else "failed"
            log_decision(db, "research_interrupted", lead_id, tries=tries)


def recover() -> None:
    """After a restart: whatever was being researched when the bot stopped."""
    with session() as db:
        ids = list(db.scalars(select(Lead.id).where(Lead.status == "researching")))
    for lid in ids:
        put_back(lid)


def research_lead(lead_id: int, fast: bool = False) -> int | None:
    try:
        return _research_lead(lead_id, fast)
    except Exception:
        put_back(lead_id)
        raise


def _extract(note: str) -> ThesisOut:
    """The note cost Opus most of a dollar; a broken answer from the cheap model must not throw it away."""
    for last in (False, False, True):
        try:
            return claude().parse(
                "thesis_extract", get_settings().triage_model,
                "Extract the research note's conclusion into the schema exactly as the note states it. Do not add judgement.",
                note, ThesisOut, max_tokens=6000)
        except Exception:
            if last:
                raise
            log.warning("could not read the research note, trying again", exc_info=True)
    raise AssertionError


def _research_lead(lead_id: int, fast: bool = False) -> int | None:
    s = get_settings()
    saved = f"research_note_{lead_id}"
    with session() as db:
        lead = db.get(Lead, lead_id)
        item = db.get(Item, lead.item_id)
        lead.status = "researching"
        note = kv_get(db, saved, "")
    ticker = lead.tickers[0]
    from . import market
    px = []
    for tk in lead.tickers[:4]:
        try:
            snap = market.snapshot(tk)
            if item.published_at:
                snap["move_since_item_pct"] = market.move_since(tk, item.published_at)
            px.append(snap)
        except Exception:
            px.append({"symbol": tk, "error": "no price data"})
    user = (f"LEAD (priority {lead.priority:.2f}, {lead.signal_kind}, urgency {lead.urgency}):\n{lead.theme}\n\n"
            f"ORIGINAL ITEM [{item.source}, tier {item.source_tier}] {item.title}\n{item.url}\n{item.text[:8000]}\n\n"
            f"CANDIDATE TICKERS: {', '.join(lead.tickers)}\n"
            f"PRICE ACTION (use for the 'noticed' check; a big move since the item means the market may have it):\n"
            f"{json.dumps(px, default=str)}\n\n{_fact_sheet(ticker, item)}\n\n{profile_context(ticker)}{_movers_context()}")
    if not note:                # written by an earlier try that broke off afterwards
        note = claude().research("research_fast" if fast else "research", s.research_model, RESEARCH_SYSTEM, user,
                                 effort="medium" if fast else s.research_effort, max_searches=8 if fast else 15)
        with session() as db:
            kv_set(db, saved, note)
    out = fill_numbers(_extract(note), note)
    tier = tier_for(out)
    dil = None
    if fast and tier in ("small", "standard", "big"):
        brief = (f"TICKER {out.ticker}, {out.direction}. BREAKING DRIVER: {out.driver}\nMECHANISM: {out.mechanism}\n"
                 f"FIRST-PASS NOTE:\n{note[:8000]}")
        try:
            from . import diligence
            dil = diligence.run(brief, fast=True)
            tier = min(dil["final_tier"], "small", key=["watch", "small", "standard", "big"].index)  # fast lane enters small
            v = dil["verdict"]
            out.probability, out.expected_move_pct, out.horizon_days = v["probability"], v["expected_move_pct"], v["horizon_days"]
        except Exception:
            log.exception("fast diligence failed for lead %s", lead_id)
            tier = "watch"
    elif tier in ("small", "standard", "big") and diligence_budget_left():
        brief = (f"TICKER {out.ticker} ({out.security_type}), {out.direction}.\nDRIVER: {out.driver}\n"
                 f"MECHANISM: {out.mechanism}\nCATALYSTS: {'; '.join(out.catalysts)}\n"
                 f"FIRST-PASS NOTE:\n{note[:12000]}")
        try:
            from . import diligence
            dil = diligence.run(brief)
            tier = dil["final_tier"]
            v = dil["verdict"]
            out.probability, out.expected_move_pct, out.horizon_days = v["probability"], v["expected_move_pct"], v["horizon_days"]
        except Exception:
            log.exception("diligence failed for lead %s; capping at small", lead_id)
            tier = "small" if tier != "watch" else tier
    with session() as db:
        lead = db.get(Lead, lead_id)
        lead.resolved_at = utcnow()
        lead.notes = note
        kv_set(db, saved, "")
        if tier == "none":
            lead.status = "dismissed"
            log_decision(db, "lead_dismissed", lead_id, reason=out.summary)
            dismissed = True
        else:
            dismissed = False
    if dismissed:
        from . import ledger
        ledger.reject((out.ticker or ticker).upper(), out.direction, "opus", out.summary, out.driver or lead.theme, lead_id=lead_id)
        return None
    with session() as db:
        lead = db.get(Lead, lead_id)
        th = Thesis(lead_id=lead_id, ticker=clean_ticker(out.ticker, lead.tickers), security_type=out.security_type,
                    driver=out.driver, mechanism=out.mechanism, direction=out.direction,
                    probability=out.probability, expected_move_pct=out.expected_move_pct,
                    horizon_days=out.horizon_days, tier=tier, checks=[c.model_dump() for c in out.checks],
                    catalysts=out.catalysts, kill_criteria=out.kill_criteria, summary=out.summary,
                    situation_snapshot=profile_context(out.ticker), evidence=[{"item": item.id, "note": note[:20000]}],
                    meta={"hedge_idea": out.hedge_idea, "call_5d": [out.direction_5d, out.p_beat_5d, out.exp_move_5d_pct], "diligence": out.diligence.model_dump(),
                          "diligence_run": dil, "fast": fast, "full_diligence_done": bool(dil) and not fast})
        db.add(th)
        lead.status = "thesis" if tier != "watch" else "watch"
        db.flush()
        log_decision(db, "thesis_opened", th.id, tier=tier, ticker=th.ticker, summary=out.summary,
                     cap_reasons=(dil or {}).get("cap_reasons"))
        if dil:
            log_decision(db, "diligence_run", th.id, ticker=th.ticker, final_tier=tier)
        tid = th.id
    try:                                    # bookkeeping: whatever goes wrong here must not cost the trade
        for u in out.situation_updates:
            append_lesson(out.ticker, out.security_type, "situation", u)
        from . import sources as reg
        for m in out.monitor[:5]:
            kind = "web_page" if m.startswith("http") else "news_query"
            reg.add(kind, m, ticker=out.ticker, reason=f"thesis {tid}: {out.driver[:120]}", added_by="research")
    except Exception:
        log.exception("notes on thesis %s could not be filed", tid)
    try:
        if tier == "watch" and out.triggers:
            from . import armed
            armed.arm(tid, out.triggers)
    except Exception:
        log.exception("triggers of thesis %s could not be armed", tid)
    from . import recorder
    recorder.on_thesis(tid)
    return tid


def recheck_watch(days: int = 5, limit: int = 2) -> int:
    """Watch-tier theses don't just sit there: after `days` they go back to Opus as a fresh lead with the old note, so a
    trigger that fired (a report, a data release, a price move) turns into a trade or a closed idea."""
    cutoff = utcnow() - dt.timedelta(days=days)
    made = 0
    with session() as db:
        rows = db.scalars(select(Thesis).where(Thesis.tier == "watch", Thesis.status == "open", Thesis.opened_at < cutoff)
                          .order_by(Thesis.opened_at)).all()
        for th in rows:
            if made >= limit:
                break
            if (th.meta or {}).get("rechecked"):
                continue
            note = (th.evidence or [{}])[0].get("note", "")[:6000]
            item = Item(source="watch_recheck", source_tier=2, external_id=f"recheck-{th.id}", title=f"Re-check watch: {th.ticker}",
                        text=f"WATCH THESIS #{th.id} from {th.opened_at:%Y-%m-%d}, re-check whether its trigger fired.\n"
                             f"DRIVER: {th.driver}\nCATALYSTS: {'; '.join(th.catalysts or [])}\n"
                             f"KILL: {'; '.join(th.kill_criteria or [])}\nEARLIER NOTE:\n{note}",
                        published_at=th.opened_at, triaged=True)
            db.add(item)
            db.flush()
            db.add(Lead(item_id=item.id, tickers=[th.ticker], theme=f"Re-check: {th.driver}", signal_kind="evaluated",
                        priority=0.55, urgency="soon", summary="watch re-check"))
            th.meta = (th.meta or {}) | {"rechecked": utcnow().isoformat()}
            th.status = "closed"   # the re-check produces a new thesis if it is still alive
            made += 1
    return made


def clean_ticker(raw: str, fallback: list[str] | None = None) -> str:
    """'CRWV (PRIMARY), NBIS (SECONDARY)' -> 'CRWV'; a name with no symbol falls back to the lead's first ticker."""
    import re
    for tok in re.split(r"[\s,;/()]+", (raw or "").upper()):
        if re.fullmatch(r"[A-Z0-9]{1,6}([.][A-Z]{1,2})?|[A-Z]{2,5}-USD", tok) and tok not in {"PRIMARY", "SECONDARY", "TICKER", "NOT", "STATED", "NOTE", "IN"}:
            return tok
    return (fallback or ["UNKNOWN"])[0].upper()


def untradable(ticker: str) -> str | None:
    """Why a ticker should not get Opus research: researched very recently, or too small/illiquid to trade."""
    from .config import load_yaml as _ly
    from . import market
    cfg = _ly("strategy.yaml").get("research_filter", {})
    from . import facts
    seen = facts.last_look(ticker, utcnow() - dt.timedelta(days=cfg.get("dedupe_days", 5)))
    # A filing that arrived after our last look reopens the name; the same story on the same facts does not.
    if seen and not facts.new_since(ticker, seen):
        return f"already researched within {cfg.get('dedupe_days', 5)} days and nothing filed since"
    try:
        b = market.bars(ticker, "3mo")
    except Exception:
        return "no price data"
    if len(b) < 15:
        return "no price data"
    if b[-1]["c"] < cfg.get("min_price", 1.0):
        return f"price {b[-1]['c']:.2f} below floor"
    try:
        from .simbroker import fx_to_usd
        k = fx_to_usd(ticker)
    except Exception:
        k = 1.0
    dv = sum(x["c"] * x["v"] for x in b[-20:]) / 20 * k
    if dv < cfg.get("min_dollar_volume_usd", 2_000_000):
        return f"illiquid: ~${dv / 1e6:.1f}M traded a day"
    return None


QUEUE_HOURS = 48          # an idea nobody got to in two days is no longer about something happening now
DAY_COSTS = 0.1           # and until then a day of waiting costs it one step of the evaluator's priority


def expire_queue() -> int:
    """Shortlisted ideas that waited too long. They stay on the scoreboard: the evaluator's pick was recorded when it was made."""
    with session() as db:
        old = db.scalars(select(Lead).where(Lead.status == "new", Lead.signal_kind == "evaluated",
                                            Lead.created_at < utcnow() - dt.timedelta(hours=QUEUE_HOURS))).all()
        for r in old:
            r.status, r.resolved_at = "expired", utcnow()
        return len(old)


def research_top(n: int = 2) -> list[int]:
    """Opus deep dives on the evaluator's shortlist (best and freshest first), within the research budget and the daily cap."""
    from . import budget
    s = get_settings()
    day_start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    expire_queue()
    with session() as db:
        done_today = len(db.scalars(select(Lead.id).where(Lead.resolved_at >= day_start, Lead.signal_kind == "evaluated",
                                                          Lead.status.in_(["dismissed", "thesis", "watch"]))).all())
        room = min(n, s.max_research_per_day - done_today)
        if room <= 0:
            return []
        kinds = ["evaluated"] if s.job_on("evaluate") else None
        q = select(Lead).where(Lead.status == "new")
        if kinds:
            q = q.where(Lead.signal_kind.in_(kinds))
        now = utcnow()
        rows = sorted(db.scalars(q).all(), key=lambda r: ((r.notes or "").count("interrupted"),
                                                          DAY_COSTS * (now - r.created_at).total_seconds() / 86400 - r.priority))
        candidates = [(r.id, r.tickers[0].upper(), r.theme) for r in rows if r.tickers][:room * 5]
    ids = []
    for lid, tk, theme in candidates:
        if len(ids) >= room:
            break
        why = untradable(tk)
        if why:
            from . import ledger
            with session() as db:
                row = db.get(Lead, lid)
                row.status, row.notes, row.resolved_at = "filtered", why, utcnow()
            ledger.reject(tk, None, "filter", why, theme, lead_id=lid)
            continue
        ids.append(lid)
    done = []
    for lid in ids:
        if budget.left_now("research") <= 0:
            break
        try:
            tid = research_lead(lid)
            if tid:
                done.append(tid)
        except Exception as e:
            log.exception("research failed on lead %s: %s", lid, e)
            break                       # most likely the API: the others wait for the next cycle
    return done


def fast_lane() -> list[int]:
    """Emergency lane. Haiku flags that look urgent get a quick Sonnet check ("is this a genuine, tradable, not-yet-priced
    emergency?"); only confirmed emergencies go straight to Opus (fast research + 3-agent diligence, small size), without
    waiting for the 30-minute cycle. Has its own daily cap; tradability filter first, so no Sonnet or Opus spend on junk."""
    from .config import load_yaml as _ly
    from .db import Decision
    from . import budget, evaluate
    cfg = _ly("strategy.yaml").get("fast_lane", {})
    if not cfg.get("enabled", True):
        return []
    start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    with session() as db:
        used = len(db.scalars(select(Decision.id).where(Decision.kind == "fast_lane", Decision.ts >= start)).all())
        room = cfg.get("max_per_day", 4) - used
        if room <= 0:
            return []
        rows = db.scalars(select(Lead).where(Lead.status == "new", Lead.signal_kind != "evaluated",
                                             Lead.urgency.in_(cfg.get("urgency", ["now"])),
                                             Lead.priority >= cfg.get("min_priority", 0.25),
                                             Lead.created_at >= utcnow() - dt.timedelta(hours=2))
                          .order_by(Lead.priority.desc()).limit(20)).all()
        fresh = [(r.id, r.tickers[0].upper()) for r in rows if r.tickers and "emergency_checked" not in (r.notes or "")]
        for r in rows:
            r.notes = ((r.notes or "") + " emergency_checked").strip()
    fresh = [(lid, tk) for lid, tk in fresh if not untradable(tk)]
    if not fresh or budget.left("evaluate") <= 0:
        return []
    emergencies = evaluate.emergency_check([lid for lid, _ in fresh])
    done = []
    for lid in emergencies[:room]:
        if budget.left("research") <= 0:
            break
        with session() as db:
            log_decision(db, "fast_lane", lid)
        try:
            tid = research_lead(lid, fast=True)
            if tid:
                done.append(tid)
        except Exception:
            log.exception("fast lane failed on lead %s", lid)
    return done


def followup_diligence() -> int:
    """Open fast-lane theses get the full 8-specialist review afterwards. If it caps them at watch, the thesis is
    killed and manage_exits sells. If it confirms standard or big, the tier is raised for any add-on proposal."""
    from . import diligence
    n = 0
    with session() as db:
        rows = [t for t in db.scalars(select(Thesis).where(Thesis.status == "open")).all()
                if (t.meta or {}).get("fast") and not (t.meta or {}).get("full_diligence_done")
                and t.tier in ("small", "standard", "big")]   # a watch idea has no trade to review
    for th in rows:
        if not diligence_budget_left():
            break
        brief = f"TICKER {th.ticker} ({th.security_type}), {th.direction}.\nDRIVER: {th.driver}\nMECHANISM: {th.mechanism}"
        try:
            dil = diligence.run(brief)
        except Exception:
            log.exception("followup diligence failed %s", th.ticker)
            continue
        with session() as db:
            t = db.get(Thesis, th.id)
            t.meta = (t.meta or {}) | {"full_diligence_done": True, "followup_diligence": dil}
            if dil["final_tier"] == "watch":
                t.status, t.closed_at = "killed", utcnow()
                log_decision(db, "thesis_killed", t.id, reason="full diligence capped at watch", caps=dil["cap_reasons"])
            else:
                t.tier = dil["final_tier"]
            log_decision(db, "diligence_run", t.id, ticker=t.ticker, final_tier=dil["final_tier"], followup=True)
        n += 1
    return n
