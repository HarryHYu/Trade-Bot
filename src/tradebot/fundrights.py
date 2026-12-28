"""Short a listed fund while it sells new shares to its own holders: from the opening of the second session after the record day to the opening of the last day of the offer, about 18 sessions.
Many new shares (often a third of all), sold below the market, with one last day that everybody can see. Against the 20 most similar funds, distributions paid, +5.0% in 2004 to 2017 (41 cases nobody had looked at, pass mark
written before) and +2.7% since 2018 (91, where it was found; +1.8% since 2025): knowledge/replay/2026-12/fund_rights.md. What was missing was the fee for borrowing such a fund; the first list of real fees, 28 December 2026: 359 of 392 funds
cost 10% a year or less, half of them under 1.3%, and in those the share fell just as much.
The SEC's word search finds the papers, the small model reads two dates out of each, and code looks them up in the paper: a record day of a dividend stands in the same papers."""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import time
from typing import Any

from pydantic import BaseModel, Field

from . import borrow, ledger
from .config import get_settings, load_yaml
from .db import Proposal, Thesis, kv_get, kv_set, log_decision, rules_todo, select, session, utcnow
from .llm import CutShort

log = logging.getLogger(__name__)
SOURCE, KEY = "fund_rights", "fund_offers"
FORMS = "497AD,497,424B1,424B2,424B3,424B5"
SEARCHES = ('"rights offering" "expiration date" "net asset value" "fund"', '"subscription price" "primary subscription" "over-subscription privilege"')
MONTHS = "January February March April May June July August September October November December".split()
_RIGHTS = re.compile(r"non-?transferable rights|transferable (?:subscription )?rights|subscription rights|rights offering|rights offer\b", re.I)
_SALE = re.compile(r"over-?subscription|rights agent|subscription agent|information agent|subscription price", re.I)
_PLACES = re.compile(r"record date|holders of record|of record (?:as of|on|at)|expiration date|will expire|expires? (?:at|on)|subscription period|subscription price", re.I)
_asked = {"at": 0.0}
_told: set[tuple[str, str]] = set()

READ_SYSTEM = """You read one paper that a listed American fund filed with the SEC, or passages of it, and fill in a form. A fund (a closed-end fund, or a lender listed as a "business development company") sometimes gives every holder of its
common shares rights to buy new common shares, usually below the market price, until a set last day.
- offer: true only if THIS paper is about such an offer to all holders of the common shares that is announced or running, with a record day. False for a plain sale of shares to anybody, for shares sold "at the market", for an offer that is
  merely possible one day ("we may issue rights"), for one that is over, called off or postponed without a new day, and for rights given to preferred holders only.
- called_off: true only if this paper says that such an offer is called off, withdrawn, or put off without a new last day.
- fund: true if the issuer is a closed-end fund or a business development company; false for an ordinary company, a bank, a property trust.
- record_date: the day whose holders get the RIGHTS. The same paper often names other record days, for a monthly or quarterly distribution: those are not it. The day the rights are given is the one that stands beside the words rights, offer or subscription.
- last_day: the day on which the rights run out, as the paper gives it now (after an extension the new day).
- record_words, last_words: the sentence, or the row of the table, in which that day stands, copied letter by letter, 300 letters at most.
Days as YYYY-MM-DD. What is not in the paper stays an empty text. Guess nothing: a wrong day costs money, an empty one does not."""


class Offer(BaseModel):
    offer: bool = Field(description="this paper is about an announced or running offer of rights to all holders of the common shares")
    called_off: bool = Field(description="this paper calls such an offer off, or puts it off without a new last day")
    fund: bool = Field(description="closed-end fund or business development company")
    record_date: str = Field(description="YYYY-MM-DD, or empty")
    record_words: str = Field(description="copied from the paper, or empty")
    last_day: str = Field(description="YYYY-MM-DD, or empty")
    last_words: str = Field(description="copied from the paper, or empty")


def _cfg() -> dict[str, Any]:
    return {"enabled": False, "trade": True, "min_price": 3.0, "min_dollar_volume_usd": 1e6, "max_borrow_fee_pct": 10, "at_least": 5, "at_latest": 8, "max_open": 4, "exits": {}} | (load_yaml("strategy.yaml").get(SOURCE) or {})


def excerpts(text: str, room: int = 14000, least: int = 2) -> str:
    """The head of the paper and what stands around every record day and last day; empty when it is no paper of such an offer."""
    if not _RIGHTS.search(text) or len(_SALE.findall(text)) < least:
        return ""
    parts, end = [text[:2500]], 2500
    for m in _PLACES.finditer(text, 2500):
        a, b = max(end, m.start() - 250), m.end() + 350
        if b <= end:
            continue
        if not re.search(r"\b(?:" + "|".join(MONTHS) + r")\s+\d{1,2}", text[a:b]):
            continue
        parts.append(text[a:b])
        end = b
        if sum(map(len, parts)) > room:
            break
    return "\n...\n".join(parts)


def _day(iso: str, words: str, text: str) -> dt.date | None:
    """The day, if the copied sentence stands in the paper and names it."""
    try:
        d = dt.date.fromisoformat(iso.strip())
    except ValueError:
        return None
    flat = lambda s: re.sub(r"[^a-z0-9]+", "", s.lower())
    said = flat(words)
    if len(said) < 12 or said not in flat(text) or not re.search(rf"{MONTHS[d.month - 1]}\s*{d.day}(?!\d)", words, re.I):
        return None
    return d


def read(text: str, day: dt.date, running: bool = False) -> dict[str, str] | None:
    """{"record", "last"} from a paper of `day`, or None. The model says which days; code checks that they stand there and fit together. {} = the offer is off.
    `running` = we know of an offer of this fund: then a short paper counts too, it may call it off."""
    from .llm import claude
    part = excerpts(text, least=0 if running else 2)
    if not part:
        return None
    r = claude().parse("fund_rights", get_settings().triage_model, READ_SYSTEM, f"Filed on {day}.\n\n{part}", Offer, max_tokens=4000)
    if r.called_off and running:
        return {}
    if not (r.offer and r.fund) or r.called_off:
        return None
    rec, last = _day(r.record_date, r.record_words, text), _day(r.last_day, r.last_words, text)
    if not rec or not last or not 10 <= (last - rec).days <= 75 or not dt.timedelta(-75) <= rec - day <= dt.timedelta(75):
        log.info("days of an offer not taken: %s", r)
        return None
    return {"record": rec.isoformat(), "last": last.isoformat()}


def _symbol(names: list[str]) -> str | None:
    """'GABELLI EQUITY TRUST INC  (GAB, GAB-PG, GAB-RI)  (CIK 0000794685)' -> GAB"""
    found = [m[1] for n in names if (m := re.search(r"\s{2,}\(([A-Z][A-Z0-9, \-]*)\)\s+\(CIK", n))]          # the last bracket before the number: "(USA)" in a name is no symbol
    return next((t.strip() for t in found[0].split(",") if re.fullmatch(r"[A-Z]{1,5}", t.strip())), None) if len(found) == 1 else None      # filed for two funds: nobody knows whose offer it is


def _drop(tk: str, why: str) -> None:
    """The short has lost its reason: an order that waits lapses, a position is closed by the next pass while its market is open."""
    with session() as db:
        for th in db.scalars(select(Thesis).where(Thesis.ticker == tk, Thesis.security_type == SOURCE, Thesis.status == "open")):
            th.status, th.closed_at = "killed", utcnow()
            log_decision(db, "thesis_killed", th.id, reason=why, by=SOURCE)
            for p in db.scalars(select(Proposal).where(Proposal.thesis_id == th.id, Proposal.state.in_(("proposed", "approved")))):
                p.state, p.note = "canceled", why


def offers() -> dict[str, dict[str, str]]:
    """{ticker: {"record", "last", "url", "day"}} of the offers known from the papers of the last ten weeks. Asks the SEC every three hours; each paper is read once."""
    from . import datatools
    with session() as db:
        kept = json.loads(kv_get(db, KEY) or "{}")
    known, seen, tries = kept.get("known", {}), kept.get("read", {}), kept.get("tries", {})
    off, failed = kept.get("off", {}), set()               # {ticker: day on which its offer was called off}; funds with a paper that did not come this time
    if time.monotonic() - _asked["at"] < 3 * 3600 and _asked["at"]:
        return known
    today, whole = utcnow().date(), True
    papers: dict[str, dict[str, Any]] = {}
    for q in SEARCHES:
        start = 0
        while start < 300:
            d = datatools._efts({"q": q, "forms": FORMS, "dateRange": "custom", "startdt": (today - dt.timedelta(days=70)).isoformat(), "enddt": today.isoformat(), "from": start})
            if d is None:
                whole = False                              # asked again on the next pass
                break
            papers |= {h["_id"]: h for h in d["hits"]}
            start += len(d["hits"])
            if not d["hits"] or start >= d["total"]["value"]:
                break
    if not whole:                                          # half a list may lack the first paper of an offer, and the one that calls it off would then mean nothing
        return known
    for pid, h in sorted(papers.items(), key=lambda x: x[1]["_source"].get("file_date", "")):
        tk, day = _symbol(h["_source"].get("display_names") or []), h["_source"].get("file_date", "")
        if pid in seen or not tk:
            continue
        url = datatools._address(h)
        try:
            got = read(datatools._sec_text(url, int(time.time() // 3600))[:400_000], dt.date.fromisoformat(day), tk in known or tk in failed)
        except Exception as e:
            log.info("paper of an offer not read, %s: %s", tk, type(e).__name__)
            failed.add(tk)
            tries[pid] = tries.get(pid, 0) + isinstance(e, (CutShort, ValueError))      # an answer that was no use; an outage or an empty account is not the paper's fault
            if tries[pid] >= 4:                            # it would be paid for every three hours
                seen[pid] = day
            continue
        tries.pop(pid, None)
        seen[pid] = day
        if got == {}:
            known.pop(tk, None)
            off[tk] = day
            _drop(tk, f"the offer is called off or put off: {url}")
        elif got and day > off.get(tk, "") and day >= known.get(tk, {}).get("day", ""):      # one that came late does not undo what a later paper said
            if tk in known and got["record"] != known[tk]["record"] and got["record"] >= today.isoformat():       # the share will lose the right while we owe it to the lender
                _drop(tk, f"the record day was moved to {got['record']}: {url}")
            known[tk] = got | {"url": url, "day": day}      # the later paper is right
    old = (today - dt.timedelta(days=80)).isoformat()
    kept = {"known": {t: x for t, x in known.items() if x["last"] >= (today - dt.timedelta(days=5)).isoformat()}, "read": {p: d for p, d in seen.items() if d >= old}, "off": {t: d for t, d in off.items() if d >= old}, "tries": {p: n for p, n in tries.items() if p not in seen}}
    with session() as db:
        kv_set(db, KEY, json.dumps(kept))
    _asked["at"] = time.monotonic() if whole else 0.0
    return kept["known"]


def check(ticker: str) -> tuple[dict[str, Any], str]:
    """The numbers of the rule and why it does not apply ("" when it does)."""
    from . import market
    from .readers import _done
    c, b = _cfg(), _done(market.bars(ticker, "3mo"), ticker)
    if len(b) < 25:
        return {}, "short history"
    k = {"price": b[-1]["c"], "dv": round(sum(x["c"] * x["v"] for x in b[-20:]) / 20)}
    return k, "too cheap or too little traded" if k["price"] < c["min_price"] or k["dv"] < c["min_dollar_volume_usd"] else ""


def run() -> list[int]:
    """Between two sessions: whose offer is far enough along to be shorted at the next opening? Returns ids of new theses."""
    from . import recorder, scan
    from .market import sessions_later
    c = _cfg()
    if not c["enabled"] or (last := scan.last_session()) is None:
        return []
    entry, due = sessions_later(last, 1), []
    for tk, x in offers().items():
        record, end = dt.date.fromisoformat(x["record"]), dt.date.fromisoformat(x["last"])
        n = 0
        while n <= 60 and sessions_later(entry, n) < end:
            n += 1
        if sessions_later(record, 2) <= entry <= sessions_later(record, 2 + c["at_latest"]) and n >= c["at_least"]:            # before that the share still carries the right, or loses it that day, and a short seller owes it to the lender
            due.append((tk, x, n))
    if not due:
        return []
    with session() as db:
        old = set(db.scalars(select(Thesis.ticker).where(Thesis.security_type == SOURCE, Thesis.opened_at >= utcnow() - dt.timedelta(days=60))))
        ours = set(db.scalars(select(Proposal.symbol).where(Proposal.state.in_(("proposed", "approved", "submitted", "filled")))))
        done = json.loads(kv_get(db, KEY + "_done") or "{}")
    made: list[int] = []
    for tk, x, n in due:
        if tk in old or done.get(tk) == x["record"]:
            continue
        try:
            k, why = check(tk)
        except Exception as e:
            log.info("fund offer check failed for %s: %s", tk, type(e).__name__)
            continue                                       # looked at again on the next pass
        if not why and borrow.look(tk) is None:
            continue                                       # Interactive Brokers did not answer
        why = why or ("we hold it" if tk in ours else "")
        loan = "" if why else borrow.problem(tk, c["max_borrow_fee_pct"])
        why = why or loan or ("" if c["trade"] else "only written down")
        driver = f"The fund sells new shares to its own holders (record day {x['record']}) until {x['last']}"
        if why:
            if (tk, x["record"]) not in _told and ledger.reject(tk, "short", SOURCE, why, driver) is not None:       # still tracked; no price just now: on the next pass
                _told.add((tk, x["record"]))
                if not loan:                               # a fee can fall, and shares to lend can come back, while there is still time
                    done[tk] = x["record"]
            continue
        done[tk] = x["record"]
        fee = borrow.look(tk)
        with session() as db:
            th = Thesis(ticker=tk, security_type=SOURCE, direction="short", tier="small", probability=.7, expected_move_pct=3, horizon_days=max(1, (dt.date.fromisoformat(x["last"]) - utcnow().date()).days), checks=[], catalysts=[],
                        driver=driver, mechanism="Many new shares, sold below the market price, and every holder has to pay or lose out by one known day. Rule counted on 132 offers since 2004; no model opinion.",
                        kill_criteria=["The offer is called off or put off"], summary=f"{tk}: {driver}. Such funds then did 3 to 5% worse than similar ones up to the last day; seven to eight in ten did worse.",
                        evidence=[{"url": x["url"], "note": driver}, {"note": f"${k['dv'] / 1e6:.1f}M traded a day" + (f", borrowing costs {fee[0]:g}% a year" if fee else "") + f", bought back at the opening of {x['last']}"}],
                        meta={"source": SOURCE, "full_diligence_done": True, "enter": "next_open", "no_prediction": True, "time_stop_days": n, "out": x["last"], "exits": c["exits"], "max_borrow_fee_pct": c["max_borrow_fee_pct"]})
            db.add(th)
            db.flush()
            log_decision(db, "thesis_opened", th.id, tier="small", ticker=tk, summary=th.summary, source=SOURCE)
            rules_todo(db, {th.id: 0})
            made.append(th.id)
        recorder.on_thesis(made[-1])
    with session() as db:
        kv_set(db, KEY + "_done", json.dumps({t: r for t, r in done.items() if r >= (utcnow() - dt.timedelta(days=150)).date().isoformat()}))
    return made
