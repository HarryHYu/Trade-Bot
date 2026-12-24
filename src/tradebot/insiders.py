"""Buy after directors and officers paid up: $100,000+ of their own company's shares in the market, reported on one day, after the stock had already risen 20%+ in 60 sessions.
No model. Rule fixed on 2015 to 2021 before 2022 to 2026 were opened: +2.5% against similar stocks in 20 sessions (173, t 2.0), +3.9% since October 2025 (87). Against the index it
made nothing in 2022 to 2025, so it is small, and a counterweight to the shorts in the same kind of stock: knowledge/replay/2026-12/insiders.md."""
from __future__ import annotations

import datetime as dt
import logging
import re
from collections import defaultdict
from typing import Any
from zoneinfo import ZoneInfo

from . import ledger
from .config import load_yaml
from .db import Item, Thesis, log_decision, rules_todo, select, session, utcnow

log = logging.getLogger(__name__)
NY = ZoneInfo("America/New_York")
_no: dict[tuple[str, dt.date], float] = {}      # looked at and not wild, liquid or risen enough: (stock, filing day) -> dollars bought then


def _cfg() -> dict[str, Any]:
    return {"enabled": False, "min_usd": 100_000, "min_rise_pct": 20.0, "min_daily_swing_pct": 3.0, "min_dollar_volume_usd": 2e6, "max_dollar_volume_usd": 5e7, "min_price": 1.0,
            "dedupe_days": 28, "max_open": 6, "time_stop_days": 20, "exits": {}} | (load_yaml("strategy.yaml").get("insiders") or {})


def parse(xml: str) -> dict[str, Any] | None:
    """Open-market purchases (code P) in one Form 4: {usd, shares, price, inside (a director or officer), traded (last day)}."""
    val = lambda s, tag: (re.search(rf"<{tag}>\s*(?:<value>)?\s*([^<]+)", s) or [None, ""])[1].strip()
    usd = shares = 0.0
    last = ""
    for tx in re.findall(r"<nonDerivativeTransaction>.*?</nonDerivativeTransaction>", xml, re.S):
        try:
            n, p = float(val(tx, "transactionShares")), float(val(tx, "transactionPricePerShare"))
        except ValueError:
            continue
        if val(tx, "transactionCode") == "P" and n > 0 and p > 0:
            usd, shares, last = usd + n * p, shares + n, max(last, val(tx, "transactionDate")[:10])
    if not usd:
        return None
    yes = lambda tag: any(v in ("1", "true") for v in re.findall(rf"<{tag}>\s*(\w+)", xml))
    return {"usd": round(usd), "shares": shares, "price": round(usd / shares, 4), "inside": yes("isDirector") or yes("isOfficer"), "traded": last}


def _filed_on(at: dt.datetime) -> dt.date:
    return at.replace(tzinfo=dt.UTC).astimezone(NY).date()


def check(ticker: str) -> tuple[dict[str, Any] | None, str]:
    """The numbers of the rule and why it does not apply ("" when it does)."""
    from . import market
    from .newshares import swing
    from .readers import _done
    c, b = _cfg(), _done(market.bars(ticker, "6mo"), ticker)
    if len(b) < 62:
        return None, "short history"
    cl, dv = [x["c"] for x in b], sum(x["c"] * x["v"] for x in b[-20:]) / 20
    k = {"rise": round((cl[-1] / cl[-61] - 1) * 100, 1), "swing": round(swing(cl), 1), "dv": round(dv), "price": cl[-1]}
    if k["rise"] < c["min_rise_pct"] or k["swing"] < c["min_daily_swing_pct"] or not c["min_dollar_volume_usd"] <= dv < c["max_dollar_volume_usd"] or cl[-1] < c["min_price"]:
        return k, "not risen enough, too calm, too small or too large"
    if market.is_fund(ticker):
        return k, "a fund"
    return k, ""


def run() -> list[int]:
    """Between two sessions: the purchases reported since the last one. The reports of a day count together, and the day must be over: the SEC takes filings until
    ten in the evening, and the bans on halted stocks and on companies filing for new shares arrive until then too. Returns ids of new theses."""
    from . import facts, recorder, scan
    c, now = _cfg(), scan._now()
    if not c["enabled"] or (last := scan.last_session()) is None:
        return []
    until = now.date() if now.time() >= dt.time(22, 15) else now.date() - dt.timedelta(days=1)
    day: dict[tuple[str, dt.date], list[dict[str, Any]]] = defaultdict(list)
    with session() as db:
        for i in db.scalars(select(Item).where(Item.source == "sec/4", Item.observed_at >= utcnow() - dt.timedelta(days=7))):
            m, at = i.meta or {}, i.published_at or i.observed_at
            t, d = m.get("trade"), _filed_on(at)
            if t and t["inside"] and last <= d <= until and t["traded"] >= (d - dt.timedelta(days=10)).isoformat():
                day[m["ticker"].upper(), d].append(t | {"url": i.url})
        old = set(db.scalars(select(Thesis.ticker).where(Thesis.security_type == "insiders", Thesis.opened_at >= utcnow() - dt.timedelta(days=c["dedupe_days"]))))
    made: list[int] = []
    for (tk, d), rows in sorted(day.items(), key=lambda x: (x[0][1], x[0][0])):
        usd = sum(r["usd"] for r in rows)
        if usd < c["min_usd"] or tk in old or _no.get((tk, d), 0) >= usd:
            continue
        try:
            k, why = check(tk)
        except Exception as e:
            log.info("insider check failed for %s: %s", tk, type(e).__name__)
            continue                                       # looked at again on the next pass
        near = [] if why else [r for r in rows if .5 < r["price"] / k["price"] < 2]        # not a private placement or another class of shares
        if sum(r["usd"] for r in near) < c["min_usd"]:
            _no[tk, d] = usd
            continue
        rows, usd = near, sum(r["usd"] for r in near)
        price = usd / sum(r["shares"] for r in rows)
        old.add(tk)
        driver = f"Directors or officers bought ${usd:,.0f} at about ${price:,.2f} after a rise of {k['rise']:.0f}% in 60 sessions"
        if no := facts.no_buy(tk):
            _no[tk, d] = usd
            ledger.reject(tk, "long", "insiders", f"not buying: {no[0]}", driver)       # still tracked
            continue
        with session() as db:
            th = Thesis(ticker=tk, security_type="insiders", direction="long", tier="small", probability=.52, expected_move_pct=5, horizon_days=28, checks=[], catalysts=[], driver=driver,
                        mechanism="People who know the business pay more after the price has gone up. Rule tested on 406 cases since 2015; no model opinion.",
                        kill_criteria=["The company sells new shares", "The buyers sell again"],
                        summary=f"{tk}: {driver}. Such stocks then did 2.5 to 7% better than similar ones over 20 sessions, a few large winners making most of it.",
                        evidence=[{"url": r["url"], "note": f"${r['usd']:,} on {r['traded']}"} for r in rows[:5]] + [{"note": f"swing {k['swing']:.1f}% a day, ${k['dv'] / 1e6:.0f}M traded a day"}],
                        meta={"source": "insiders", "full_diligence_done": True, "enter": "next_open", "no_prediction": True, "time_stop_days": c["time_stop_days"], "exits": c["exits"]})
            db.add(th)
            db.flush()
            log_decision(db, "thesis_opened", th.id, tier="small", ticker=tk, summary=th.summary, source="insiders")
            rules_todo(db, {th.id: 0})
            made.append(th.id)
        recorder.on_thesis(made[-1])
    while len(_no) > 5000:
        _no.pop(next(iter(_no)))
    return made
