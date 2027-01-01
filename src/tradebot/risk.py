"""Sizing and hard limits. Pure code: no model involved."""
from __future__ import annotations

import datetime as dt
import math
import re
import statistics
from dataclasses import dataclass
from typing import Any

from .config import load_yaml


@dataclass
class Sizing:
    qty: float
    stop: float
    take_profit: float
    risk_usd: float
    notional: float
    reasons: list[str]


def atr_pct(bars: list[dict[str, Any]], n: int = 20) -> float:
    if len(bars) < n + 1:
        return 0.05
    trs = []
    for prev, b in zip(bars[-n - 1:-1], bars[-n:]):
        trs.append(max(b["h"] - b["l"], abs(b["h"] - prev["c"]), abs(b["l"] - prev["c"])) / b["c"])
    return statistics.mean(trs)


def size(tier: str, direction: str, price: float, equity: float, bars: list[dict[str, Any]],
         expected_move_pct: float, exits: dict[str, Any] | None = None) -> Sizing | None:
    r = load_yaml("risk.yaml")
    st = load_yaml("strategy.yaml") | (exits or {})
    a = atr_pct(bars)
    stop_dist = (st["stop_pct"] / 100 if st.get("stop_pct") else max(st.get("stop_atr_mult", 1.5) * a, 0.02)) * price
    small = equity < r.get("small_account_below_usd", 2000)
    risk_pct = r.get("small_account_risk_per_trade_pct", 5.0) if small else r["max_risk_per_trade_pct"]
    risk_usd = equity * risk_pct / 100 * min(st.get("risk_multiplier") or r["tier_risk_multiplier"].get(tier, 0), max(r["tier_risk_multiplier"].values()))
    if risk_usd <= 0:
        return None
    # Fractional shares for the small account and wherever risk.yaml allows them (the simulator): otherwise a $10k account
    # cannot take a small position in any stock whose stop distance is more than $25 (MU was blocked this way).
    fractional = small or r.get("fractional_shares", False)
    rnd = (lambda q: math.floor(q * 1000) / 1000) if fractional else math.floor
    qty = rnd(risk_usd / stop_dist)
    reasons = ["small-account mode: fractional, long only, no hedge"] if small else []
    cap = equity * min(r.get("small_account_max_position_pct" if small else "max_position_pct", r["max_position_pct"]), (exits or {}).get("max_position_pct", 100)) / 100
    if qty * price > cap:
        qty = rnd(cap / price)
        reasons.append("capped by max position size")
    if qty <= 0 or qty * price < (1 if small else 20 if fractional else price):
        return None
    sign = 1 if direction == "long" else -1
    stop = price - sign * stop_dist
    tp = price + sign * price * max(expected_move_pct / 100, st.get("target_r_min", 2.0) * stop_dist / price)
    tp = max(tp, price * .02)      # a short cannot make more than 100%
    return Sizing(qty, stop, tp, qty * stop_dist, qty * price, reasons)


def check_portfolio(symbol: str, notional: float, equity: float, positions: list[dict[str, Any]],
                    day_pnl_pct: float, tier: str, direction: str = "long") -> list[str]:
    """Returns violations. Empty list means allowed."""
    r = load_yaml("risk.yaml")
    v = []
    if not re.match(r["allowed_symbols_regex"], symbol):
        v.append(f"symbol {symbol} not allowed")
    if day_pnl_pct <= -r["daily_loss_halt_pct"]:
        v.append("daily loss halt active")
    if len(positions) >= r["max_open_positions"]:
        v.append("max open positions")
    gross = sum(abs(float(p["market_value"])) for p in positions)
    if (gross + notional) / equity * 100 > r["max_gross_exposure_pct"]:
        v.append("gross exposure cap")
    small = equity < r.get("small_account_below_usd", 2000)
    if small and direction == "short":
        v.append("small account: shorting not allowed")
    cash_after = equity - gross - notional
    powder = r.get("small_account_dry_powder_pct", 10) if small else r["dry_powder_pct"]
    if tier != "big" and cash_after / equity * 100 < powder:
        v.append("would dip into dry powder reserve (big tier only)")
    return v


def same_theme(a: str, b: str) -> bool:
    """Do two of the readers' free-text theme labels describe the same bet? Half their words in common, or one of the few clusters that
    move together whatever the angle. Words about the kind of event ('earnings beat') say nothing about the bet."""
    skip = {"single", "company", "the", "and", "stock", "stocks", "general", "default", "in", "of", "on", "to", "beat", "beats", "raise", "raises",
            "miss", "cut", "earnings", "results", "guidance", "drift", "rebound", "recovery", "relief", "post", "quarter"}
    cluster = {"ai", "crypto", "bitcoin", "btc", "hormuz", "tanker", "tankers", "gold", "uranium", "quantum"}
    x, y = (set(re.findall(r"[a-z]{2,}", (s or "").lower())) - skip for s in (a, b))
    return bool(x & y & cluster) or (bool(x and y) and len(x & y) / len(x | y) >= 0.5)


def tax_selling(direction: str, text: str) -> bool:
    """Does this buy wait for the end of the year's tax selling? In the last week of 2026, 18 of the readers' 31 votes to buy said so, under labels as different as "activist turnaround" and
    "AI data center financing": one bet, five trades. Our count finds little in it, and nothing for shares that are not down for the year (config/counted.yaml, year_end_*)."""
    return direction == "long" and bool(re.search(r"(?i)\btax[- ]?(loss|sell)|\byear[- ]end sell", text or ""))


def chasing(direction: str, bars: list[dict[str, Any]], price: float, limit_pct: float, sessions: int = 5, wild_pct: float | None = None) -> str | None:
    """Buying right after a huge jump loses money. Over the next week, against similar stocks, June 2021 to December 2026: after +25 to 50% in a day
    -3%, after more -10%, after +50 to 100% in five days -3%, after more -12% (knowledge/replay/2026-12/doubled.md).
    In a share that moved 4% or more a day before its jump, 20 to 25% is already too much: -1.9% in five sessions, -2.7% in ten (3,464 cases since 2018); in a calmer one it is not (held_its_low.md)."""
    if direction != "long" or not limit_pct or len(bars) < 2:
        return None
    c = [b["c"] for b in bars[-sessions - 1:]] + [price]
    best = max(z / a - 1 for a, z in zip(c, c[1:])) * 100
    old = [b["c"] for b in bars[-sessions - 21:-sessions]]
    wild = len(old) == 21 and sum(abs(z / a - 1) for a, z in zip(old, old[1:])) / 20 >= .04
    if best > (min(limit_pct, wild_pct) if wild and wild_pct else limit_pct):
        return f"jumped {best:.0f}% in a day within the last {sessions} sessions: not chasing"
    run = (price / c[0] - 1) * 100
    return f"up {run:.0f}% in {len(c) - 1} sessions: not chasing" if run > 2 * limit_pct else None


def wild_gap(bars: list[dict[str, Any]], price: float, limit_pct: float, now: dt.datetime) -> str | None:
    """A wild share that opens far above its last close goes on losing: -1.7% by that evening, -6.6% more in ten sessions (4,390 cases since 2018, both halves). In calmer shares, and after
    smaller jumps, the opening is as good as the close (knowledge/replay/2026-12/opening.md). `now` in UTC: a bar that began less than ten hours ago is today's and not finished."""
    from .newshares import swing
    c = [b["c"] for b in bars if now - dt.datetime.fromisoformat(b["t"]) > dt.timedelta(hours=10)]
    if not limit_pct or len(c) < 21:
        return None
    gap, wild = (price / c[-1] - 1) * 100, swing(c, min(60, len(c) - 1))
    return f"a wild share (moves {wild:.0f}% a day) that opens {gap:.0f}% higher: not chasing" if gap > limit_pct and wild >= 6 else None


def exit_decision(side: str, entry: float, stop: float, target: float | None, peak: float, px: float,
                  now, hold_until, thesis_alive: bool, st: dict, r: float | None = None) -> tuple[str | None, float, float]:
    """Pure exit rule. Returns (reason or None, updated stop, updated peak). Long and short handled symmetrically.
    r is the ORIGINAL risk per share (entry to initial stop); it never changes as the stop moves."""
    sign = 1 if side == "buy" else -1
    r = r or abs(entry - stop) or entry * 0.02
    atr = r / st.get("stop_atr_mult", 1.5)
    peak = max(peak, px) if sign > 0 else min(peak, px)
    best_r = (peak - entry) * sign / r
    new_stop = stop
    if best_r >= st.get("breakeven_at_r", 0.75):
        new_stop = max(new_stop, entry) if sign > 0 else min(new_stop, entry)
    if best_r >= st.get("trail_activate_r", 1.0):
        # In per cent of the best price for what is held for months: a fixed distance in dollars is a third of the price at the start and a few days' noise after the share has tripled.
        trail = peak * (1 - sign * st["trail_pct"] / 100) if st.get("trail_pct") else peak - sign * st.get("trail_atr_mult", 1.0) * atr
        new_stop = max(new_stop, trail) if sign > 0 else min(new_stop, trail)
    if not thesis_alive:
        return "thesis_killed", new_stop, peak
    if (px - new_stop) * sign <= 0:
        locked = (new_stop - entry) * sign  # profit locked in by the stop
        reason = "trailing_stop" if locked > 1e-9 else ("breakeven_stop" if abs(locked) <= 1e-9 else "stop")
        return reason, new_stop, peak
    if target and (px - target) * sign >= 0:
        return "target", new_stop, peak
    if hold_until and now >= hold_until and best_r < st.get("trail_activate_r", 1.0):
        return "time_stop", new_stop, peak  # dead money only; winners ride the trailing stop
    return None, new_stop, peak


def regime_multiplier(direction: str, index_bars: list[dict[str, Any]], r: dict[str, Any] | None = None) -> tuple[float, str]:
    """Trade with the tape: when the index closes below its moving average, longs are sized down (and vice versa)."""
    r = r or load_yaml("risk.yaml")
    cfg = r.get("regime", {})
    n = cfg.get("ma_days", 50)
    if not cfg.get("enabled", True) or len(index_bars) < n:
        return 1.0, ""
    closes = [b["c"] for b in index_bars]
    ma = sum(closes[-n:]) / n
    down = closes[-1] < ma
    against = (direction == "long" and down) or (direction == "short" and not down)
    if against:
        return cfg.get("against_trend_multiplier", 0.5), f"index {'below' if down else 'above'} {n}-day average: size cut"
    return 1.0, ""
