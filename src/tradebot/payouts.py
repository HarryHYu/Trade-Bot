"""Short a share on the first morning on which a buyer no longer gets a large dividend, for five sessions. No model.
Who wanted the payment sells once it is safe, and for a week nobody new has a reason to come. Against SPY and IWM -1.1% in five sessions in 2004 to September 2017 (1,222 cases, t -6.4, pass mark written
before a price was loaded) and -1.0% since (1,355, where it was seen first); Australia -0.85% (1,178, t -6.1); the same in lenders, property and ordinary companies. Not in foreign companies, not in Hong Kong or
the Nordic countries, and not at the turn of the year (200 cases, +0.3%): knowledge/replay/2026-12/after_payout.md. Small and frequent.
It is only written down (`trade: false`), no order: with the days the bot can find by itself (503 of 863 cases, 2018 to June 2025) -1.25%, but only -0.25% without the 5% best cases, asked for -0.4%, and -0.5% since 2022.
The day is known from the company's own paper, or from its habit: whoever paid three times running on the last session of a quarter does it again (90% right since June 2024)."""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
from collections import Counter
from pathlib import Path
from typing import Any

from . import borrow, ledger
from .config import get_settings, load_yaml
from .db import Item, Proposal, Thesis, kv_get, kv_set, log_decision, rules_todo, select, session, utcnow

log = logging.getLogger(__name__)
SOURCE, KEY = "after_payout", "payouts_known"

# ---------- reading a company's paper ----------
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
_DAY = re.compile(r"\b(" + "|".join(MONTHS) + r")[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?!\d)(?:\s*,?\s+(\d{4}))?", re.I)
_RECORD = re.compile(r"\b(?:of record|record date|record holders|ex-dividend)", re.I)
_AMOUNT = re.compile(r"(?:\$|US\$|USD)\s?(\d{1,3}(?:\.\d+)?)(?!\d|,\d|\s*(?:million|billion|thousand))", re.I)
_EACH = re.compile(r"\s*(?:in cash\s*)?(?:cash dividend\s*)?(?:per|a|/|on each|for each|dividend|cash dividend|quarterly|monthly|special)\b", re.I)
_NOT_THIS = re.compile(r"preferred|preference|series [a-z]\b(?! common)|class b|depositary share|per warrant|aggregate|book value|net asset value|net investment income|earnings per|par value|closing price|"
                       r"annuali[sz]ed|previous|compared|cumulative", re.I)
_NOT_AFTER = re.compile(r"(?:[^.;,$]|\.(?=\d)){0,45}\b(?:preferred|preference|class b|series [a-z]\b(?! common)|warrant)", re.I)
_EXTRA = re.compile(r"special|supplemental|additional|extra\b|variable|spillover|one-time", re.I)
_PAID = re.compile(r"dividend|distribution", re.I)


def _days(text: str, day: dt.date) -> list[dt.date]:
    out = []
    for m in _DAY.finditer(text):
        try:
            x = dt.date(int(m[3] or day.year), MONTHS.index(m[1][:3].capitalize()) + 1, int(m[2]))
            if not m[3] and x < day - dt.timedelta(days=5):
                x = x.replace(year=day.year + 1)
        except ValueError:
            continue
        if day <= x <= day + dt.timedelta(days=110):
            out.append(x)
    return out


def parse(text: str, day: dt.date) -> dict[str, float]:
    """{record day: dollars a common share} of the dividends still to come that a paper of `day` tells of."""
    text = re.sub(r"[\u200b\xa0\s]+", " ", text)
    said: dict[dt.date, list[float]] = {}
    for r in _RECORD.finditer(text):
        near = _days(text[r.start():r.end() + 150], day) or _days(text[max(0, r.start() - 60):r.start()], day)[-1:]
        if not near:
            continue
        a = max(0, r.start() - 520)
        w, end, got = text[a:r.start() + 260], r.start() - a, []
        for m in _AMOUNT.finditer(w):
            before, after = w[max(0, m.start() - 90):m.start()], w[m.end():m.end() + 75]
            if not _EACH.match(after) or _NOT_THIS.search(before[-60:]) or _NOT_AFTER.match(after) or re.search(r"(?:from|versus|than|over)\s*$", before) or not _PAID.search(before + after):
                continue
            got.append((m.start(), float(m[1]), bool(_EXTRA.search(before[-60:] + after[:45]))))
        if not got:
            continue
        # One sentence may name the usual dividend and an extra one: the same holders get both.
        close = [g for g in got if g[0] < end] or got
        close = [g for g in close if close[-1][0] - g[0] < 260]
        usual, extra, all_ = [g[1] for g in close if not g[2]], {g[1] for g in close if g[2]}, {g[1] for g in close}
        total = next((x for x in all_ if len(all_) > 2 and abs(sum(all_) - 2 * x) < .006), None)      # "dividends totaling $0.50: a base dividend of $0.43 and a supplemental one of $0.07"
        said.setdefault(near[0], []).append(round(total or (max(usual) if extra and usual else usual[-1] if usual else 0) + sum(extra), 4))
    return {d.isoformat(): Counter(v).most_common(1)[0][0] for d, v in said.items()}


# ---------- which share loses its dividend tomorrow ----------
def _cfg() -> dict[str, Any]:
    return {"enabled": False, "trade": False, "min_pct": 2.5, "max_pct": 25.0, "min_price": 5.0, "min_dollar_volume_usd": 5e6, "time_stop_days": 5, "max_borrow_fee_pct": 20, "max_open": 8,
            "not_from": "12-26", "not_until": "01-03", "exits": {}} | (load_yaml("strategy.yaml").get(SOURCE) or {})


def _told() -> dict[str, dict[str, list[Any]]]:
    """{ticker: {record day: [dollars a share, link]}} from the companies' papers, kept in the database, for the paper comes weeks before the day."""
    with session() as db:
        kept = json.loads(kv_get(db, KEY) or "{}")
        last, known = kept.get("last", 0), kept.get("known", {})
        rows = db.execute(select(Item.id, Item.meta, Item.url).where(Item.source == "sec/8-K", Item.id > last).order_by(Item.id)).all()
        for iid, meta, url in rows:
            last = iid
            for day, amount in ((meta or {}).get("payouts") or {}).items():
                known.setdefault(meta["ticker"].upper(), {})[day] = [amount, url]       # the later paper is right
        old = (utcnow() - dt.timedelta(days=5)).date().isoformat()
        known = {t: d for t, v in known.items() if (d := {k: x for k, x in v.items() if k >= old})}
        if rows:
            kv_set(db, KEY, json.dumps({"last": last, "known": known}))
    return known


def habit(ticker: str, day: dt.date) -> float | None:
    """The dividend this share should lose on `day`, the last session of a month, because it did so the last three times, three months apart. None when it has no such habit."""
    from . import market
    from .market import sessions_later
    res = market.chart(ticker, range="1y", interval="1d", events="div")
    off = (res.get("meta") or {}).get("gmtoffset") or 0
    paid = sorted((dt.datetime.fromtimestamp(e["date"] + off, dt.UTC).date(), e["amount"]) for e in ((res.get("events") or {}).get("dividends") or {}).values() if e.get("amount"))[-3:]
    months = [d.year * 12 + d.month for d, _ in paid] + [day.year * 12 + day.month]
    if len(paid) < 3 or any(b - a != 3 for a, b in zip(months, months[1:])) or any(sessions_later(d, 1).month == d.month for d, _ in paid):
        return None
    return paid[-1][1]


def _by_habit(day: dt.date) -> dict[str, list[Any]]:
    from .market import sessions_later
    out: dict[str, list[Any]] = {}
    if sessions_later(day, 1).month == day.month:
        return out
    try:
        payers = json.loads((Path(get_settings().knowledge_dir) / "payers.json").read_text())["last_session_of_the_quarter"]
    except (OSError, ValueError, KeyError):
        return out
    for t in payers:
        try:
            if amount := habit(t, day):
                out[t] = [amount, ""]
        except Exception as e:
            log.info("no dividends of %s: %s", t, type(e).__name__)
    return out


_seen: dict[str, Any] = {"day": None, "habit": {}, "done": set()}


def check(ticker: str, amount: float) -> tuple[dict[str, Any], str]:
    """The numbers of the rule and why it does not apply ("" when it does)."""
    from . import market
    from .readers import _done
    c, b = _cfg(), _done(market.bars(ticker, "3mo"), ticker)
    if len(b) < 25:
        return {}, "short history"
    price, dv = b[-1]["c"], sum(x["c"] * x["v"] for x in b[-20:]) / 20
    k = {"pct": round(100 * amount / price, 1), "price": price, "dv": round(dv)}
    if not c["min_pct"] <= k["pct"] < c["max_pct"]:
        return k, "small"                       # nearly all of them: not worth a line
    if price < c["min_price"] or dv < c["min_dollar_volume_usd"]:
        return k, "too cheap or too little traded"
    return k, "a fund" if market.is_fund(ticker) else ""


def _only_paper(tk: str) -> str:
    fee = borrow.look(tk)
    return "only written down: behind by 1.25% in the last test, but by no more than 0.25% without the few best cases" + (f"; lending costs {fee[0]:g}% a year" if fee else "")


def run() -> list[int]:
    """Between two sessions: who trades without a large dividend at the next opening? Returns ids of new theses."""
    from . import recorder, scan
    from .market import sessions_later
    from .specials import leaves
    c = _cfg()
    if not c["enabled"] or (last := scan.last_session()) is None:
        return []
    entry, told = sessions_later(last, 1), _told()
    if f"{entry:%m-%d}" >= c["not_from"] or f"{entry:%m-%d}" <= c["not_until"]:
        return []
    if _seen["day"] != entry:
        _seen.update(day=entry, habit=_by_habit(entry), done=set())
    due = {t: (*v, True) for t, v in _seen["habit"].items()}
    due |= {t: (*x, False) for t, v in told.items() for d, x in v.items() if leaves(dt.date.fromisoformat(d)) == entry}      # its own paper knows better than its habit
    due = {t: v for t, v in due.items() if t not in _seen["done"]}
    if not due:
        return []
    with session() as db:
        since = utcnow() - dt.timedelta(days=20)
        old = set(db.scalars(select(Thesis.ticker).where(Thesis.security_type == SOURCE, Thesis.opened_at >= since)))
        ours = set(db.scalars(select(Proposal.symbol).where(Proposal.state.in_(("proposed", "approved", "submitted", "filled")))))
    found = []
    for tk, (amount, url, by_habit) in due.items():
        if tk in old:
            _seen["done"].add(tk)
            continue
        try:
            k, why = check(tk, amount)
        except Exception as e:
            log.info("payout check failed for %s: %s", tk, type(e).__name__)
            continue                                       # looked at again on the next pass
        if not why and borrow.look(tk) is None:
            continue                                       # Interactive Brokers did not answer
        _seen["done"].add(tk)
        if why != "small":
            found.append((tk, amount, url, by_habit, k, why or ("we hold it" if tk in ours else borrow.problem(tk, c["max_borrow_fee_pct"])) or ("" if c["trade"] else _only_paper(tk))))
    made: list[int] = []
    for tk, amount, url, by_habit, k, why in sorted(found, key=lambda x: -x[4].get("pct", 0)):        # the largest first, for there are only so many places
        driver = f"From {entry:%d %B %Y} a buyer no longer gets the dividend of ${amount:g} a share" + (f", {k['pct']:g}% of the price" if k else "")
        if why:
            if ledger.reject(tk, "short", SOURCE, why, driver, ex_day=entry.isoformat(), dividend=amount) is None:       # still tracked
                _seen["done"].discard(tk)                         # no price just now: on the next pass
            continue
        with session() as db:
            th = Thesis(ticker=tk, security_type=SOURCE, direction="short", tier="small", probability=.6, expected_move_pct=4, horizon_days=8, checks=[], catalysts=[], driver=driver,
                        mechanism="Who wanted the payment sells once it is safe, and for a week nobody new has a reason to come. Rule counted on 2,577 cases since 2004; no model opinion.",
                        kill_criteria=["The dividend day was moved"], summary=f"{tk}: {driver}. Such shares then did about 1% worse than the market in five sessions, six in ten did worse.",
                        evidence=[{"url": url, "note": driver} if url else {"note": f"{driver}: it did so on the last session of the last three quarters"},
                                  {"note": f"${k['dv'] / 1e6:.0f}M traded a day, bought back after {c['time_stop_days']} sessions"}],
                        meta={"source": SOURCE, "full_diligence_done": True, "enter": "next_open", "no_prediction": True, "time_stop_days": c["time_stop_days"], "exits": c["exits"],
                              "max_borrow_fee_pct": c["max_borrow_fee_pct"], "by_habit": by_habit})
            db.add(th)
            db.flush()
            log_decision(db, "thesis_opened", th.id, tier="small", ticker=tk, summary=th.summary, source=SOURCE)
            rules_todo(db, {th.id: 0})
            made.append(th.id)
        recorder.on_thesis(made[-1])
    return made
