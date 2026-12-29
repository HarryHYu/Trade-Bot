"""Writes what the bot does into the paper ledger, so every idea, call and trade is scored later.
- a new thesis -> a lead (with our stance) and a probability prediction that resolves itself from prices
- a fill -> an open ledger trade (the bot manages its exits)
- an exit -> the ledger trade is closed
Prices go into the ledger in the security's own currency, the same as its Yahoo history. Nothing here may break trading:
every hook swallows and logs its own errors."""
from __future__ import annotations

import datetime as dt
import logging
import re
from typing import Any

from . import ledger

log = logging.getLogger(__name__)
CONVICTION = {"watch": 1, "small": 2, "standard": 3, "big": 4}


def _fx(symbol: str) -> float:
    try:
        from .config import get_settings
        if get_settings().broker == "sim":
            from .simbroker import fx_to_usd
            return fx_to_usd(symbol)
    except Exception:
        log.exception("fx lookup failed for %s", symbol)
    return 1.0


def _safe(fn):
    def run(*a: Any, **k: Any) -> Any:
        try:
            return fn(*a, **k)
        except Exception:
            log.exception("ledger hook %s failed", fn.__name__)
            return None
    return run


def _written() -> set[int | None]:
    """The theses that have their line; an order the desk refused has one of its own with the same number."""
    return {r.get("thesis_id") for r in ledger.load("leads") if r["stance"] != "rejected"}


@_safe
def on_thesis(thesis_id: int) -> None:
    from .db import Thesis, session
    with session() as db:
        th = db.get(Thesis, thesis_id)
        t = dict(ticker=th.ticker, tier=th.tier, direction=th.direction, driver=th.driver, p=th.probability,
                 move=th.expected_move_pct, horizon=th.horizon_days, source=(th.meta or {}).get("source", "opus"),
                 claim=(th.meta or {}).get("claim") or {}, quiet=(th.meta or {}).get("no_prediction"))      # a rule has a hit rate, not a forecast for each stock; the readers' chances are of beating the index (scoreboard.py)
    if thesis_id in _written():                          # by the opener or by catch_up, whichever came first
        return
    today = ledger._today()
    ref = ledger.last_close(t["ticker"])[1]
    long = t["direction"] == "long"
    stance = ("long" if long else "short") if t["tier"] in ("small", "standard", "big") else ("watch_long" if long else "watch_short")
    ledger.add_lead(t["ticker"], stance, today, t["driver"][:240], acted=False, ref=ref, thesis_id=thesis_id, tier=t["tier"],
                    source=t["source"], confidence=t["p"], **t["claim"])
    if t["p"] and t["move"] and not t["quiet"]:
        days = max(t["horizon"] or 14, 1)                              # calendar days
        ledger.predict(t["ticker"], f"{'Rises' if long else 'Falls'} {abs(t['move']):.0f}% within {days} days "
                       f"(thesis #{thesis_id}, {t['tier']})", "probability",
                       (dt.date.today() + dt.timedelta(days=days)).isoformat(), probability=round(t["p"], 3),
                       auto={"symbol": t["ticker"], "op": "move_pct_ge" if long else "move_pct_le",
                             "level": abs(t["move"]), "ref": ref, "mode": "any"},
                       thesis_id=thesis_id)


@_safe
def on_report_moved(thesis_id: int, before: dt.date, after: dt.date | None) -> None:
    """The company puts its report on another day: our promise about it moves along, or it would be judged on a day without a report. None: the bet was withdrawn and is made again with a promise of its own."""
    with ledger.LOCK:
        rows = ledger.load("leads")
        mine = [r for r in rows if r.get("thesis_id") == thesis_id and r.get("by") and not r.get("judgement")]
        for r in mine:
            r["by"] = after.isoformat() if after else ""
            r["should"] = r["should"].replace(before.isoformat(), r["by"] or before.isoformat())
            r.pop("seen", None)
        if mine:
            ledger.save("leads", rows)
        forecasts = ledger.load("predictions")
        open_ = [p for p in forecasts if p.get("thesis_id") == thesis_id and p["status"] == "open"]
        for p in open_:                                          # its forecast of the price too: it moves along, or the new bet writes its own
            if after:
                p["resolve_by"] = (dt.date.fromisoformat(p["resolve_by"]) + (after - before)).isoformat()
                p["question"] = re.sub(r"within \d+ days", f"within {(dt.date.fromisoformat(p['resolve_by']) - dt.date.fromisoformat(p['made'][:10])).days} days", p["question"])
            else:
                p["status"] = "withdrawn"
        if open_:
            ledger.save("predictions", forecasts)


_tries: dict[int, int] = {}


@_safe
def catch_up() -> None:
    """An idea whose price was missing at the moment it was opened is written down a little later instead of never."""
    from sqlalchemy import select

    from .db import Proposal, Thesis, session, utcnow
    now = utcnow()                                       # the first minutes belong to whoever opened it: it must not be written down twice
    with session() as db:
        new = dict(db.execute(select(Thesis.id, Thesis.ticker).where(Thesis.opened_at.between(now - dt.timedelta(days=1), now - dt.timedelta(minutes=10)))).all())
        filled = set(db.scalars(select(Proposal.thesis_id).where(Proposal.thesis_id.in_(new), Proposal.role == "main", Proposal.fill_price.is_not(None))))
    have = _written() if new else set()
    for i, ticker in new.items():
        if i in have or _tries.get(i, 0) >= 6:           # a second case of the same stock is not written down at all: not asked for ever
            continue
        try:
            ledger.last_close(ticker)
        except Exception:                                # still no price, or a name that is no ticker
            continue
        _tries[i] = _tries.get(i, 0) + 1
        on_thesis(i)
        if i in filled:
            ledger.update("leads", {"thesis_id": i}, acted=True)


@_safe
def on_fill(proposal_id: int) -> None:
    from .db import Proposal, Thesis, session, utcnow
    with session() as db:
        p = db.get(Proposal, proposal_id)
        if p.role != "main" or not p.fill_price:
            return
        th = db.get(Thesis, p.thesis_id) if p.thesis_id else None
        row = dict(symbol=p.symbol, side="long" if p.side == "buy" else "short", fill=p.fill_price, stop=p.stop_price,
                   tp=p.take_profit, notional=p.notional or 0, rationale=p.rationale or "", tier=th.tier if th else "small",
                   thesis_id=p.thesis_id, day=ledger.session_day(p.symbol, p.filled_at or utcnow()).isoformat())
    k = _fx(row["symbol"])
    ledger.open_trade(row["symbol"], row["side"], entry=row["fill"] / k, stop=(row["stop"] / k) if row["stop"] else None,
                      target=(row["tp"] / k) if row["tp"] else None, thesis=row["rationale"][:300],
                      conviction=CONVICTION.get(row["tier"], 2), notional=round(row["notional"], 2), time_stop_days=0,
                      tags=[row["tier"], "bot"], opened=row["day"], managed_by="bot", proposal_id=proposal_id, thesis_id=row["thesis_id"])
    if row["thesis_id"]:
        ledger.update("leads", {"thesis_id": row["thesis_id"]}, acted=True)


@_safe
def on_close(proposal_id: int) -> None:
    from .db import Proposal, session, utcnow
    with session() as db:
        p = db.get(Proposal, proposal_id)
        exit_px, reason, symbol = p.exit_price, p.exit_reason or "closed", p.symbol
        day = ledger.session_day(symbol, p.closed_at or utcnow()).isoformat()
    match = [t for t in ledger.load("trades") if t.get("proposal_id") == proposal_id and t["status"] == "open"]
    for t in match:
        price = (exit_px / _fx(symbol)) if exit_px else None
        ledger.close_trade(t["id"], price, reason, day)


@_safe
def on_earnings_call(prediction_id: int) -> None:
    """Earnings protocol made its call: record each KPI range and the expected reaction as ledger predictions."""
    from .db import Prediction, session
    with session() as db:
        p = db.get(Prediction, prediction_id)
        sym, event, pay = p.ticker, p.event_date, p.payload or {}
    resolve_by = (event + dt.timedelta(days=3)).isoformat()
    for k in pay.get("kpis", []):
        if k.get("ours_low") is None or k.get("ours_high") is None:
            continue
        ledger.predict(sym, f"{k['name']} ({event} report)", "range", resolve_by, low=k["ours_low"], high=k["ours_high"],
                       point=k.get("ours_mid"), consensus=k.get("consensus"), earnings_prediction_id=prediction_id,
                       kpi=k["name"], source="opus")
    if pay.get("expected_reaction_pct"):
        ledger.predict(sym, f"Stock reaction to {event} report", "direction", resolve_by,
                       direction="up" if pay["expected_reaction_pct"] > 0 else "down",
                       earnings_prediction_id=prediction_id, kpi="_reaction", source="opus")


@_safe
def on_earnings_scored(prediction_id: int) -> None:
    from .db import Prediction, session
    with session() as db:
        p = db.get(Prediction, prediction_id)
        actual = p.actual or {}
    for row in [r for r in ledger.load("predictions")
                if r.get("earnings_prediction_id") == prediction_id and r["status"] == "open"]:
        if row.get("kpi") == "_reaction":
            if actual.get("reaction_pct") is not None:
                ledger.resolve(row["id"], actual=actual["reaction_pct"], outcome="up" if actual["reaction_pct"] > 0 else "down")
        elif row.get("kpi") in (actual.get("kpis") or {}):
            ledger.resolve(row["id"], actual=actual["kpis"][row["kpi"]])
