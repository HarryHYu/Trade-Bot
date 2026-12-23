"""Short wild stocks that file to issue new shares. No model: the form type, the size and the daily swing decide.
Evidence (knowledge/replay/2026-12/new_shares.md): against the 15 stocks most alike that day, such stocks fell 3.4% more in the next five
sessions on 490 cases from 2022 to September 2025, a test fixed before the data was fetched, and 5.8% more on the 365 cases since. In
stocks that swing less than 6% a day there is nothing. About four in ten lose, some badly, so positions are small and have a stop."""
from __future__ import annotations

import datetime as dt
import json
import logging
import math
from typing import Any

from .config import load_yaml
from .db import Item, Thesis, kv_get, kv_set, log_decision, select, session, utcnow

log = logging.getLogger(__name__)
FORMS = {"S-1": "registration of new shares", "S-1/A": "amended registration of new shares", "F-1": "registration of new shares",
         "F-1/A": "amended registration of new shares", "S-1MEF": "larger registration of new shares", "S-3": "shelf registration",
         "F-3": "shelf registration", "424B5": "share sale prospectus", "424B4": "share sale prospectus", "POS AM": "amended registration",
         "EFFECT": "registration now effective"}
KEY = "newshares_seen"


def _cfg() -> dict[str, Any]:
    return {"enabled": False, "min_daily_swing_pct": 6.0, "min_dollar_volume_usd": 2e7, "min_price": 5.0, "dedupe_days": 14, "flag_days": 7,
            "max_open": 8, "time_stop_days": 5, "exits": {}} | (load_yaml("strategy.yaml").get("new_shares") or {})


def what(form: str, items: list[str]) -> str | None:
    """Plain words for a filing that brings new shares, or None."""
    if form in FORMS:
        return FORMS[form]
    return "unregistered sale of new shares" if form == "8-K" and "3.02" in (items or []) else None


def _seen(db: Any) -> dict[str, dict[str, Any]]:
    return json.loads(kv_get(db, KEY) or "{}")


def swing(closes: list[float], n: int = 60) -> float:
    """Typical daily move in percent, over the last n sessions, as in the study: single days are capped at 50%."""
    r = [max(-.5, min(.5, b / a - 1)) for a, b in zip(closes[-n - 1:], closes[-n:])]
    return math.sqrt(sum(x * x for x in r) / len(r)) * 100 if len(r) >= n else 0.0


def flag(ticker: str) -> str | None:
    """A sentence when this stock is under the rule now: nobody should be buying it, and the readers should know."""
    with session() as db:
        s = _seen(db).get(ticker.upper())
    if not s or not s.get("wild") or s["at"] < (utcnow() - dt.timedelta(days=_cfg()["flag_days"])).isoformat():
        return None
    return (f"{s['what']} filed {s['filed'][:10]}, in a stock that moves {s['swing']:.0f}% on a normal day: in 855 such cases since 2022 the stock then "
            "fell 3 to 6% more than its lookalikes within five sessions (62-67% of cases)")


def check(ticker: str, filed: dt.datetime) -> dict[str, Any] | None:
    """The numbers the rule needs, or None when the filing is older than the last opening bell (too late to enter as tested)."""
    from . import market
    from .readers import _done
    from .simbroker import fx_to_usd, session_start
    b = market.bars(ticker, "6mo")
    if len(b) < 62:
        return {"wild": False, "why": "short history"}
    bell = session_start(ticker, b[-1]["t"].replace(tzinfo=dt.UTC))
    if bell and filed < bell:
        return None
    b, c = _done(b, ticker), _cfg()
    cl, fx = [x["c"] for x in b], fx_to_usd(ticker)
    s, dv = swing(cl), sum(x["c"] * x["v"] for x in b[-20:]) / 20 * fx
    ok = s >= c["min_daily_swing_pct"] and dv >= c["min_dollar_volume_usd"] and cl[-1] * fx >= c["min_price"]
    if ok and market.is_fund(ticker):
        return {"wild": False, "why": "a fund, not a company"}
    return {"wild": ok, "swing": round(s, 1), "dv": round(dv), "price": round(cl[-1] * fx, 2), "why": "" if ok else "too calm, small or cheap"}


def run() -> list[int]:
    """Look at new-share filings since the last bell. Returns ids of new theses."""
    c = _cfg()
    if not c["enabled"]:
        return []
    now, made = utcnow(), []
    with session() as db:
        seen = {k: v for k, v in _seen(db).items() if v["at"] >= (now - dt.timedelta(days=c["dedupe_days"])).isoformat()}
        rows = [(i.id, i.meta["ticker"].upper(), i.meta["form"], i.meta.get("items") or [], i.published_at or i.observed_at, i.url) for i in
                db.scalars(select(Item).where(Item.source.startswith("sec/"), Item.observed_at >= now - dt.timedelta(days=4)).order_by(Item.id))
                if (i.meta or {}).get("ticker") and what((i.meta or {}).get("form", ""), (i.meta or {}).get("items") or [])]
    for iid, tk, form, items, filed, url in rows:
        if tk in seen:
            continue
        try:
            k = check(tk, filed)
        except Exception as e:
            log.info("new-shares check failed for %s: %s", tk, type(e).__name__)
            continue      # looked at again on the next pass
        if k is None:
            continue
        seen[tk] = k | {"at": now.isoformat(), "filed": filed.isoformat(), "what": f"{form} ({what(form, items)})"}
        with session() as db:
            kv_set(db, KEY, json.dumps(seen))
        if not k["wild"]:
            continue
        with session() as db:
            th = Thesis(ticker=tk, security_type="new shares", direction="short", tier="small", probability=.62, expected_move_pct=4,
                        horizon_days=7, checks=[], catalysts=[], driver=f"Files to issue new shares: {form}, {what(form, items)}",
                        mechanism=f"New supply in a stock that swings {k['swing']:.0f}% a day. Rule tested on 855 cases since 2022; no model opinion.",
                        kill_criteria=["The offering is withdrawn"], summary=f"{tk} filed {form} on {filed:%Y-%m-%d}. Stocks this wild then fell 3 to 6% more than "
                        "their lookalikes over five sessions.", evidence=[{"url": url, "note": json.dumps(k)}],
                        meta={"source": "new_shares", "item_id": iid, "full_diligence_done": True, "enter": "next_open", "no_prediction": True,
                              "time_stop_days": c["time_stop_days"], "exits": c["exits"]})
            db.add(th)
            db.flush()
            log_decision(db, "thesis_opened", th.id, tier="small", ticker=tk, summary=th.summary, source="new_shares")
            made.append(th.id)
        from . import recorder
        recorder.on_thesis(made[-1])
    with session() as db:
        kv_set(db, KEY, json.dumps(seen))
    return made
