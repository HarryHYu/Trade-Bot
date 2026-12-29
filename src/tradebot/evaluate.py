"""Sonnet evaluator: the step between the cheap swarm and Opus. Reads what Haiku triage flagged and what the explorers
dug up, and shortlists the few candidates worth an Opus deep dive. It does not make trade calls; it decides where the
expensive attention goes, with an angle for each. Shortlisted candidates become Leads (signal_kind 'evaluated') that
research_top hands to Opus."""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from . import budget
from .config import get_settings
from .db import Card, Item, Lead, Mission, Thesis, kv_get, kv_set, log_decision, select, session, utcnow
from .explore import watch_list
from .llm import claude

log = logging.getLogger(__name__)

EVALUATE_SYSTEM = """You are the desk's evaluator. Below are raw flags from a cheap scanning model and dossiers from
research explorers. Pick the few candidates that deserve a senior analyst's deep dive today, and say how to attack each.

What earns a slot (the desk's rules, learned from losses):
- An "act now" driver: visible today, the repricing underway or likely within about six weeks. Nothing that needs an
  event months away.
- Measurable in first-hand data (player counts, prices, orders, filings, contract awards, official statistics), not a
  "might". A story without data is a watch, not a candidate.
- A clear buyer/transmission: who pays whom, and is it material relative to the company's size?
- Not already priced: each flag carries the last close before the news, the price now and the full sessions since, looked up by
  code. Reject as "priced in" only by quoting those numbers, and never when no full session has traded since the news.
- New and about this company: pass if the story was first published more than a week ago and nothing has been filed since, or if
  it is really about a different company and this one is not linked to it (see links below).
- Read the item text. "No terms", "size unknown" or "unverified" is not a reason to pass while there is a filing to open: give
  the analyst that question as the angle. (Except for links to a supplier, customer, lender, landlord or owner, below: those need the number first.)
- Dated events: ask what is due in the next six weeks for the company, its partner and its biggest holder. A date is not a
  direction, and having no date is not a reason to pass.
- Drug companies: if a trial result or a regulator's decision is due while we would hold, older news on it is not a trade.
- A link to another company's event as its supplier, customer, lender, landlord or owner is welcome when the flag or the dossier gives its size: the
  affected share of this company's own sales, loans or profit. Put that number in the driver. Under a tenth: pass, with the number. Not given: do not throw it
  away, pass it on as size_missing; the desk looks the number up and two readers judge it. Such links came true before the price had them in only 1 of 23 cases. A rival of the company in the news needs no such share: name the product or market where the two
  compete.
- Takeovers: the gain left to today's offer value against the fall to the price before the bid. Skip if it does not pay.
- "Its peers moved and it has not" is no reason: in 21,500 cases since 2021 such stocks did not catch up.
- Shorts are allowed and often better in a falling market.
Skip anything the desk already holds or researched in the last week (listed below) unless something material changed: a new
filing, an official decision or a dated event since the last verdict is a material change; the same story again is not.
Be selective: zero candidates is fine. Never invent tickers, numbers or URLs.

You rank; you do not bury. Every notable idea you do not pick is listed under passed_on with what stops it and a FACT somebody else can check: a number, a date, a
name. "Seems priced in" or "no clear edge" is no fact. What you would like but have no room for is no_room. What is strange and what you cannot place is no_room as
well, never left out because it is strange. Both get a card and are read by others."""


class Candidate(BaseModel):
    tickers: list[str] = Field(description="listed securities, best first, Yahoo symbols (e.g. MYR.AX, TBLD.L)")
    direction_lean: Literal["long", "short", "unclear"]
    driver: str
    why_now: str
    angle: str = Field(description="how the analyst should attack it: what to verify first, what would kill it")
    measurable_by: str = Field(description="the first-hand data series or document that tracks the driver")
    should_happen: str = Field(default="", description="what must be SEEN if this is right, so that somebody can check it later: who does what, with a number, by which date (year-month-day), in which filing, report or statistic. "
                             "A price move is not it, and neither is news that is already out")
    sources: list[str]
    urgency: Literal["now", "soon", "slow"]
    priority: int = Field(ge=1, le=5)
    from_leads: list[int] = Field(default_factory=list)
    from_missions: list[int] = Field(default_factory=list)


class Passed(BaseModel):
    ticker: str = Field(description="Yahoo symbol, or empty if there is no listed security")
    lean: Literal["long", "short", "unclear"] = Field(description="the direction the idea implied")
    idea: str
    kind: Literal["moved", "too_small", "old", "wrong_company", "covered", "not_true", "swamped", "odds", "untradable", "unproven", "handled", "size_missing", "no_room"] = Field(
        default="odds", description="what stops it: already moved by what it is worth; too small for this company; known for long; not this company or no link; insured, hedged or paid for; the fact is "
        "wrong; something bigger decides the price; real but the odds are poor; cannot be traded; nobody close to it confirms it; the desk holds it or has judged this very story in the last days; its size for the company is not given; good or strange but no room")
    reason: str = Field(description="the fact behind it, with a number, a date or a name")
    should_happen: str = Field(default="", description="what must be SEEN if this is right, so that somebody can check it later: who does what, with a number, by which date (year-month-day), in which filing, report or statistic. "
                             "A price move is not it, and neither is news that is already out; empty if nothing more would follow")
    from_lead: int = Field(default=0, description="the lead# it came from, 0 if from a dossier")
    from_mission: int = Field(default=0, description="the mission# of the dossier it came from, 0 if from a flag. One of the two is never 0")


class Shortlist(BaseModel):
    candidates: list[Candidate]
    passed_on: list[Passed] = Field(description="the notable ideas you rejected, each with the direction it implied and why")


def _should(said: str) -> dict[str, str]:
    """What can be checked later, kept with the idea as the cards do it. Of the 383 ideas judged until December 2026 none had it, and nobody could say of 252 what should happen."""
    from .cards import last_day
    return {"should": said.strip()[:300], "by": str(last_day(said) or "")} if len(said.strip()) >= 20 else {}


def _from_dossier(d: dict, x: Passed) -> dict[str, str]:
    """What the scout wrote down about this very thing. Of 61 such finds of 26 to 28 December 2026 42 came without source, day, tie and size, although every finding in a dossier has a field for its source and its day."""
    from .cards import date_in, words
    want = words(x.idea)
    near = sorted((f for f in d.get("findings") or [] if len(want & words(f.get("fact", ""))) >= 2), key=lambda f: -len(want & words(f.get("fact", ""))))
    itself = lambda a: bool(x.ticker) and re.search(rf"(?<![A-Z0-9]){re.escape(x.ticker.split('.')[0].upper())}(?![A-Z0-9])", a.partition(":")[0].upper()) is not None
    touched = sorted((a for a in d.get("affected") or [] if itself(a) or want & words(a.partition(":")[0])), key=lambda a: not itself(a))         # the line about Boeing is no way to Spirit's money
    if not near:
        return {"link": touched[0]} if touched else {}
    day = date_in(near[0].get("date", ""))
    return {"what": f"{x.idea}. {near[0]['fact']}"[:900], "source": near[0].get("source", ""), "seen": str(day or "")} | ({"link": touched[0]} if touched else {})


QUEUED = ("evaluated", "emergency")         # already chosen, waiting for Opus


_FIRST_HAND = ("sec/", "notices/")
_NOTICE = re.compile(r"Hong Kong Exchanges and Clearing Limited.{0,700}?upon the whole or any part of the contents of this [^.]{0,40}\.")


def _said(i: Item, n: int = 1200, short: int = 400) -> str:
    """The first words of an item, without tags, without the address a news search puts around its headline and without the paragraph every paper in Hong Kong begins with; empty if it is only the headline again."""
    clean = lambda t, n: _NOTICE.sub("", " ".join(re.sub(r"</?(?:[A-Za-z!][^>]*>?|$)|&#?\w+;", " ", t[:4000]).split())).replace("  ", " ")[:n]
    release, itself, report = (i.text or "").partition("THE REPORT ITSELF: ")
    body = f"{clean(release, 700)} {itself}{clean(report, 500)}" if itself else clean(i.text or "", n if i.source.startswith(_FIRST_HAND) else short)
    return body if body[:60] != (i.title or "")[:60] else ""


def _published(i: Item) -> str:
    return f"published {i.published_at:%d %b %Y %H:%M}" if i.published_at else "publication date unknown"


def _context(since: dt.datetime) -> tuple[str, list[int]]:
    with session() as db:
        # Not only the flags since the last run: what did not fit under the limit then would never be seen.
        leads = db.execute(select(Lead, Item).join(Item, Item.id == Lead.item_id)
                           .where(Lead.created_at >= min(since, utcnow() - dt.timedelta(hours=48)), Lead.status == "new", Lead.signal_kind.not_in(QUEUED))
                           .order_by(Lead.priority.desc()).limit(80)).all()
        missions = db.scalars(select(Mission).where(Mission.status == "done", Mission.finished_at >= since, Mission.kind.not_in(("lookup", "lookback")))
                              .order_by(Mission.id.desc()).limit(40)).all()
        recent = db.scalars(select(Thesis).where(Thesis.opened_at >= utcnow() - dt.timedelta(days=7))).all()
        waiting = db.scalars(select(Lead).where(Lead.status == "new", Lead.signal_kind.in_(QUEUED)).order_by(Lead.created_at.desc()).limit(40)).all()
        passed_on = db.scalars(select(Lead).where(Lead.status == "expired", Lead.signal_kind.in_(QUEUED), Lead.resolved_at >= utcnow() - dt.timedelta(days=5))).all()
        dismissed = db.scalars(select(Lead).where(Lead.status.in_(["dismissed", "filtered"]),
                                                  Lead.resolved_at >= utcnow() - dt.timedelta(days=7))
                               .order_by(Lead.resolved_at)).all()
    from . import facts
    try:
        px = facts.brief([(l.tickers[0].upper(), i.published_at) for l, i in leads if l.tickers])
    except Exception:
        log.exception("facts for the shortlist failed")
        px = {}
    parts = [f"NOW: {utcnow():%d %b %Y %H:%M} UTC\n\nRAW FLAGS (Haiku triage):"]
    for l, i in leads:
        parts.append(f"- lead#{l.id} [{l.urgency} p={l.priority:.2f} {l.signal_kind}] {l.theme} | tickers {','.join(l.tickers) or '-'} | "
                     f"{(i.title or '')[:160]} | {i.url or ''} | {_published(i)}")
        if body := _said(i):
            parts.append(f"  text: {body}")
        fact = px.get((l.tickers[0].upper(), i.published_at)) if l.tickers else None
        if fact:
            parts.append(f"  {l.tickers[0].upper()}: {fact}")
    parts.append("\nEXPLORER DOSSIERS:")
    for m in missions:
        d = m.dossier or {}
        parts.append(f"- mission#{m.id} [{m.kind}, interest {d.get('interest', '?')}/5] {m.angle}\n  {d.get('summary', '')[:700]}\n"
                     f"  affected: {'; '.join(d.get('affected', [])[:8])}\n  surprises: {'; '.join(d.get('surprises', [])[:5])}\n"
                     f"  sources: {' '.join(f.get('source', '') for f in d.get('findings', [])[:6])}")
    if waiting:
        parts.append("\nYOUR EARLIER PICKS, WAITING FOR THE ANALYST (do not pick these stocks again unless something new has happened since; if so, "
                     "say what is new in the driver): " + "; ".join(f"{l.tickers[0]} ({l.created_at:%d %b %H:%M}, {l.theme[:90]})" for l in waiting if l.tickers))
    if passed_on:
        parts.append("\nYOUR EARLIER PICKS THAT WENT TO THE TWO READERS (last 5 days; the same rule: again only with something new): "
                     + "; ".join(f"{l.tickers[0]} ({l.theme[:90]})" for l in passed_on if l.tickers))
    parts.append("\nALREADY RESEARCHED OR HELD (last 7 days): " + (", ".join(f"{t.ticker} ({t.tier}, {t.status})" for t in recent) or "none"))
    parts.append("REJECTED BY OPUS OR THE TRADABILITY FILTER (last 7 days, do not resubmit without new information): "
                 + (", ".join(f"{tk} ({day})" for tk, day in sorted({(l.tickers or ["?"])[0]: f"{l.resolved_at:%d %b}" for l in dismissed}.items())) or "none")
                 + ". Only shortlist securities that are tradable: share price above $1 and roughly $2M+ traded a day.")
    if watch := watch_list():
        parts.append("\nDESK WATCH LIST (last two weeks):\n" + watch[-4000:])
    parts.append("\nWHAT HAS AND HASN'T WORKED (scorecard by source, recent lessons):\n" + _track_record())
    return "\n".join(parts), [l.id for l, _ in leads]


def _track_record() -> str:
    from . import ledger
    out = []
    try:
        out.append(ledger.source_summary())
    except Exception:
        pass
    with session() as db:
        done = db.scalars(select(Thesis).where(Thesis.outcome.is_not(None)).order_by(Thesis.closed_at.desc()).limit(8)).all()
        out += [f"- {t.ticker}: {(t.outcome or {}).get('lesson_for_security', '')[:200]}" for t in done]
    from .ledger import movers_digest
    md = movers_digest()
    if md:
        out.append("REAL CAUSES OF PAST BIG MOVES (movers bank; each line comes from one single case unless it gives a number of cases: a place to look, not a rule):\n" + md)
    refl = Path(get_settings().knowledge_dir) / "reflections"
    if refl.exists():
        for f in sorted(refl.glob("*.md"))[-2:]:
            text = f.read_text()
            out.append(text[text.find("## Rules"):][:1500] if "## Rules" in text else "")
    return "\n".join(x for x in out if x) or "no record yet"


def _news_at(db, lead_ids: list[int], before: Lead | None = None) -> str | None:
    """When the news behind a pick first came out, from the flags it was built on and from the earlier pick it replaces."""
    at = [i.published_at.isoformat() for lid in lead_ids for l in [db.get(Lead, lid)] if l for i in [db.get(Item, l.item_id)] if i and i.published_at]
    if before is not None and (first := (db.get(Item, before.item_id).meta or {}).get("news_at")):
        at.append(first)
    return min(at, default=None)


def run(max_candidates: int = 4) -> int:
    s = get_settings()
    if budget.left_now("evaluate") <= 0:
        return 0
    with session() as db:
        last = kv_get(db, "evaluate_last")
    since = dt.datetime.fromisoformat(last) if last else utcnow() - dt.timedelta(hours=12)
    now = utcnow()              # before reading: whatever arrives while Sonnet thinks belongs to the next run
    ctx, lead_ids = _context(since)
    if not lead_ids and "mission#" not in ctx:
        return 0
    out = claude().parse("evaluate", s.evaluator_model, EVALUATE_SYSTEM,
                         ctx + f"\n\nShortlist at most {max_candidates} candidates.", Shortlist,
                         effort="medium", max_tokens=12000)
    made = 0
    with session() as db:
        queue = {l.tickers[0].upper(): l for l in db.scalars(select(Lead).where(Lead.status == "new", Lead.signal_kind.in_(QUEUED)).order_by(Lead.id)) if l.tickers}
        for c in out.candidates[:max_candidates]:
            if not c.tickers:
                continue
            before = queue.get(c.tickers[0].upper())
            text = (f"EVALUATOR SHORTLIST (Sonnet). Direction lean: {c.direction_lean}\nDRIVER: {c.driver}\nWHY NOW: {c.why_now}\n"
                    f"ANGLE: {c.angle}\nMEASURABLE BY: {c.measurable_by}\nWHAT MUST BE SEEN: {c.should_happen or 'not said'}\nSOURCES: {' '.join(c.sources)}\n")
            for mid in c.from_missions[:3]:
                m = db.get(Mission, mid)
                if m and m.dossier:
                    text += f"\nDOSSIER mission#{mid} {m.angle}:\n{json.dumps(m.dossier)[:5000]}\n"
            waits = before and db.get(Item, before.item_id)
            if waits and (before.signal_kind == "emergency" or waits.source == "watch_recheck"):       # already goes to Opus before every pick
                if waits.source == "watch_recheck" and "EVALUATOR SHORTLIST" not in waits.text:
                    waits.text = f"{text[:3000]}\n{waits.text}"
                continue
            if before is not None:              # one idea per stock in the queue, with both reasons
                text += f"\nPICKED BEFORE, {before.created_at:%d %b %H:%M} UTC, not researched yet: {before.theme}\nANGLE THEN: {before.summary}\n"
                before.status, before.resolved_at = "merged", now
            item = Item(source="evaluator", source_tier=2, external_id=f"eval-{now.isoformat()}-{made}",
                        url=(c.sources or [None])[0], title=c.driver[:300], text=text, published_at=now,
                        triaged=True, meta={"candidate": c.model_dump(), "news_at": _news_at(db, c.from_leads, before)})
            db.add(item)
            db.flush()
            db.add(Lead(item_id=item.id, tickers=[t.upper() for t in c.tickers], theme=c.driver, signal_kind="evaluated",
                        priority=0.5 + 0.1 * c.priority, urgency=c.urgency, summary=c.angle))
            db.flush()
            new = queue[c.tickers[0].upper()] = db.scalars(select(Lead).where(Lead.item_id == item.id)).first()
            if before is not None:          # the same idea: tries that broke off still count
                new.notes = " ".join(re.findall(r"interrupted(?: \(API down\))?", before.notes or ""))
            if before is not None and (note := kv_get(db, f"research_note_{before.id}", "")):       # Opus already wrote it, reading it failed
                kv_set(db, f"research_note_{new.id}", note)
                kv_set(db, f"research_note_{before.id}", "")
            made += 1
        picked = {tk.upper() for c in out.candidates for tk in c.tickers} | {x.ticker.upper() for x in out.passed_on if x.ticker}
        quiet_rejects = []
        for lid in lead_ids:
            row = db.get(Lead, lid)
            if row and row.status == "new":
                row.status = "reviewed"
                item = db.get(Item, row.item_id)
                if row.tickers and row.tickers[0].upper() not in picked and len(quiet_rejects) < 20:
                    d = ((item.triage or {}) if item else {}).get("direction")
                    quiet_rejects.append((row.tickers[0].upper(), {"up": "long", "down": "short"}.get(d), row.theme, row.id))
        kv_set(db, "evaluate_last", now.isoformat())
        log_decision(db, "evaluated", "", candidates=[c.model_dump() for c in out.candidates],
                     passed_on=[x.model_dump() for x in out.passed_on])
    # Score Sonnet's picks on their own, whatever Opus later decides, so the review can judge each stage; and paper-track
    # what Sonnet threw away, with why.
    from . import cards, ledger
    carded = 0
    for x in out.passed_on:
        soft = x.kind in ("no_room", "size_missing") or not (x.kind in ("untradable", "handled") or cards.a_fact(x.reason))
        if not x.ticker and not soft:
            continue                     # refused with a fact, and without a stock there is nothing to follow
        if soft and (carded < 6 or not x.ticker) and cards._cfg()["enabled"]:       # not judged, or on an impression only: the questions are asked by others
            try:
                with session() as db:
                    ld = db.get(Lead, x.from_lead) if x.from_lead else None
                    it = db.get(Item, ld.item_id) if ld else None
                    found = {"what": x.idea, "source": (it.url or "") if it else "", "seen": f"{it.published_at:%Y-%m-%d}" if it and it.published_at else "", "against": x.reason, "settles": x.should_happen}
                    m = db.get(Mission, x.from_mission) if x.from_mission and not it else None
                    if m is not None:
                        if any(cards._same(x.idea, x.lean, y) for y in db.scalars(select(Card).where(Card.mission_id == m.id))):
                            continue         # its scout has handed this over already, with all it knew
                        found |= _from_dossier(m.dossier or {}, x)
                carded += cards.add(x.ticker, x.lean, found, "sonnet", 3, lead_id=x.from_lead or None) is not None
                continue
            except Exception:
                log.exception("%s did not get on a card", x.ticker or x.idea[:60])
        if not x.ticker:
            continue
        ledger.reject(x.ticker.upper(), x.lean if x.lean != "unclear" else None, "sonnet", f"{x.kind}: {x.reason}", x.idea, **_should(x.should_happen))
    for tk, implied, theme, lid in quiet_rejects:
        ledger.reject(tk, implied, "sonnet", "not shortlisted (no reason given)", theme, lead_id=lid)
    for c in out.candidates[:max_candidates]:
        if not c.tickers:
            continue
        stance = {"long": "watch_long", "short": "watch_short"}.get(c.direction_lean, "watch")
        try:
            ledger.add_lead(c.tickers[0].upper(), stance, ledger._today(), c.driver[:240], source="sonnet",
                            ref=ledger.last_close(c.tickers[0].upper())[1], confidence=c.priority / 5,
                            via="explorers and feed" if c.from_missions and c.from_leads else "explorers" if c.from_missions else "feed", **_should(c.should_happen))      # what do the explorers' picks earn?
        except Exception:
            log.exception("could not record shortlist pick %s", c.tickers)
    return made


EMERGENCY_SYSTEM = """You are the desk's emergency filter. A cheap scanner flagged the items below as urgent. Decide, for each,
whether it is a genuine emergency worth an immediate deep dive and a small trade within minutes, rather than waiting half an
hour for the normal queue. An emergency is: new, material information about a tradable listed company (or its supplier,
customer or competitor) that the market is likely still absorbing right now, where waiting costs real money. Examples: a
surprise approval/rejection, a plant explosion, a major contract or takeover announced minutes ago, an outbreak or ban that
hits one company hard. NOT emergencies: old news, recaps, routine filings, reverse splits, delisting notices, bankruptcies
already priced, anything already up or down a lot since the news, or anything that can wait for the normal queue. Be strict:
most flags are not emergencies. Never invent tickers."""


class Emergency(BaseModel):
    lead_id: int
    emergency: bool
    tickers: list[str]
    direction_lean: Literal["long", "short", "unclear"]
    why: str
    angle: str = Field(description="what the analyst must verify in the next few minutes")


class EmergencyCheck(BaseModel):
    verdicts: list[Emergency]


def emergency_check(lead_ids: list[int]) -> list[int]:
    """Sonnet's quick emergency verdict on urgent Haiku flags. Returns new emergency lead ids (signal_kind 'emergency')."""
    s = get_settings()
    with session() as db:
        rows = db.execute(select(Lead, Item).join(Item, Item.id == Lead.item_id).where(Lead.id.in_(lead_ids))).all()
        ctx = "\n".join(f"- lead#{l.id} [p={l.priority:.2f}] tickers {','.join(l.tickers)} | {l.theme} | {(i.title or '')[:200]} | "
                        f"{i.url or ''} | {_published(i)} | {_said(i) or 'no text, only the headline'}" for l, i in rows)
    from . import facts, market, simbroker
    moves = []
    try:                                    # as in the half-hourly ranking. "Published 17 minutes ago, new": the bid for Surgery Partners of 28 December 2026 was seven weeks old, and the desk had a note on it from the day before
        px = facts.brief([(l.tickers[0].upper(), i.published_at) for l, i in rows if l.tickers], seconds=20)
    except Exception:
        log.exception("facts for the emergency check failed")
        px = {}
    for l, i in rows:
        try:
            snap = market.snapshot(l.tickers[0])
            moves.append(f"{l.tickers[0]}: {px.get((l.tickers[0].upper(), i.published_at), 'price: no data')} | its exchange is {'open' if simbroker.market_open(l.tickers[0]) else 'shut'} now, 5d {snap.get('ret_5d_pct')}%, volume 5d/60d {snap.get('volume_5d_vs_60d')}")
        except Exception:
            pass
    out = claude().parse("evaluate_emergency", s.evaluator_model, EMERGENCY_SYSTEM,
                         f"NOW: {utcnow():%d %b %Y %H:%M} UTC\n\nFLAGS:\n{ctx}\n\nRECENT PRICE ACTION:\n" + "\n".join(moves), EmergencyCheck,
                         effort="low", max_tokens=4000)
    made = []
    from . import ledger
    with session() as db:
        for v in out.verdicts:
            src = db.get(Lead, v.lead_id)
            if src is None:
                continue
            if not v.emergency or not v.tickers:
                continue   # stays 'new' for the normal Sonnet queue, which records its own verdict
            item = db.get(Item, src.item_id)
            db.add(Lead(item_id=item.id, tickers=[x.upper() for x in v.tickers], theme=src.theme, signal_kind="emergency",
                        priority=1.0, urgency="now", summary=f"EMERGENCY: {v.why}. ANGLE: {v.angle}"))
            src.status = "reviewed"
            db.flush()
            made.append(db.scalars(select(Lead.id).order_by(Lead.id.desc())).first())
        log_decision(db, "emergency_check", "", verdicts=[v.model_dump() for v in out.verdicts])
    for v in out.verdicts:
        if v.emergency and v.tickers:
            try:
                ledger.add_lead(v.tickers[0].upper(), {"long": "watch_long", "short": "watch_short"}.get(v.direction_lean, "watch"),
                                ledger._today(), v.why[:240], source="sonnet_emergency", ref=ledger.last_close(v.tickers[0].upper())[1])
            except Exception:
                log.exception("could not record emergency pick")
    return made
