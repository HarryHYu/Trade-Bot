"""Looking back. Every evening the scan names the shares that moved most. Small scouts then ask of each one: why, who could have known the evening before, and what KIND of thing was it? No trade comes
out of this. What could have been known goes to the director as a list of places to look in, and all of it goes into the export, where the kinds that no count covers are counted.
That is how the net gets tighter: by covering what slipped through, not by looser rules."""
from __future__ import annotations

import datetime as dt
import json
import logging
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import func

from .db import Card, Decision, Item, Lead, Mission, kv_get, kv_set, log_decision, select, session, utcnow

log = logging.getLogger(__name__)
KIND, SHARES, EACH, LEAST, RARE = "lookback", 12, 4, 5.0, 2.5        # so many shares a day, so many to a scout, no move below this many per cent or below so many times the usual one
SEEN = ("DATED", "EARLIER", "LINKED")
SYSTEM = """You look back. You get shares that moved more than nearly all others on one day. Find out for each WHY it moved and WHETHER ANYBODY COULD HAVE KNOWN the evening before. You are not looking for a
trade: the desk wants to learn which KINDS of things it does not see coming, and in which places they could have been read first.

For every share, in this order:
1. The reason: what was NEW that day, with its hour. Search the news of that day and of the two days before (news_search with the company's name; for an American share also sec_filings). "Rose on heavy
   volume" is no reason. If a whole group moved together (coins, quantum, nuclear), that is one reason: say which group, and what set it off. An old story printed again is no reason either: weeks-old trial
   data in that day's headlines means that nobody found the reason.
2. First public: where and when could the reason be read FIRST? The company's own paper, a court, an agency, a rival's paper, a newspaper abroad: date, hour if known, address. This is the most important line.
   Look for something EARLIER than the big headline, with at most four searches a share. `own_store` with the company's name shows what lay in our own papers, and since which hour.
3. Could one have known? Exactly one of these words:
   DATED = the DAY of the decision or report was printed somewhere beforehand (a court date, an agency's calendar, a results date). Say where, and on which date.
   EARLIER = the fact itself stood in a public place at least one evening before the move, AND the share had not yet moved on it. Say where, and on which date. If it had been jumping about on this
   news for days already (price_action shows it), the news is not what was missed: then write UNKNOWN, or NO if something new came that day.
   LINKED = it followed from one named event at another company, from a price or a law, public at least one evening before, that points to THIS share, AND the share had not yet moved on it. Say which event.
   "Its group had been rising for days" is not such an event: then write NO.
   NO = it became public together with the move, or the whole group moved together that day.
   UNKNOWN = you did not find the reason. That is an honest answer and better than a guess.
   The test for the first three words: finish this sentence. "On the evening before, whoever had read [page, date] could have written down: this share will move a lot within days, because [fact]." If you cannot
   finish it with a page you opened and a date before that day, the word is NO or UNKNOWN. Most shares are NO. Too many yeses send the desk to places where there is nothing.
4. The kind of event in three to six plain words ("takeover offer", "trial result", "sale of new shares", "added to an index").

Write one paragraph for each share. An address you did not open, or a date you did not read, does not count: write "not found"."""


class Look(BaseModel):
    symbol: str
    reason: str = Field(description="what was new, in at most 30 words; 'not found' if the notes do not say")
    first_public: str = Field(description="date, hour if known, and web address of the place where it could be read first; 'not found' if the notes do not say")
    known: Literal["DATED", "EARLIER", "LINKED", "NO", "UNKNOWN"]
    proof: str = Field(description="for DATED, EARLIER and LINKED: the finished sentence 'whoever had read [page] could have written down: this share will move a lot, because [fact]', in at most 35 words; otherwise empty")
    stood_on: str = Field(description="for DATED, EARLIER and LINKED: the date on which that page stood there, as YYYY-MM-DD, before the day of the move; otherwise empty")
    kind: str = Field(description="the kind of event in three to six words")


class LookBack(BaseModel):
    shares: list[Look]


def _times(m: dict[str, Any]) -> float:
    """How unusual the move is for this share. On 24 December ten of the twelve largest moves were shares that swing by a tenth without any news: nothing to learn there."""
    return abs(m["day_pct"]) / max(m.get("usual_pct") or 5.0, .5)


def run() -> int:
    """One look a session, as soon as the scan has its list: the shares whose move was most unusual for them."""
    with session() as db:
        found = json.loads(kv_get(db, "scan_movers", "null")) or {}
        day = found.get("day")
        if not day or day == kv_get(db, "lookback_day"):
            return 0
        kv_set(db, "lookback_day", day)
        if dt.date.fromisoformat(day) < utcnow().date() - dt.timedelta(days=4):
            return 0
        top = sorted((m for m in found.get("movers") or [] if abs(m["day_pct"]) >= LEAST and _times(m) >= RARE), key=lambda m: -_times(m))[:SHARES]
        parts = [top[i:i + EACH] for i in range(0, len(top), EACH)]
        for p in parts:
            db.add(Mission(kind=KIND, angle=f"Looking back at {day}: {', '.join(m['symbol'] for m in p)}"[:240], seeds=[m["symbol"] for m in p],
                           brief=f"The day: the American session of {day}. The shares:\n" + "\n".join(f"- {m['symbol']} {m['name']}: {m['day_pct']:+.1f}% that day ({_times(m):.0f} times its usual daily move), {m['five_day_pct']:+.1f}% in five sessions" for m in p)))
        return len(parts)


def _had(db: Any, symbol: str, day: dt.date) -> str:
    """What the desk itself had on this share before that day's opening, in the ten days before."""
    end = dt.datetime.combine(day, dt.time(13, 30))
    begin = end - dt.timedelta(days=10)
    lead = next((l for l in db.scalars(select(Lead).where(Lead.created_at >= begin, Lead.created_at < end).order_by(Lead.id.desc())) if symbol in {str(t).upper() for t in l.tickers or []}), None)
    card = db.scalar(select(Card).where(Card.ticker == symbol, Card.created_at >= begin, Card.created_at < end).order_by(Card.id.desc()).limit(1))
    if card:
        return f"card of {card.created_at:%d %b}: {str(card.boxes.get('what') or '')[:140]}"
    if lead:
        return f"lead of {lead.created_at:%d %b}: {lead.theme[:140]}"
    item = db.scalar(select(Item).where(Item.observed_at >= begin, Item.observed_at < end, func.json_extract(Item.meta, "$.ticker") == symbol).order_by(Item.id.desc()).limit(1))
    return f"only a paper of {item.observed_at:%d %b}: {(item.title or '')[:140]}" if item else "nothing"


def could(x: dict[str, Any]) -> bool:
    """Could it have been known? Only with a page and a date before the move; the first answers of 28 December had no date and were too kind."""
    return x.get("known") in SEEN and len(x.get("proof") or "") > 15 and _before(x.get("stood_on"), dt.date.fromisoformat(x["day"]))


def _before(stood: Any, day: dt.date) -> bool:
    try:
        return dt.date.fromisoformat(str(stood)[:10]) < day
    except ValueError:
        return False


def take(mid: int) -> int:
    """The answers of one scout, each beside what the desk had."""
    with session() as db:
        m = db.get(Mission, mid)
        day, wanted, n = dt.date.fromisoformat(m.angle.split(":")[0].split()[-1]), {str(s).upper() for s in m.seeds}, 0
        for x in (m.dossier or {}).get("shares") or []:
            s = str(x.get("symbol") or "").upper().lstrip("$")
            if s not in wanted:                              # somebody it met on the way, or the same share twice
                continue
            wanted.discard(s)
            if x.get("known") in SEEN and not _before(x.get("stood_on"), day):
                why = str(x.get("reason") or "").strip().lower()         # no page from before that day: nobody could have known it from there. The reason itself may still have been found
                x = x | {"known": "NO" if len(why) > 8 and not why.startswith(("not found", "unknown", "no reason")) else "UNKNOWN"}
            log_decision(db, "looked_back", s, day=day.isoformat(), had=_had(db, s, day), event=str(x.get("kind") or "")[:100],
                         **{k: str(x.get(k) or "")[:400] for k in ("reason", "first_public", "known", "proof", "stood_on")})
            n += 1
        return n


def lines(days: int = 10, most: int = 12) -> list[str]:
    """For the director: what could have been known, and where it stood."""
    with session() as db:
        rows = db.scalars(select(Decision).where(Decision.kind == "looked_back", Decision.ts >= utcnow() - dt.timedelta(days=days)).order_by(Decision.id.desc()).limit(300)).all()
    return [f"- {d.ref}, {d.payload['day']}: {d.payload['event']} | {d.payload['known']} on {d.payload['stood_on'][:10]}: {d.payload['proof'][:260]} | the desk had: {d.payload['had'][:90]}" for d in rows
            if could(d.payload)][:most]


def table(days: int = 30) -> list[dict[str, Any]]:
    with session() as db:
        return [dict(symbol=d.ref, **d.payload) for d in db.scalars(select(Decision).where(Decision.kind == "looked_back", Decision.ts >= utcnow() - dt.timedelta(days=days)).order_by(Decision.id))]
