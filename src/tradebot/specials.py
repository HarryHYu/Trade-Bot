"""Buy a share whose company has just declared a large one-time dividend, 3% to 25% of the price, and hold it to the last day on which a buyer still gets the money.
No model. Read by this very file from the old papers: +1.8% against SPY and IWM in 2009 to June 2017 (48 cases), +3.4% since October 2017 (43); bought only at the close of the first day still
+1.7% and +1.9%. Companies that do it every year pay as well: +2.3% (56 more cases, t 3.0, pass mark written before). Weak points: the way out
was chosen after the older years were seen, a plain five sessions failed there, and only companies that still trade were counted: knowledge/replay/2026-12/kinds_of_news.md."""
from __future__ import annotations

import datetime as dt
import logging
import re
from typing import Any

from . import ledger
from .config import load_yaml
from .db import Item, Thesis, log_decision, rules_todo, select, session, utcnow

log = logging.getLogger(__name__)
SOURCE = "special_dividend"
MONTHS = "January February March April May June July August September October November December".split()
SPECIAL = re.compile(r"special (?:one-time )?(?:cash )?dividend", re.I)
PER = re.compile(r"\$\s?(\d{1,3}(?:\.\d+)?)\s+per\s+(?:common |ordinary )?(?:share|unit|ads)", re.I)
RECORD = re.compile(r"(?:\bof record|record date)[^.;$]{0,140}?\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", re.I)
_no: dict[int, None] = {}      # papers already looked at: they do not change


def _cfg() -> dict[str, Any]:
    return {"enabled": False, "min_pct": 3.0, "max_pct": 25.0, "min_price": 5.0, "min_dollar_volume_usd": 2e6, "max_sessions": 30, "dedupe_days": 45, "max_open": 4,
            "exits": {}} | (load_yaml("strategy.yaml").get(SOURCE) or {})


def parse(text: str, day: dt.date) -> dict[str, Any] | None:
    """{"amount": dollars per share, "record": the day whose holders are paid} from a paper of `day` that declares a special dividend, read as in the test."""
    for m in SPECIAL.finditer(text):
        w = text[max(0, m.start() - 300):m.end() + 300]
        amounts = [float(a) for a in PER.findall(w)]
        if not amounts or not re.search("declared", w, re.I):
            continue
        for r in RECORD.finditer(text[max(0, m.start() - 300):m.end() + 900]):
            month = MONTHS.index(r[1].capitalize()) + 1
            try:
                d = dt.date(int(r[3] or day.year), month, int(r[2]))
                if not r[3] and d < day:
                    d = d.replace(year=day.year + 1)
            except ValueError:
                continue
            if d > day:
                return {"amount": max(amounts), "record": d}
    return None


def leaves(record: dt.date) -> dt.date:
    """The first morning on which a buyer no longer gets the money: since May 2024 the record day itself, or the session before it when the exchange is closed that day."""
    from .market import sessions_later
    while sessions_later(record - dt.timedelta(days=1), 1) != record:
        record -= dt.timedelta(days=1)
    return record


def check(ticker: str, said: dict[str, Any], entry: dt.date) -> tuple[dict[str, Any], str]:
    """The numbers of the rule and why it does not apply ("" when it does)."""
    from . import market
    from .market import sessions_later
    from .readers import _done
    c, b = _cfg(), _done(market.bars(ticker, "3mo"), ticker)
    if len(b) < 25:
        return {}, "short history"
    price, dv = b[-1]["c"], sum(x["c"] * x["v"] for x in b[-20:]) / 20
    out, n = leaves(said["record"]), 0
    while n <= c["max_sessions"] and sessions_later(entry, n) < out:
        n += 1
    k = {"pct": round(100 * said["amount"] / price, 1), "price": price, "dv": round(dv), "sessions": n, "out": out.isoformat()}
    if not c["min_pct"] <= k["pct"] < c["max_pct"]:
        return k, "too small or so large that the share trades with the dividend until it is paid"
    if price < c["min_price"] or dv < c["min_dollar_volume_usd"]:
        return k, "too cheap or too little traded"
    if out <= entry or n > c["max_sessions"]:
        return k, "no session left before the share trades without the dividend, or too many"
    if market.is_fund(ticker):
        return k, "a fund"
    return k, ""


def run() -> list[int]:
    """Between two sessions: special dividends declared since the last opening. Returns ids of new theses."""
    from . import facts, recorder, scan
    from .market import sessions_later
    c, now = _cfg(), scan._now()
    if not c["enabled"] or (last := scan.last_session()) is None:
        return []
    entry = sessions_later(last, 1)
    since = dt.datetime.combine(last, dt.time(9, 25), scan.NY).astimezone(dt.UTC).replace(tzinfo=None)
    with session() as db:
        rows = select(Item).where(Item.source.in_(("sec/8-K", "sec/6-K")), Item.text.ilike("%special%dividend%"))
        read = lambda i: (i.id, ((i.meta or {}).get("ticker") or "").upper(), i.text, i.url, i.published_at or i.observed_at)
        papers = [x for i in db.scalars(rows.where(Item.observed_at >= utcnow() - dt.timedelta(days=7))) if (x := read(i))[1]]
        before = [x for i in db.scalars(rows.where(Item.observed_at >= utcnow() - dt.timedelta(days=75))) if (x := read(i))[1]] if any(p[0] not in _no and p[4] >= since for p in papers) else []
        old = set(db.scalars(select(Thesis.ticker).where(Thesis.security_type == SOURCE, Thesis.opened_at >= utcnow() - dt.timedelta(days=c["dedupe_days"]))))
    made: list[int] = []
    for iid, tk, text, url, at in papers:
        if iid in _no or tk in old or at < since:
            continue
        said = parse(text, now.date())
        if not said or any(t == tk and a < since and (x := parse(w, a.date())) and x["record"] == said["record"] for _, t, w, _, a in before):      # no such dividend, or the same one told again
            _no[iid] = None
            continue
        try:
            k, why = check(tk, said, entry)
        except Exception as e:
            log.info("special dividend check failed for %s: %s", tk, type(e).__name__)
            continue                                       # looked at again on the next pass
        _no[iid] = None
        driver = f"The company declared a special dividend of ${said['amount']:g} a share" + (f", {k['pct']:g}% of the price" if k else "") + f", for holders of {said['record']:%d %B %Y}"
        if why:
            log.info("special dividend of %s not bought: %s %s", tk, why, k)
            continue
        old.add(tk)
        if no := facts.no_buy(tk):
            ledger.reject(tk, "long", SOURCE, f"not buying: {no[0]}", driver)       # still tracked
            continue
        with session() as db:
            th = Thesis(ticker=tk, security_type=SOURCE, direction="long", tier="small", probability=.6, expected_move_pct=4, horizon_days=(leaves(said["record"]) - now.date()).days + 1,
                        checks=[], catalysts=[], driver=driver,
                        mechanism="Buyers who want the payment have until a day everybody can see. Rule counted on 147 cases since 2009; no model opinion.",
                        kill_criteria=["The dividend is withdrawn or the record day moved", "The company sells new shares"],
                        summary=f"{tk}: {driver}. Such shares then did 2.4% better than the market up to the last day with the dividend; seven in ten did better.",
                        evidence=[{"url": url, "note": driver}, {"note": f"${k['dv'] / 1e6:.0f}M traded a day, sold at the opening of {k['out']}, when the desk has the dividend"}],
                        meta={"source": SOURCE, "full_diligence_done": True, "enter": "next_open", "no_prediction": True, "time_stop_days": k["sessions"], "out": leaves(said["record"]).isoformat(), "exits": c["exits"]})
            db.add(th)
            db.flush()
            log_decision(db, "thesis_opened", th.id, tier="small", ticker=tk, summary=th.summary, source=SOURCE)
            rules_todo(db, {th.id: 0})
            made.append(th.id)
        recorder.on_thesis(made[-1])
    while len(_no) > 5000:
        _no.pop(next(iter(_no)))
    return made
