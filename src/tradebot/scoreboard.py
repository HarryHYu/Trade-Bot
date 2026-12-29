"""Do the readers have skill? Every idea read twice is scored after five sessions, traded or not (the live test takes only those that were), exactly as in the December
2026 tests (knowledge/replay/2026-12/prereg.md): next open to fifth close, minus the benchmark, minus the average of all ideas read
for the same day. The last step matters: on 720 results filings the readers looked good against the index and were no better
than buying everything. No model calls."""
from __future__ import annotations

import datetime as dt
import logging
import random
import statistics as st
from collections import defaultdict
from typing import Any

from . import ledger, simbroker
from .db import Decision, Item, Lead, Proposal, select, session, utcnow

log = logging.getLogger(__name__)
SESSIONS, MIN_PEERS, CAP = 5, 6, 20.0
STOPPED = 5           # the index has this many sessions more than the stock: the stock no longer trades
LATER = (10, 20)      # also looked at, because in the tests the ideas went on paying after the fifth session (knowledge/replay/2026-12/holding.md)


def _outcome(ticker: str, read_at: dt.datetime, sessions: int = SESSIONS) -> dict[str, Any] | None:
    """Benchmark-relative percent move of a long from the first open after the read to the fifth (or a later) close; None until it is over.
    A stock that stops trading before that is scored at its last price: leaving it out would hide the takeovers and the bankruptcies."""
    from . import market
    from .simbroker import fx_to_usd
    from .readers import _done
    day = lambda x: ledger.session_day(ticker, x["t"])
    b = _done(market.bars(ticker, "6mo"), ticker)
    f = [x for x in b if x["t"] > read_at][:sessions]
    if not f:
        return None
    bench = ledger.benchmark_for(ticker)
    ix = [x for x in _done(market.bars(bench, "6mo"), bench) if day(x) >= day(f[0])]
    stopped = len(f) < sessions
    if not ix or stopped and len(ix) < sessions + STOPPED:
        return None
    z = ix[sessions - 1] if stopped else next((x for x in reversed(ix) if day(x) <= day(f[-1])), None)
    if not z:
        return None
    before = [x for x in b if x["t"] <= read_at][-20:]
    move = (f[-1]["c"] / (f[0]["o"] or f[0]["c"]) - z["c"] / (ix[0]["o"] or ix[0]["c"])) * 100
    dv = st.mean(x["c"] * x["v"] for x in before) * fx_to_usd(ticker) if before else 0
    return dict(day=day(f[0]).isoformat(), until=day(z).isoformat(), open=f[0]["o"] or f[0]["c"], move=round(move, 3), cost=0.2 if dv >= 5e7 else 0.6) | ({"stopped": True} if stopped else {})


def _booked(thesis_id: Any, ticker: str) -> dict[str, Any] | None:
    """The same from our own trade, for a stock that Yahoo no longer knows."""
    with session() as db:
        p = db.scalars(select(Proposal).where(Proposal.thesis_id == thesis_id, Proposal.role == "main", Proposal.fill_price > 0, Proposal.exit_price > 0)).first() if thesis_id else None
    if not p or not p.filled_at or not p.closed_at:
        return None
    a, z = (ledger.session_day(ticker, x).isoformat() for x in (p.filled_at, p.closed_at))
    try:
        ix = [x for x in ledger.finished(ledger.benchmark_for(ticker)) if a <= x[0] <= z]
        move = (p.exit_price / p.fill_price - ix[-1][4] / ix[0][1]) * 100
    except Exception:
        return None
    return dict(day=a, until=z, move=round(move, 3), cost=0.6, stopped=True)


def update(max_new: int = 150) -> int:
    """Score the reads whose five sessions are over; results are kept in the ledger, so each is looked up once."""
    rows = ledger.load("reads")
    have = {r["id"] for r in rows}
    now, new = utcnow(), []
    with session() as db:
        ds = [(d.id, d.ts, d.ref, {**d.payload, "lane": "cards"} if d.kind == "card_read" else d.payload) for d in db.scalars(select(Decision).where(
            Decision.kind.in_(["read_twice", "card_read"]), Decision.ts <= now - dt.timedelta(days=6), Decision.ts >= now - dt.timedelta(days=40)).order_by(Decision.id))]
        src = {}
        for _, _, ref, p in ds:
            if p.get("lane"):                       # its number is that of a card, not of a lead
                continue
            ld = db.get(Lead, int(ref)) if str(ref).isdigit() else None
            it = db.get(Item, ld.item_id) if ld else None
            src[ref] = "results" if it and "2.02" in ((it.meta or {}).get("items") or []) else (it.source if it else "")
        filled = {t: ledger.session_day(s, at).isoformat() for t, s, at in db.execute(select(Proposal.thesis_id, Proposal.symbol, Proposal.filled_at).where(
            Proposal.role == "main", Proposal.fill_price.is_not(None), Proposal.filled_at.is_not(None)))}
        money = {t: (q * px, px) for t, q, px in db.execute(select(Proposal.thesis_id, Proposal.qty, Proposal.fill_price).where(Proposal.role == "main", Proposal.fill_price.is_not(None)))}
    for did, ts, ref, p in ds:
        if p.get("lane") and p.get("a") and not p.get("b"):       # since 29 December 2026 the second reader only sees what the first one wants; the two gave the same answer to 69 of 72 finds
            p = p | {"b": p["a"]}
        if did in have or not (p.get("a") and p.get("b")) or len(new) >= max_new:
            continue
        try:
            o = _outcome(p["ticker"], ts)
        except Exception as e:
            log.info("no outcome for %s: %s", p["ticker"], type(e).__name__)
            o = None
        late = ts <= now - dt.timedelta(days=35)          # tried every day for a month
        o = o or late and _booked(p.get("thesis"), p["ticker"])
        if late and not o:
            new.append(dict(id=did, ticker=p["ticker"], **({"lane": p["lane"]} if p.get("lane") else {}), unscored=True, agreed=bool(p.get("agreed")), traded=p.get("thesis") in filled))
        elif o:
            sign = lambda r: 1 if r["direction"] == "long" else -1
            if p.get("thin") and p.get("thesis") in money:          # orders of $40 to $100: the least fee makes them two or three times as dear as the 0.6% of the tests
                o = o | dict(cost=round(max(o["cost"], 100 * simbroker.round_trip(p["ticker"], *money[p["thesis"]])), 2))
            new.append(dict(id=did, ticker=p["ticker"], source="" if p.get("lane") else src.get(ref, ""), **({"lane": p["lane"], "via": p.get("via"), "form": p.get("form", "counted")} if p.get("lane") else {}), **({"thin": True} if p.get("thin") else {}), side=sign(p["a"]) if p.get("agreed") else 0, swing=p.get("swing"),
                            traded=filled.get(p.get("thesis")) == o["day"],         # one that was bought a day late is not the trade that is scored here
                            p=round((p["a"]["p_beat_5d"] + p["b"]["p_beat_5d"]) / 2, 4),
                            score=round(sum((r["p_beat_5d"] - .5) * sign(r) for r in (p["a"], p["b"])) / 2, 4),
                            driver=p["a"]["driver"][:140]) | o)
    later, at = 0, {d[0]: d[1] for d in ds}
    for r in rows:
        if r["id"] in at and "move" in r and f"move{LATER[-1]}" not in r and at[r["id"]] <= now - dt.timedelta(days=28) and later < max_new:
            try:
                o = {f"move{n}": _outcome(r["ticker"], at[r["id"]], n) for n in LATER}
            except Exception as e:
                log.info("no later outcome for %s: %s", r["ticker"], type(e).__name__)
                continue
            if all(o.values()):
                r.update({k: v["move"] for k, v in o.items()})
                later += 1
    if new or later:
        ledger.save("reads", rows + new)
    return len(new)


def relative(rows: list[dict[str, Any]], key: str = "move") -> list[dict[str, Any]]:
    """Adds `rel`: the move minus the average of the other ideas entered the same day. Days with fewer than six ideas are left out."""
    rows = [r for r in rows if key in r]
    by = defaultdict(list)
    for r in rows:
        by[r["day"]].append(r[key])
    return [r | {"rel": r[key] - (sum(by[r["day"]]) - r[key]) / (len(by[r["day"]]) - 1)} for r in rows if len(by[r["day"]]) >= MIN_PEERS]


def live(rows: list[dict[str, Any]]) -> set[int]:
    """Reads that count in the live test: the order was filled, and no other counted trade in that stock was still inside its five sessions."""
    out, until = set(), {}
    for r in sorted((r for r in rows if r.get("traded") and r.get("side") and "move" in r), key=lambda r: (r["day"], r["id"])):
        if r["day"] > until.get(r["ticker"], ""):
            out.add(r["id"])
            until[r["ticker"]] = r["until"]
    return out


def _ranks(v: list[float]) -> list[float]:
    """Ranks with ties shared, so that many equal probabilities do not make up an order."""
    o = sorted(v)
    first, last = {}, {}
    for i, x in enumerate(o):
        first.setdefault(x, i)
        last[x] = i
    return [(first[x] + last[x]) / 2 for x in v]


def trades(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Agreed trades against the average idea of their day, after costs, single trades capped; 90% range by resampling days."""
    a = [(r["day"], max(-CAP, min(CAP, r["side"] * r["rel"])) - r["cost"]) for r in rows if r["side"]]
    if len(a) < 10:
        return None
    by = defaultdict(list)
    for d, x in a:
        by[d].append(x)
    rnd, days, m = random.Random(1), list(by), []
    for _ in range(1000):
        s = [x for d in rnd.choices(days, k=len(days)) for x in by[d]]
        m.append(sum(s) / len(s))
    m.sort()
    v = [x for _, x in a]
    return dict(n=len(v), days=len(days), right=sum(x > 0 for x in v) / len(v), mean=st.mean(v), low=m[50], high=m[949])


def card_lines(rows: list[dict[str, Any]] | None = None) -> list[str]:
    """The finds that went over a card, against everything else read for the same day. Kept apart from the readers, whose live test was fixed before there were cards."""
    mine = [r for r in relative(ledger.load("reads") if rows is None else rows) if r.get("lane") == "cards"]
    if not mine:
        return []
    beat = lambda v: sum(x["rel"] * x["score"] > 0 for x in v) / len(v)
    out = [f"Finds read on cards: {len(mine)} scored after five sessions, direction right in {beat(mine):.0%} (judge at 100: knowledge/tuning_log.md)"]
    for name, sub in (("found without an assignment", [r for r in mine if r.get("via") == "free"]), ("found on Sonnet's assignments", [r for r in mine if r.get("via") not in ("free", "sonnet", "opus", "paper")]), ("found by the reader of the whole day's news", [r for r in mine if r.get("via") == "paper"]),
                      ("passed on by Sonnet or Opus", [r for r in mine if r.get("via") in ("sonnet", "opus")])):
        if sub:
            out.append(f"  {name}: {len(sub)}, {beat(sub):.0%} right")
    real = live(mine)                # far more is agreed on than there are places for: the marks are for trades that were made
    brief = [r for r in mine if r.get("form") == "short" and r["id"] in real]
    for name, sub in (("traded, read the short way (judge at 80, then 160: prereg.md, gate test)", brief), ("  of these the buys (judge at 40)", [r for r in brief if r["side"] > 0]), ("traded, read with the nine questions first", [r for r in mine if r.get("form") != "short"])):
        if t := trades(sub):
            out.append(f"  {name}: {t['n']} on {t['days']} days, {t['right']:.0%} right, {t['mean']:+.1f}% each (90% range {t['low']:+.1f} to {t['high']:+.1f})")
    return out


def summary() -> str:
    everything = ledger.load("reads")
    all_rows, cards = [r for r in everything if r.get("lane") != "cards"], card_lines(everything)
    rows, real = relative(all_rows), live(all_rows)
    if len(rows) < 30:
        return "\n".join([f"Reader skill: {len(rows)} ideas scored so far, 30 needed for a first look.", *cards])
    s, r = _ranks([x["score"] for x in rows]), _ranks([x["rel"] for x in rows])
    ic = st.correlation(s, r) if len(set(s)) > 1 and len(set(r)) > 1 else 0.0
    out = [f"Reader skill over {len(rows)} ideas read (5 sessions, against the average idea of the same day, after costs):",
           f"  ranking {ic:+.2f} (chance alone reaches {1.65 / len(rows) ** .5:.2f}; the tests had +0.12 to +0.17 on news)"]
    wild = lambda x: x["side"] < 0 and (x.get("swing") or 0) >= 4 and not x.get("thin")         # its terms are of 24 December: $5 and $20M a day or more
    for name, sub in (("both agree", rows), ("  news", [x for x in rows if x["source"] != "results"]), ("  results", [x for x in rows if x["source"] == "results"]),
                      ("  THE LIVE TEST: shorts in stocks swinging 4%+ (judge at 40, then 80: prereg.md)", [x for x in rows if wild(x)]),
                      ("  THE LIVE TEST: longs (judge at 80, then 160)", [x for x in rows if x["side"] > 0]), ("  shorts under $5 or $20M a day (judge at 30: cheap_shorts.md)", [x for x in rows if x["side"] < 0 and x.get("thin")]), ("  chance said 55%+", [x for x in rows if x["p"] >= .55]), ("  chance said under 55%", [x for x in rows if x["p"] < .55])):
        test = [x for x in sub if x["id"] in real] if "judge at" in name else sub
        t = trades(test)
        if t:
            out.append(f"  {name}: {t['n']} on {t['days']} days, {t['right']:.0%} right, {t['mean']:+.1f}% each (90% range {t['low']:+.1f} to {t['high']:+.1f})"
                       + (f"; {len(sub) - len(test)} more agreed on do not count: not traded, or in that stock already" if len(sub) > len(test) else ""))
    stopped, lost = sum(bool(r.get("stopped")) for r in all_rows), [r["ticker"] for r in all_rows if r.get("unscored")]
    if stopped or lost:
        out.append(f"  stopped trading: {stopped} scored at the last price" + (f", {len(lost)} without any price left, not scored: {', '.join(lost[-5:])}" if lost else ""))
    for n in LATER:
        for name, side in (("longs", 1), ("shorts", -1)):
            t = trades([x for x in relative(all_rows, f"move{n}") if x["side"] == side])
            if t:
                out.append(f"  {name} both agree, held {n} sessions: {t['n']}, {t['right']:.0%} right, {t['mean']:+.1f}% each ({t['low']:+.1f} to {t['high']:+.1f})")
    return "\n".join(out + cards)
