"""Paper ledger: every trade, prediction and lead we make, recorded in the repo and scored against real prices.
No API keys, no database: JSON files under ledger/ (git keeps the history) and free Yahoo prices.

- trades: positions with entry, stop, target and time stop. `check` closes them by the rules using daily bars.
- predictions: numeric ranges, directions and probabilities with a resolve date; scored when resolved (hit rate, Brier).
- leads: every idea we looked at, with our stance (long, short, avoid, watch...), scored by what the price did since,
  so ideas we skipped count too.
`report` writes ledger/REPORT.md and ledger/equity.png."""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import shutil
import statistics as st
import threading
import time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

START_EQUITY = 10_000.0
log = logging.getLogger(__name__)
LOCK = threading.RLock()   # scheduler jobs run in threads; every read-modify-write holds this. Never ask for a price while holding it: the trading pass waits for it
_REPORTING = threading.Lock()       # one report at a time: they write the same files, and matplotlib is not made for threads


def _dir() -> Path:
    try:
        from .config import get_settings
        return Path(get_settings().ledger_dir)
    except Exception:
        return Path("ledger")


# ---------- storage ----------

def _path(name: str) -> Path:
    return _dir() / f"{name}.json"


def load(name: str) -> list[dict[str, Any]]:
    p = _path(name)
    return json.loads(p.read_text()) if p.exists() else []


def save(name: str, rows: list[dict[str, Any]]) -> None:
    _dir().mkdir(parents=True, exist_ok=True)
    tmp = _path(name).with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, indent=2, default=str) + "\n")
    tmp.replace(_path(name))


def seed(from_dir: Path = Path("ledger")) -> None:
    """First start on the server: copy the repo's ledger history into the live ledger directory."""
    d = _dir()
    if d.resolve() == from_dir.resolve() or (d / "trades.json").exists() or not from_dir.exists():
        return
    d.mkdir(parents=True, exist_ok=True)
    for f in from_dir.glob("*.json"):
        shutil.copy(f, d / f.name)


def _locked(fn):
    def wrapper(*a, **k):
        with LOCK:
            return fn(*a, **k)
    wrapper.__name__, wrapper.__doc__ = fn.__name__, fn.__doc__
    return wrapper


def _next_id(rows: list[dict[str, Any]], prefix: str) -> str:
    return f"{prefix}{max([int(r['id'][1:]) for r in rows] + [0]) + 1}"


def _today() -> str:
    return dt.date.today().isoformat()


# ---------- prices ----------

_hist_cache: dict[str, tuple[float, tuple]] = {}
_hist_used: dict[str, float] = {}
_dividends: dict[str, tuple[tuple[str, float], ...]] = {}          # (first day without it, amount a share), from the same answer as the prices
_hist_failed: dict[str, float] = {}         # when prices last failed to come, by symbol; gone once they do


def stale(symbol: str) -> bool:
    """The history on hand is an old copy, because the last request failed: fine for a report, not for settling anything."""
    return symbol in _hist_failed


def history(symbol: str) -> tuple[tuple[str, float, float, float, float], ...]:
    """Daily (date on its exchange, open, high, low, close) for the last two years. Cached for 30 minutes (the server runs for weeks)."""
    hit = _hist_cache.get(symbol)
    _hist_used[symbol] = time.time()
    if hit and time.time() - hit[0] < 1800:
        return hit[1]
    from . import market
    try:
        if time.time() - _hist_failed.get(symbol, 0) < 600 or market.is_down():      # a report asks for hundreds of stocks, several times each
            raise LookupError(f"no prices for {symbol}: not asked again yet")
        rows = _fetch_history(symbol)
    except Exception:
        _hist_failed.setdefault(symbol, time.time())
        if time.time() - _hist_failed[symbol] >= 600:
            _hist_failed[symbol] = time.time()
        if not hit or time.time() - hit[0] > 86400:
            raise
        return hit[1]                       # a few hours old is better than no report
    _hist_failed.pop(symbol, None)
    _hist_cache[symbol] = (time.time(), rows)
    for s in list(_hist_cache) if len(_hist_cache) > 300 else []:            # 100 KB each, and new names every day; one we hold is asked for daily
        if time.time() - _hist_used.get(s, 0) > 2 * 86400:
            _hist_cache.pop(s, None)
            _dividends.pop(s, None)
    return rows


def paid_out(symbol: str, after: str, until: str, short: bool = False) -> float:
    """Dividends a share that somebody got who held it from the close of `after` to `until`, in the same money as the prices. Without them every payer looks like a loser on the day it pays, and a rule
    that holds a share for its dividend always. A tenth less in Hong Kong for a holder, as in the paper account; a short seller owes all of it."""
    return sum(a for day, a in _dividends.get(symbol, ()) if after < day <= until) * (.9 if symbol.endswith(".HK") and not short else 1)


def _fetch_history(symbol: str) -> tuple[tuple[str, float, float, float, float], ...]:
    from .market import chart, fill_gaps, one_row_a_day
    j = chart(symbol, timeout=30, range="2y", interval="1d", events="div")
    fill_gaps(symbol, j)
    one_row_a_day(j)
    q = j["indicators"]["quote"][0]
    off = (j.get("meta") or {}).get("gmtoffset") or 0         # Sydney opens at 23:00 UTC of the day before
    out = []
    for t, o, h, lo, c in zip(j["timestamp"], q["open"], q["high"], q["low"], q["close"]):
        if c is not None:
            out.append((dt.datetime.fromtimestamp(t + off, dt.UTC).date().isoformat(), o or c, h or c, lo or c, c))
    _dividends[symbol] = tuple(sorted((dt.datetime.fromtimestamp(e["date"] + off, dt.UTC).date().isoformat(), e["amount"])
                                      for e in ((j.get("events") or {}).get("dividends") or {}).values() if e.get("amount") and e.get("date")))
    return tuple(out)


def _home(symbol: str) -> str:
    """A symbol whose exchange hours the simulator knows: ^AXJO trades when Sydney does."""
    return next((f"X.{k}" for k, v in BENCHMARKS.items() if v == symbol), symbol)


def session_day(symbol: str, at: dt.datetime) -> dt.date:
    """The date on the security's own exchange at that moment (naive UTC)."""
    from .simbroker import _exchange
    ex = _exchange(_home(symbol))
    return at.replace(tzinfo=dt.UTC).astimezone(ZoneInfo(ex[0]) if ex else dt.UTC).date()


def finished(symbol: str) -> tuple[tuple[str, float, float, float, float], ...]:
    """The history without a session that was still running when it was fetched: an intraday price is not a close. After an early close
    (24 December) the last session counts as running until the usual hour, which only makes us wait."""
    from .simbroker import market_open
    rows = history(symbol)
    at = dt.datetime.fromtimestamp(_hist_cache[symbol][0] if symbol in _hist_cache else time.time(), dt.UTC)
    running = rows and market_open(_home(symbol), at) and rows[-1][0] >= session_day(symbol, at.replace(tzinfo=None)).isoformat()
    return rows[:-1] if running else rows


def _last_known(symbol: str, missing: set[str]) -> tuple[tuple[str, float, float, float, float], ...]:
    """The history, else the last copy however old, else nothing. For reports: one stock that left Yahoo must not cost all the others."""
    try:
        return history(symbol)
    except Exception:
        missing.add(symbol)
        return _hist_cache[symbol][1] if symbol in _hist_cache else ()


def _base(symbol: str) -> dict[str, Any] | None:
    """What a price taken now is to be measured from later: the last finished session and its close, both as they stand today."""
    try:
        d = finished(symbol)[-1]
        return {"day": d[0], "close": d[4]}
    except Exception:
        return None


def _split_since(symbol: str, base: dict[str, Any]) -> float:
    """History is adjusted for splits, a price we wrote down is not: multiply it by this."""
    return close_on(symbol, base["day"]) / base["close"]


def close_on(symbol: str, day: str) -> float:
    """Close on the given day, or the last close before it."""
    rows = [r for r in history(symbol) if r[0] <= day]
    return rows[-1][4]


def last_close(symbol: str) -> tuple[str, float]:
    r = history(symbol)[-1]
    return r[0], r[4]


BENCHMARKS = {"AX": "^AXJO", "L": "^FTSE", "KS": "^KS11", "KQ": "^KS11", "TW": "^TWII", "TWO": "^TWII", "T": "^N225", "HK": "^HSI", "DE": "^GDAXI",
              "PA": "^FCHI", "MI": "^STOXX50E", "AS": "^STOXX50E", "TO": "^GSPTSE", "V": "^GSPTSE"}


def benchmark_for(symbol: str) -> str:
    """The home index, the same map as in the December 2026 tests; bitcoin for the other coins, which mostly move with it; SPY for the rest."""
    if symbol.endswith("-USD") and symbol != "BTC-USD":
        return "BTC-USD"
    return BENCHMARKS.get(symbol.rsplit(".", 1)[1], "SPY") if "." in symbol else "SPY"


# ---------- trades ----------

def open_trade(ticker: str, side: str, entry: float | None = None, stop: float | None = None, target: float | None = None,
               thesis: str = "", conviction: float = 3, notional: float = 1000, time_stop_days: int = 10,
               tags: list[str] | None = None, opened: str | None = None, exit_by: str | None = None,
               **extra: Any) -> dict[str, Any]:
    """extra: e.g. managed_by='bot' (the bot runs its own exits; check() leaves it alone) and proposal_id."""
    opened = opened or _today()
    entry = entry if entry is not None else close_on(ticker, opened)
    with LOCK:
        rows = load("trades")
        t = dict(id=_next_id(rows, "T"), ticker=ticker, side=side, opened=opened, entry=entry, stop=stop, target=target,
                 time_stop_days=time_stop_days, exit_by=exit_by, conviction=conviction, notional=notional, thesis=thesis,
                 tags=tags or [], benchmark=benchmark_for(ticker), status="open", closed=None, exit=None, exit_reason=None,
                 **extra)
        rows.append(t)
        save("trades", rows)
    return t


def close_trade(tid: str, price: float | None = None, reason: str = "manual", when: str | None = None) -> dict[str, Any]:
    when = when or _today()
    if price is None:
        price = close_on(next(r for r in load("trades") if r["id"] == tid)["ticker"], when)
    with LOCK:
        rows = load("trades")
        t = next(r for r in rows if r["id"] == tid)
        t.update(status="closed", closed=when, exit=price, exit_reason=reason)
        save("trades", rows)
    return t


def _ret(t: dict[str, Any], price: float, day: str | None = None) -> float:
    """What the trade made up to `day` (or its end, or today), dividends included: a holder gets them, a short pays them."""
    r = (price + paid_out(t["ticker"], t["opened"], min(x for x in (day or _today(), t.get("closed")) if x), t["side"] == "short")) / t["entry"] - 1
    return r if t["side"] == "long" else -r


def _r_multiple(t: dict[str, Any], price: float) -> float | None:
    if not t.get("stop"):
        return None
    risk = abs(t["entry"] - t["stop"])
    move = (price - t["entry"]) if t["side"] == "long" else (t["entry"] - price)
    return move / risk if risk else None


def _dead_money(t: dict[str, Any], price: float) -> bool:
    """Not working after the time stop: below +1R, or below +5% when there is no stop."""
    rm = _r_multiple(t, price)
    return rm < 1 if rm is not None else _ret(t, price) < 0.05


def check(today: str | None = None) -> list[str]:
    """Apply stops, targets, exit-by dates and time stops to open trades, using finished daily bars after entry.
    Stop is assumed hit before target on a day that touches both (conservative); a gap through the stop fills at the open."""
    events, done = [], {}
    today = today or _today()
    for t in load("trades"):
        if t["status"] != "open" or t.get("managed_by") == "bot":
            continue
        try:
            bars = [b for b in finished(t["ticker"]) if t["opened"] < b[0] <= today]
        except Exception as e:                  # a stock that left Yahoo must not keep the stops of the others from working
            log.warning("ledger check: no price for %s: %s", t["ticker"], type(e).__name__)
            events.append(f"{t['id']} {t['ticker']} NOT checked: no price")
            continue
        long = t["side"] == "long"
        for n, (day, o, h, lo, c) in enumerate(bars, 1):
            stop, tgt, out = t.get("stop"), t.get("target"), None
            if stop and ((long and lo <= stop) or (not long and h >= stop)):
                out = (min(o, stop) if long else max(o, stop), "stop")
            elif tgt and ((long and h >= tgt) or (not long and lo <= tgt)):
                out = (max(o, tgt) if long else min(o, tgt), "target")
            elif t.get("exit_by") and day >= t["exit_by"]:
                out = (c, "exit_by")
            elif t.get("time_stop_days") and n >= t["time_stop_days"] and _dead_money(t, c):
                out = (c, "time_stop")
            if out:
                done[t["id"]] = dict(status="closed", closed=day, exit=out[0], exit_reason=out[1])
                events.append(f"{t['id']} {t['ticker']} closed {day} at {out[0]:.4g} ({out[1]}), {_ret(t, out[0]) * 100:+.1f}%")
                break
    if done:
        with LOCK:
            rows = load("trades")
            for r in rows:
                if r["status"] == "open":
                    r.update(done.get(r["id"], {}))
            save("trades", rows)
    return events


# ---------- predictions ----------

def predict(subject: str, question: str, kind: str, resolve_by: str, made: str | None = None, low: float | None = None,
            high: float | None = None, point: float | None = None, consensus: float | None = None,
            direction: str | None = None, probability: float | None = None, notes: str = "",
            auto: dict[str, Any] | None = None, **extra: Any) -> dict[str, Any]:
    """kind: 'range' (low/high/point, optional consensus), 'direction' (up/down/yes/no) or 'probability' (0-1 that it happens).
    auto: price condition that resolves a probability prediction by itself, e.g.
    {"symbol": "^GSPC", "op": "close_below", "level": 7037, "mode": "any"} (any day before resolve_by) or mode "on"
    (on the resolve date). ops: close_below, close_above, move_pct_ge / move_pct_le (vs "ref", level in %)."""
    if auto and not made and (base := _base(auto["symbol"])):
        auto = auto | {"base": base}            # sessions after this one count
    with LOCK:
        rows = load("predictions")
        p = dict(id=_next_id(rows, "P"), subject=subject, question=question, kind=kind, made=made or _today(),
                 resolve_by=resolve_by, low=low, high=high, point=point, consensus=consensus, direction=direction,
                 probability=probability, notes=notes, status="open", actual=None, outcome=None, score=None,
                 auto=auto, **extra)
        rows.append(p)
        save("predictions", rows)
    return p


@_locked
def resolve(pid: str, actual: float | None = None, outcome: str | bool | None = None, when: str | None = None) -> dict[str, Any]:
    rows = load("predictions")
    p = next(r for r in rows if r["id"] == pid)
    score: dict[str, Any] = {}
    if p["kind"] == "range":
        score["hit"] = p["low"] <= actual <= p["high"]
        if p.get("point"):
            score["error_pct"] = round((actual / p["point"] - 1) * 100, 2)
        if p.get("consensus") is not None and p.get("point") is not None:
            # did we lean the right way versus consensus?
            score["beat_consensus_call"] = (p["point"] - p["consensus"]) * (actual - p["consensus"]) > 0
    elif p["kind"] == "direction":
        score["hit"] = str(outcome).lower() == str(p["direction"]).lower()
    elif p["kind"] == "probability":
        happened = outcome in (True, "yes", "true", "1", 1)
        score["happened"] = happened
        score["brier"] = round((p["probability"] - (1.0 if happened else 0.0)) ** 2, 4)
    p.update(status="resolved", actual=actual, outcome=outcome, score=score, resolved=when or _today())
    save("predictions", rows)
    return p


def _met(spec: dict[str, Any], close: float) -> bool:
    op, level = spec["op"], float(spec["level"])
    if op == "close_below":
        return close < level
    if op == "close_above":
        return close > level
    move = (close / float(spec["ref"]) - 1) * 100
    return move >= level if op == "move_pct_ge" else move <= -abs(level)


def auto_resolve(today: str | None = None) -> list[str]:
    """Resolve probability predictions that carry a price condition: "yes" on a finished session only, "no" once the last day is over."""
    today = today or _today()
    done = []
    for p in [p for p in load("predictions") if p["status"] == "open" and p.get("auto")]:
        spec = p["auto"]
        base = spec.get("base")
        try:
            end, start = min(today, p["resolve_by"]), base["day"] if base else p["made"]
            bars = [b for b in finished(spec["symbol"]) if start < b[0] <= end]
            k = _split_since(spec["symbol"], base) if base else 1
        except Exception:
            continue
        if stale(spec["symbol"]):           # the last session may be missing; a settled prediction is never looked at again
            continue
        hit = next((b for b in bars if _met(spec, b[4] / k)), None) if spec.get("mode", "any") == "any" else None
        if hit:
            resolve(p["id"], actual=hit[4], outcome="yes", when=hit[0])
        elif today > p["resolve_by"] and bars:
            last = bars[-1][4]
            happened = _met(spec, last / k) if spec.get("mode") == "on" else False
            resolve(p["id"], actual=last, outcome="yes" if happened else "no", when=p["resolve_by"])
        else:
            continue
        done.append(p["id"])
    return done


# ---------- leads ----------

STANCE_SIGN = {"long": 1, "watch_long": 1, "short": -1, "watch_short": -1, "avoid": -1, "pass": 0, "watch": 0}


def sign_of(lead: dict[str, Any]) -> int:
    """Direction we effectively bet. A rejection bets against the direction the idea implied, so a positive edge means
    the rejection was right and a negative edge means we threw away a winner."""
    if lead["stance"] == "rejected":
        return {"long": -1, "short": 1}.get(lead.get("implied") or "", 0)
    return STANCE_SIGN.get(lead["stance"], 0)


def reject(ticker: str, implied: str | None, stage: str, reason: str, idea: str, **extra: Any) -> dict[str, Any] | None:
    """Record an idea we threw away (stage: claude_code, haiku, sonnet, opus, risk) so it is paper-tracked like the ones we kept."""
    try:
        ref = last_close(ticker)[1]
    except Exception:
        return None   # not a priceable symbol
    return add_lead(ticker, "rejected", _today(), idea[:240], ref=ref, implied=implied, stage=stage, reason=reason[:400],
                    source=stage, **extra)


def add_lead(ticker: str, stance: str, flagged: str, idea: str, acted: bool = False, ref: float | None = None,
             **extra: Any) -> dict[str, Any]:
    """stance: long / short / watch_long / watch_short (direction we leaned, maybe not traded) / avoid (said do not buy now)
    / pass or watch (no directional view; recorded but not scored)."""
    bench = benchmark_for(ticker)
    base = _base(ticker) if flagged == _today() else None       # the moves since are measured from `ref`, not from that day's close hours later
    ref = ref if ref is not None else close_on(ticker, flagged)
    try:
        base = base and base | {"bench": last_close(bench)[1]}
    except Exception:
        base = None
    with LOCK:
        rows = load("leads")
        src = extra.get("source")
        if src in ("claude_code", "sonnet", "haiku", "filter", "sonnet_emergency", "doubled", "halted", "new_shares", "insiders", "hk_unlock", "special_dividend", "after_payout", "hk_dividend", "fund_rights"):
            days = 13 if src in ("doubled", "halted", "new_shares", "insiders", "hk_unlock", "special_dividend", "after_payout", "hk_dividend", "fund_rights") else 3        # a fixed rule counts a stock again after ten sessions, as in its test
            cutoff = (dt.date.fromisoformat(flagged) - dt.timedelta(days=days)).isoformat()
            dup = next((r for r in rows if r["ticker"] == ticker and r.get("source") == src and r["stance"] == stance
                        and r["flagged"] >= cutoff and not (r.get("thesis_id") and extra.get("thesis_id") and r["thesis_id"] != extra["thesis_id"]) and (src != "claude_code" or r.get("implied") == extra.get("implied"))), None)
            if dup:   # the same story re-flagged: one idea, not ten
                return dup
        lead = dict(id=_next_id(rows, "L"), ticker=ticker, stance=stance, flagged=flagged, idea=idea, acted=acted,
                    ref=ref, benchmark=bench, **({"base": base} if base else {}), **extra)
        rows.append(lead)
        save("leads", rows)
    return lead


@_locked
def update(name: str, match: dict[str, Any], **fields: Any) -> int:
    """Set fields on every row whose keys equal `match` (e.g. mark a lead acted)."""
    rows = load(name)
    n = 0
    for r in rows:
        if all(r.get(k) == v for k, v in match.items()):
            r.update(fields)
            n += 1
    if n:
        save(name, rows)
    return n


def _daily_vol(symbol: str, before: str, n: int = 60) -> float | None:
    closes = [r[4] for r in history(symbol) if r[0] <= before][-(n + 1):]
    if len(closes) < 20:
        return None
    rets = [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes))]
    return st.pstdev(rets) or None


IDEA_SESSIONS = 10        # the desk looks for what works in days to weeks. Until 24 December 2026 an idea was measured up to today for ever: after four weeks 60 of 190 verdicts had turned round
LOST_AFTER = 21         # days: a price that is still missing by then will not come back


def _lead_score(lead: dict[str, Any], today: str) -> dict[str, Any]:
    """What the price did in the ten sessions after the idea (`done`), or so far. move/edge in %, plus sigma: the market-adjusted move in units of the
    stock's own normal volatility over the period, so a 6% move in a utility and a 40% move in a crypto miner compare fairly. |sigma| > 2 is a real surprise."""
    if lead.get("final"):
        return lead["final"]
    base = lead.get("base")
    since = base["day"] if base else lead["flagged"]
    own, index = ([r[0] for r in finished(s) if since < r[0] <= today] for s in (lead["ticker"], lead["benchmark"]))
    done = (len(own) >= IDEA_SESSIONS and bool(index) and index[-1] >= own[IDEA_SESSIONS - 1]       # the index's close of that day must be there too
            or len(index) >= IDEA_SESSIONS + 5)                                                     # or the stock no longer trades: its last price counts
    if len(own) >= IDEA_SESSIONS or done:
        today = min(own[IDEA_SESSIONS - 1] if len(own) >= IDEA_SESSIONS else index[IDEA_SESSIONS - 1], today)
    now = close_on(lead["ticker"], today)
    if base:
        ref, bref = lead["ref"] * _split_since(lead["ticker"], base), base["bench"]
    else:                                   # flagged for a past day, or written before 24 December 2026
        bref = close_on(lead["benchmark"], since)
        try:   # split-adjusted history on both ends, so reverse splits don't show up as +1000% moves
            ref = close_on(lead["ticker"], since)
        except Exception:
            ref = lead["ref"]
    move = (now + paid_out(lead["ticker"], since, today)) / ref - 1                      # both prices as they stand today, and so are Yahoo's dividends
    bmove = (close_on(lead["benchmark"], today) + paid_out(lead["benchmark"], since, today)) / bref - 1
    sign = sign_of(lead)
    days = max(len([r for r in history(lead["ticker"]) if since < r[0] <= today]), 1)
    vol = _daily_vol(lead["ticker"], since)
    sigma = ((move - bmove) * sign / (vol * days ** 0.5)) if (sign and vol) else None
    return dict(now=now, move=move, bench=bmove, edge=(move - bmove) * sign if sign else None,
                raw=move * sign if sign else None, sigma=sigma, days=days, done=done)


def settle_ideas() -> int:
    """An idea whose ten sessions are over gets its score written down: it never changes again, and nobody has to ask for the prices of a thousand old ideas.
    Until then the score so far is kept: Yahoo drops a company that was bought or went bankrupt, and those are the ideas that must not go missing."""
    today, new, so_far = _today(), {}, {}
    for lead in load("leads"):
        if not lead.get("final"):
            try:
                s = _lead_score(lead, today)
                fresh = not stale(lead["ticker"]) and not stale(lead["benchmark"])
            except Exception:
                if lead.get("so_far") and _gone(lead, today) and _vanished(lead):
                    new[_jkey(lead)] = lead["so_far"] | {"done": True, "lost": True}
                continue
            if fresh:
                (new if s["done"] else so_far)[_jkey(lead)] = {k: round(v, 5) if isinstance(v, float) else v for k, v in s.items()}
    with LOCK:
        rows = load("leads")
        for r in rows:
            if _jkey(r) in new:
                r["final"] = new[_jkey(r)]
                r.pop("so_far", None)
            elif _jkey(r) in so_far:
                r["so_far"] = so_far[_jkey(r)]
        if new or so_far:
            save("leads", rows)
    return len(new)


def _gone(lead: dict[str, Any], today: str) -> bool:
    """No price for an idea that should be finished by now."""
    try:
        return (dt.date.fromisoformat(today) - dt.date.fromisoformat(lead["flagged"])).days >= LOST_AFTER
    except (TypeError, ValueError):             # a date somebody mistyped
        return False


def _vanished(lead: dict[str, Any]) -> bool:
    """Yahoo says that it does not know the stock, or no longer goes back to the day of the idea. No answer at all says nothing: then the score so far must not become the last word."""
    from . import market
    try:
        return history(lead["ticker"])[0][0] > lead["flagged"] and not stale(lead["ticker"])
    except Exception:
        pass
    if market.is_down():
        return False
    try:
        market.chart(lead["ticker"], range="1d", interval="1d")
    except market.Unknown:
        return True
    except Exception:
        pass
    return False


def _tally(rows: list[tuple[dict[str, Any], dict[str, Any]]], what: str = "right vs benchmark, average edge") -> str:
    """Only ideas whose ten sessions are over count. With the stocks and weeks behind them: forty ideas on the same few stocks in two weeks are not forty cases."""
    done = [(lead, s["edge"]) for lead, s in rows if s["done"]]
    n = len(rows) - len(done)
    stocks, weeks = {lead["ticker"] for lead, _ in done}, {dt.date.fromisoformat(lead["flagged"]).isocalendar()[:2] for lead, _ in done}
    return (f"{sum(e > 0 for _, e in done)}/{len(done)} {what} {st.mean(e for _, e in done) * 100:+.1f}%, {len(stocks)} stocks in {len(weeks)} week{'s' * (len(weeks) != 1)}"
            if done else "none finished yet") + (f" ({n} still running)" if n else "")


# How much a judged call says about our judgement (for the scorecard ranking). Every big surprise is still investigated for
# its real cause, whatever the verdict: that goes into the movers bank (knowledge/movers/), which is the learning.
VERDICT_WEIGHT = {"reasoning_error": 1.0, "signal_missed": 0.8, "right_reason": 1.0, "unlucky": 0.3, "lucky": 0.6, "unrelated": 0.3}

DRIVER_TYPES = ["earnings_beat_or_miss", "guidance_change", "input_cost_shift", "demand_data", "product_launch",
                "m_and_a", "activist_or_stake", "short_squeeze_or_positioning", "analyst_action", "index_or_flow",
                "regulatory_or_legal", "macro_rates_or_fx", "commodity_price", "sector_rotation", "management_change",
                "financing_or_dilution", "fraud_or_short_report", "geopolitics", "trial_data", "other"]


def judge(lead_id: str, verdict: str, signal: str, cause: str, notes: str, confidence_at_call: float | None = None,
          when: str | None = None, actual_driver: str = "", driver_type: str = "", early_signs: str = "",
          look_for: str = "", sources: list[str] | None = None, external_factor: str = "", by: str = "") -> dict[str, Any]:
    """Record a review shift's judgement of an idea (kept or rejected).
    verdict: reasoning_error (our reasoning was wrong given what we knew), signal_missed (the evidence was there, we did not
             weigh it), right_reason (right, and for the reason we gave), lucky (right for the wrong reason),
             unlucky (sound call, an unforeseeable event decided it), unrelated (the move had nothing to do with the idea).
    signal: played_out | failed | unclear. Before looking anything up, write in the notes WHAT should happen, to WHOM and by WHEN (no date given: ten sessions). Only what happened after the
            idea's day and by that date counts. played_out: it happened, with source and date. failed: it did not happen by then, or the idea's facts were false. unclear: the date has not
            come, or no source says. Did the idea only repeat news that was out, or name nothing that could happen? Then unclear, and the notes begin with "[no real reason]". A price move is
            never proof, and whether we kept the idea is not to be looked at.
    cause: driver | market | other_news | unknown  (what actually moved the price)
    The learning part, needed whatever the verdict: actual_driver (what really moved it), driver_type (one of DRIVER_TYPES),
    early_signs (what was observable beforehand, and where), look_for (what the desk should watch for next time), sources.
    Judgements with an actual_driver are also filed in the movers bank, knowledge/movers/<driver_type>.md.
    by: which model judged, and with which instructions. Nobody could say that any more of the first 383 (knowledge/replay/2026-12/verdicts.md)."""
    size = _move_size(next(r for r in load("leads") if r["id"] == lead_id)) if actual_driver else ""
    with LOCK:
        return _judge(lead_id, size, dict(verdict=verdict, signal=signal, cause=cause, notes=notes[:600],
                      confidence_at_call=confidence_at_call, judged=when or _today(), actual_driver=actual_driver[:600],
                      driver_type=driver_type, early_signs=early_signs[:600], look_for=look_for[:400],
                      sources=(sources or [])[:8], external_factor=external_factor[:500], by=by[:200]))


def _judge(lead_id: str, size: str, judgement: dict[str, Any]) -> dict[str, Any]:
    rows = load("leads")
    lead = next(r for r in rows if r["id"] == lead_id)
    lead["judgement"] = judgement
    save("leads", rows)
    if judgement["actual_driver"]:
        _file_mover(lead, size)
    if judgement["external_factor"]:
        _file_external(lead)
    # Also keep it in the knowledge base (git-tracked, mounted on the server) so the server's live ledger picks it up.
    jf = _judgements_file()
    allj = json.loads(jf.read_text()) if jf.exists() else {}
    allj[_jkey(lead)] = lead["judgement"] | {"ticker": lead["ticker"], "flagged": lead["flagged"]}
    jf.parent.mkdir(parents=True, exist_ok=True)
    jf.write_text(json.dumps(allj, indent=1) + "\n")
    return lead


def _movers_dir() -> Path:
    try:
        from .config import get_settings
        return Path(get_settings().knowledge_dir) / "movers"
    except Exception:
        return Path("knowledge/movers")


def _move_size(lead: dict[str, Any]) -> str:
    try:
        s = _lead_score(lead, _today())
        return f"{(s['move'] or 0) * 100:+.0f}%" + (f" ({s['sigma']:+.1f} sigma vs its normal moves)" if s.get("sigma") is not None else "")
    except Exception:
        return "?"


def _file_mover(lead: dict[str, Any], size: str) -> None:
    """Append the real cause of a move to the movers bank: one file per driver type, newest at the bottom."""
    j = lead["judgement"]
    kind = j.get("driver_type") if j.get("driver_type") in DRIVER_TYPES else "other"
    d = _movers_dir()
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{kind}.md"
    if not f.exists():
        f.write_text(f"# Movers: {kind.replace('_', ' ')}\nReal causes of big moves the desk judged, and what preceded them.\n")
    entry = (f"\n## {lead['ticker']} from {lead['flagged']}: {size}\n"
             f"- What actually moved it: {j['actual_driver']}\n"
             f"- Early signs (observable beforehand): {j.get('early_signs') or 'none found'}\n"
             f"- Look for next time: {j.get('look_for') or '-'}\n"
             f"- Our call: {lead['stance']}{'/' + lead['implied'] if lead.get('implied') else ''} ({lead.get('stage') or lead.get('source', 'manual')}): "
             f"{lead['idea'][:160]}. Verdict {j['verdict']}, signal {j['signal']}, moved by {j['cause']}.\n"
             f"- Sources: {' '.join(j.get('sources') or []) or '-'}\n")
    marker = f"## {lead['ticker']} from {lead['flagged']}:"
    text = f.read_text()
    if marker in text:   # re-judged: replace the old entry
        start = text.index(marker) - 1
        nxt = text.find("\n## ", start + 2)
        kept = [x for x in text[start:nxt if nxt != -1 else None].splitlines() if x.startswith("- For the models:")]     # written by a review, not by the judge
        entry += "".join(x + "\n" for x in kept)
        text = text[:start] + (text[nxt:] if nxt != -1 else "")
    f.write_text(text + entry)


def _file_external(lead: dict[str, Any]) -> None:
    """Theses that were right but got swamped: what swamped them. This is what weighting and hedging must account for."""
    j = lead["judgement"]
    f = _movers_dir().parent / "external_factors.md"
    f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists():
        f.write_text("# External factors\nTimes our thesis was right but something outside it moved the price. Not thesis failures:\n"
                     "they tell us what to weigh, size for, or hedge against.\n")
    marker = f"## {lead['ticker']} from {lead['flagged']}:"
    text = f.read_text()
    if marker in text:
        start = text.index(marker) - 1
        nxt = text.find("\n## ", start + 2)
        text = text[:start] + (text[nxt:] if nxt != -1 else "")
    f.write_text(text + f"\n{marker} {lead['stance']} ({lead.get('stage') or lead.get('source', 'manual')})\n"
                 f"- Thesis: {lead['idea'][:200]} (signal {j['signal']})\n- What swamped it: {j['external_factor']}\n"
                 f"- Look for next time: {j.get('look_for') or '-'}\n")


def old_news(judgement: dict[str, Any]) -> bool:
    """The idea was "right" only because what it said had already happened. Of 11 such verdicts judged again blind on 28 December 2026, seven were nothing but news that was out: true, but no
    reason of ours, and most of them stood among the ideas we threw away."""
    return str(judgement.get("notes", "")).startswith("[right but already priced]")


def came_true(judgement: dict[str, Any]) -> bool | None:
    """Our stated driver happened and our reasoning held. None: nobody can say yet, or there was nothing left to come true."""
    if judgement["signal"] not in ("played_out", "failed") or old_news(judgement):
        return None
    return judgement["signal"] == "played_out" and judgement["verdict"] not in ("reasoning_error", "signal_missed")


def said_nothing(judgement: dict[str, Any]) -> bool:
    """The idea named nothing that could still happen, so no later day can tell whether it was right (the look-back marks its notes that way)."""
    return came_true(judgement) is None and str(judgement.get("notes", "")).startswith(("[no real reason]", "[right but already priced]"))


_CHANCE = re.compile(r"(?:\(?\b(?:chances?|probability|likelihood|odds)\b|\(p\b)(?:(?!\b(?:above|below|over|under|least|than)\b)[^.;()]){0,60}?(?P<a>[01]?\.\d+|\d{1,3} ?%)"
                     r"|(?<!\$)\((?P<b>0?\.\d+)\)|\(?(?P<c>\d{1,3}) ?% (?:chance|probability|likely)", re.I)


_MARKET = re.compile(r"\b(?:futures|fedwatch|swaps?|polymarket|kalshi|bookmakers?|option prices)\b", re.I)
_MARKET_ODDS = re.compile(_MARKET.pattern + r"[^.;]{0,60}\b(?:chances?|probability|likelihood|odds)\b|"
                          r"(?<![%\d] )(?<!cent )\b(?:chances?|probability|likelihood|odds) of (?!\d{1,3} ?%)\w[^.;]{0,60}\b(?:by|to) \d{1,3} ?%|"
                          r"\b(?:chances?|probability|likelihood|odds)\b[^.;()%]{0,40}?\d{1,3}(?:\.\d+)? ?% (?:(?!that|of|for|it\b|an?\b|the\b)[a-z]+ ){0,3}(?:to|from) (?:about )?\d{1,3}(?:\.\d+)? ?%", re.I)       # "the default probability of 7% rises to 12%"

_SAID_FIRST = re.compile(r"(?:^|(?<=[.;] ))(?:our |the |an? )?(?:chances?|probability|likelihood|odds) (?:of|that) (?P<what>(?:(?![.;] |\bchance|\bprobab).){8,}?)(?: ?[:=,]| is| at|(?= \()) \(?(?:p )?"
                         r"(?P<n>\d{1,3} ?(?:%|per ?cent)|[01]?\.\d+)\)?(?=[.;]? |[.;]?$)", re.I)


def event(lead: dict[str, Any]) -> str:
    """What has to happen, without how likely we think it is. Of the first 97 promises eight said that in the text itself ("... (p 0.70). It files its report (p 0.25)"): whoever is asked for a view of
    his own had read ours, and nobody could say which of two events counts. The one to which our chance belongs does, and that stands before its number."""
    text = re.sub(r"^If (the idea|this) is right[:,]\s*| \(we say [^()]*\)", "", " ".join((lead.get("should") or "").split()))
    p = lead.get("p_happens") or 0
    ours = rf"(?<![\d.])(?:{100 * p:.0f} ?(?:%|per ?cent)|0?\.{f'{p:.2f}'[2:].rstrip('0')}0?)"
    for m in _SAID_FIRST.finditer(text) if .01 <= p <= .99 else ():        # "Probability that sales rise by 12%: 70%": the last number is ours, the one in the event is not. Alone it is so even if it is not quite our chance
        if not _MARKET.search(m["what"]) and (re.fullmatch(ours, m["n"], re.I) or m.start() == 0 and m.end() >= len(text) - 1):
            return m["what"].strip(" ,;:") + "."
    odds = [m.span() for m in _MARKET_ODDS.finditer(text)]          # here the chance is the event itself, whatever number of ours stands beside it
    if .01 <= p <= .99 and not odds:                                # "70% chance of revenue rising by 12%": here the event stands behind our number
        text = re.sub(rf"(?:\bthere is )?(?:\ban? |\babout )*{ours} (?:chance|probability|likelihood) (?:of|that) ", "", text, flags=re.I)
    begin = 0
    found = [m for m in _CHANCE.finditer(text) if not any(a < m.end() and m.start() < z for a, z in odds)]
    if not any(m["b"] and abs(float(m["b"]) - (lead.get("p_happens") or 9)) <= .006 for m in found):
        found = [m for m in found if not m["b"]]                    # a bare "(0.35)" is a chance only where one of them is ours; else it may be a loss per share
    for m in found:
        number = m["a"] or m["b"] or m["c"]
        value = float(number.strip(" %")) / (100 if "%" in number or m["c"] else 1)
        said = text[begin:m.start()].strip(" ,;:.)")
        if abs(value - (lead.get("p_happens") or value)) <= .006 and len(said) >= 20:
            return said + "."
        begin = m.end()
    if not found:
        return text
    head = text[:found[0].start()]                                  # only the number of another event: its sentence goes, ours stands before it
    head = head[:max(head.rfind(". "), head.rfind("; ")) + 1].strip()
    if odds:
        return text
    return head if len(head) >= 20 else _CHANCE.sub("", text).strip()


def due(today: str | None = None) -> list[dict[str, Any]]:
    """Ideas that said what would be seen by a day which has come, and that nobody has judged yet. More come in than anybody can check, so first those we kept, then those on which we and the outsider
    are far apart: what both expect teaches nothing (outsider.py)."""
    from .outsider import gap
    ripe = [l for l in load("leads") if l.get("should") and l.get("by") and l["by"] <= (today or _today()) and not l.get("judgement")]
    return sorted(ripe, key=lambda l: (l["stance"] == "rejected", -gap(l), l["by"]))


def thesis_summary(today: str | None = None) -> str:
    """PRIMARY success measure: was our reason right? From review-shift judgements, not prices. Price agreement is shown
    separately; a right thesis swamped by an external factor counts as right, with the factor recorded."""
    judged = [l for l in load("leads") if l.get("judgement")]
    if not judged:
        return "No ideas judged yet: the review shift judges the biggest ones (tradebot ledger tojudge)."
    rows = []
    for l in judged:
        j = l["judgement"]
        try:
            s = _lead_score(l, today or _today())
            price_ok = (s["edge"] or 0) > 0 if s["edge"] is not None else None
        except Exception:
            price_ok = None
        rows.append((l, j, price_ok))
    testable = [r for r in rows if came_true(r[1]) is not None]
    right = [r for r in testable if came_true(r[1])]
    swamped = [r for r in right if r[2] is False]
    lucky = [r for r in rows if r[1]["signal"] != "played_out" and r[2] is True]
    by_src: dict[str, list[bool]] = {}
    for l, j, _ in testable:
        by_src.setdefault(l.get("stage") or l.get("source", "manual"), []).append(bool(came_true(j)))
    kept, thrown = ([bool(came_true(j)) for l, j, _ in testable if (l["stance"] == "rejected") == out] for out in (False, True))
    lines = [f"Thesis right (our stated reason happened and our reasoning held): {sum(kept)}/{len(kept)} of the ideas we kept"
             + (f"; {sum(thrown)}/{len(thrown)} of those we threw away came true all the same" if thrown else "") + f" ({len(rows) - len(testable) - (mute := sum(said_nothing(r[1]) for r in rows))} too early to tell, {mute} named nothing that could still happen)",
             f"- right thesis, price went against us (external factor): {len(swamped)}",
             f"- price went our way for the wrong reason (lucky, not counted as right): {len(lucky)}"]
    lines += [f"- {src}: {sum(v)}/{len(v)} theses right" for src, v in sorted(by_src.items())]
    if said := [(l["p_happens"], bool(came_true(j))) for l, j, _ in testable if l.get("p_happens")]:
        lines.append(f"- of what we said would be seen: {st.mean(p for p, _ in said):.0%} expected on average, {st.mean(ok for _, ok in said):.0%} came ({len(said)} ideas)")
    for l, j, _ in swamped[:5]:
        lines.append(f"  swamped: {l['ticker']}: {j.get('external_factor') or j.get('actual_driver', '')[:140]}")
    return "\n".join(lines)


def movers_digest(max_chars: int = 7000) -> str:
    """The movers bank condensed for prompts: driver types with what to look for. A review shift adds a line "- For the models:" to an entry once
    it has been sorted: the lesson in words that fit any company, with its number if it was tested, or "-" if nothing is left of it (expired, about
    one company only, refuted). An entry without that line shows its "Look for next time" as it is."""
    d = _movers_dir()
    if not d.exists():
        return ""
    out = []
    for f in sorted(d.glob("*.md")):
        looks = []
        for entry in f.read_text().split("\n## ")[1:]:
            said = {k: v.strip() for k, _, v in (ln[2:].partition(":") for ln in entry.splitlines() if ln.startswith("- "))}
            looks.append(said.get("For the models", said.get("Look for next time", "")))
        looks = [x for x in looks if x and x != "-"]
        if looks:
            out.append(f"{f.stem.replace('_', ' ')}: " + " | ".join(looks[-6:]))
    return "\n".join(out)[:max_chars]


def _judgements_file() -> Path:
    try:
        from .config import get_settings
        return Path(get_settings().knowledge_dir) / "judgements.json"
    except Exception:
        return Path("knowledge/judgements.json")


def _jkey(lead: dict[str, Any]) -> str:
    """Lead ids restart in every ledger (repo and server both have an L19), so the id alone would overwrite another idea."""
    return f"{lead['id']}|{lead['ticker']}|{lead['flagged']}"


@_locked
def merge_judgements() -> int:
    """Server side: copy judgements committed by review shifts (knowledge/judgements.json) into the live ledger."""
    jf = _judgements_file()
    if not jf.exists():
        return 0
    allj = json.loads(jf.read_text())
    rows, n = load("leads"), 0
    for r in rows:
        j = allj.get(_jkey(r))
        if j and r.get("judgement") != {k: v for k, v in j.items() if k not in ("ticker", "flagged")}:
            r["judgement"] = {k: v for k, v in j.items() if k not in ("ticker", "flagged")}
            n += 1
    if n:
        save("leads", rows)
    return n


def significance(lead: dict[str, Any], s: dict[str, Any]) -> float:
    """How much a call matters for learning: surprise size (|sigma|) x how much it reflects on our judgement x how confident
    we were. Unjudged ideas rank by surprise alone and are flagged for judging."""
    j = lead.get("judgement") or {}
    w = VERDICT_WEIGHT.get(j.get("verdict"), 0.5)
    conf = j.get("confidence_at_call") or lead.get("confidence") or 0.5
    return abs(s.get("sigma") or 0) * w * (0.5 + conf)


def _no_price(n: int) -> list[str]:
    return [f"- {n} older ideas not counted: Yahoo has no price for them (often bought up or bankrupt, so look at them by hand)"] if n else []


SLOW = "hunch"           # bets for months: ten sessions say nothing about them (hunch.line counts them against the index for as long as they are held)


def source_summary(today: str | None = None) -> str:
    """Directional hit rate and average edge of ideas over their ten sessions, split by who produced them (sonnet shortlist, opus thesis, manual)."""
    today = today or _today()
    groups: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    lost = 0
    for lead in load("leads"):
        if not sign_of(lead) or lead["stance"] == "rejected" or lead.get("source") == SLOW:
            continue
        try:
            s = _lead_score(lead, today)
        except Exception:
            lost += _gone(lead, today)
            continue
        groups.setdefault(lead.get("source", "manual") + (f" from {lead['via']}" if lead.get("via") else ""), []).append((lead, s))
    return "\n".join([f"- {src}: " + _tally(v) for src, v in sorted(groups.items())] + picked_or_not(today) + _no_price(lost)) or "no scored ideas yet"


def picked_or_not(today: str, enough: int = 20, settled: bool = False) -> list[str]:
    """Did choosing add anything? The stocks we picked against those we threw away with the same direction. One case per stock and direction: the first idea, and whether
    Claude Code, Opus or the limits threw it out within three days. (Sonnet turning down the same idea again, because we have it already, does not count.) In December 2026 our shorts looked 75% right, and so did the ones we had thrown away: small wild stocks were falling."""
    cases: dict[tuple[str, int], list[Any]] = {}                # (first day, edge, kept)
    for lead in sorted(load("leads"), key=lambda x: x["flagged"]):
        kept = lead["stance"] != "rejected" and lead.get("tier") != "watch"          # Opus's "watch" is not bought: until 29 December 2026 such ideas stood here as thrown away. Sonnet's picks are called watch_long too, and have no tier
        side = sign_of(lead) * (-1 if lead["stance"] == "rejected" else 1)
        if not side or lead.get("source") == SLOW:
            continue
        if case := cases.get((lead["ticker"], side)):
            if (dt.date.fromisoformat(lead["flagged"]) - dt.date.fromisoformat(case[0])).days <= 3 and (kept or lead.get("tier") == "watch" or lead.get("stage") in ("claude_code", "opus", "risk")):
                case[2] = kept
            continue
        if settled and not lead.get("final"):       # asks nobody for prices
            continue
        try:
            s = _lead_score(lead, today)
        except Exception:
            continue
        if s["done"]:
            cases[lead["ticker"], side] = [lead["flagged"], (s["move"] - s["bench"]) * side, kept]
    out = []
    for side, name in ((-1, "shorts"), (1, "longs")):
        a, b = ([e for (_, d), (_, e, k) in cases.items() if d == side and k == kept] for kept in (True, False))
        if min(len(a), len(b)) >= enough:
            say = lambda v: f"{len(v)} stocks, {sum(x > 0 for x in v) / len(v):.0%} right, typical {st.median(v) * 100:+.1f}%, average {st.mean(v) * 100:+.1f}%"
            out.append(f"- does picking help? {name} we picked: {say(a)}; {name} we threw away: {say(b)}")
    return out


def biggest_calls(today: str | None = None, n: int = 5, rejected_only: bool = False) -> list[str]:
    """The calls that teach the most: judged errors and successes ranked by significance (surprise in sigma x verdict weight
    x confidence), then the biggest unjudged surprises, which a review shift should judge next."""
    today = today or _today()
    judged, unjudged = [], []
    for lead in load("leads"):
        if (rejected_only and lead["stance"] != "rejected") or not sign_of(lead):
            continue
        try:
            s = _lead_score(lead, today)
        except Exception:
            continue
        if s["sigma"] is None:
            continue
        (judged if lead.get("judgement") else unjudged).append((significance(lead, s), lead, s))
    out = []
    for sig, lead, s in sorted(judged, key=lambda x: -x[0])[:n]:
        j = lead["judgement"]
        out.append(f"  {j['verdict'].upper()} {lead['ticker']} {lead['stance']}{'/' + lead['implied'] if lead.get('implied') else ''} "
                   f"({lead.get('stage') or lead.get('source', 'manual')}, {lead['flagged']}): {s['sigma']:+.1f} sigma, signal {j['signal']}, "
                   f"moved by {j['cause']}. {j['notes'][:160]}")
    for sig, lead, s in sorted(unjudged, key=lambda x: -x[0])[: max(n - len(out), 2)]:
        if abs(s["sigma"]) >= 1.5:
            out.append(f"  TO JUDGE {lead['ticker']} {lead['stance']}{'/' + lead['implied'] if lead.get('implied') else ''} "
                       f"({lead.get('stage') or lead.get('source', 'manual')}, {lead['flagged']}): {s['sigma']:+.1f} sigma "
                       f"({s['edge'] * 100:+.1f}% vs benchmark). Reason given: {(lead.get('reason') or lead['idea'])[:140]}")
    return out


def rejection_summary(today: str | None = None, misses: int = 3) -> str:
    """How good our rejections are, by stage: right = the idea's implied direction lost vs the benchmark."""
    today = today or _today()
    by: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    unscored = lost = 0
    for lead in load("leads"):
        if lead["stance"] != "rejected":
            continue
        if not sign_of(lead):
            unscored += 1
            continue
        try:
            s = _lead_score(lead, today)
        except Exception:
            lost += _gone(lead, today)
            continue
        by.setdefault(lead.get("stage", "?") + (f", {lead['group']}" if lead.get("group") else ""), []).append((lead, s))
    lines = []
    for stage, v in sorted(by.items()):
        lines.append(f"- {stage}: " + _tally(v, "rejections right, average"))
    lines += biggest_calls(today, misses, rejected_only=True)
    if unscored:
        lines.append(f"- {unscored} rejected ideas tracked without a direction (moves recorded, not scored)")
    lines += _no_price(lost)
    return "\n".join(lines) or "no rejected ideas yet"


# ---------- report ----------

def _fmt(x: float | None, pct: bool = True) -> str:
    if x is None:
        return "-"
    return f"{x * 100:+.1f}%" if pct else f"{x:.2f}"


def _price(t: dict[str, Any], day: str, missing: set[str]) -> float:
    """What a trade is worth a share at the end of that day: its exit, else the last price we know, else what was paid."""
    if t["status"] == "closed" and t["closed"] <= day and t["exit"]:
        return t["exit"]
    rows = [r for r in _last_known(t["ticker"], missing) if r[0] <= day]
    return rows[-1][4] if rows else t["exit"] or t["entry"]


def _equity_curve(trades: list[dict[str, Any]], today: str, missing: set[str]) -> list[tuple[str, float]]:
    """The sum of the trades at fixed notional, without commission, borrowing and the hedge."""
    if not trades:
        return []
    start = min(t["opened"] for t in trades)
    days = [r[0] for r in _last_known("SPY", missing) if start <= r[0] <= today]
    return [(d, START_EQUITY + sum(t["notional"] * _ret(t, _price(t, d, missing), d) for t in trades if t["opened"] <= d)) for d in days]


def note_equity(day: str, equity: float, start: tuple[str, float] | None = None) -> None:
    """The account as the simulator has it (after commission, borrowing and the hedge), once a day: this is the curve in the report.
    `start`: the day before the first trade and the cash then, used when nothing is on file yet."""
    with LOCK:
        rows = {r["day"]: r for r in load("equity")} or ({start[0]: {"day": start[0], "equity": start[1]}} if start else {})
        rows[day] = {"day": day, "equity": round(equity, 2)}
        save("equity", [rows[d] for d in sorted(rows)])


def report(today: str | None = None, chart: bool = True) -> str:
    with _REPORTING:
        return _report(today or _today(), chart)


def _report(today: str, chart: bool) -> str:
    trades, preds, leads, missing = load("trades"), load("predictions"), load("leads"), set()
    out = [f"# Desk scorecard ({today})", "",
           "Paper ledger: fixed notional per trade, prices from Yahoo closes. Regenerate with `tradebot ledger report`.", ""]

    # trades
    rows, closed_stats = [], []
    for t in trades:
        px = _price(t, today, missing)
        end = t["closed"] if t["status"] == "closed" else today
        r = _ret(t, px, today)
        rm = _r_multiple(t, px)
        ix = _last_known(t["benchmark"], missing)
        b0, b1 = (next((x[4] for x in reversed(ix) if x[0] <= d), None) for d in (t["opened"], end))
        if t.get("managed_by") == "bot":            # bought during that session, not at its close
            b0 = next((x[1] for x in ix if x[0] >= t["opened"]), None)
        b1 = b1 and b1 + paid_out(t["benchmark"], t["opened"], end)                 # the trade is counted with its dividends, so the index is too
        alpha = r - (b1 / b0 - 1) * (1 if t["side"] == "long" else -1) if b0 and b1 else None
        rows.append(f"| {t['id']} | {t['ticker']} | {t['side']} | {t['opened']} | {t['entry']:.4g} | "
                    f"{t['status']}{' ' + t['exit_reason'] if t['exit_reason'] else ''} | {px:.4g} | {_fmt(r)} | "
                    f"{_fmt(rm, False)} | {_fmt(alpha)} | {t['conviction']} |")
        if t["status"] == "closed" and "informal" not in (t.get("tags") or []):
            closed_stats.append(dict(r=r, rm=rm, alpha=alpha,
                                     days=(dt.date.fromisoformat(t["closed"]) - dt.date.fromisoformat(t["opened"])).days))
    official = [x for x in trades if "informal" not in (x.get("tags") or [])]
    informal = [x for x in trades if "informal" in (x.get("tags") or [])]
    alone = START_EQUITY + sum(x["notional"] * _ret(x, _price(x, today, missing), today) for x in official if x["opened"] <= today)
    account = [(x["day"], x["equity"]) for x in load("equity") if x["day"] <= today]
    curve = account if len(account) > 1 else _equity_curve(official, today, missing) if chart else []      # the account's own curve as soon as there is one
    gone = missing - {t["benchmark"] for t in trades}
    if gone:
        out += [f"**No price from Yahoo for:** {', '.join(sorted(gone))} (shown at the last price we have, or at the exit or entry price).", ""]
    if missing - gone:
        out += [f"**No price from Yahoo for the index:** {', '.join(sorted(missing - gone))}.", ""]
    out += ["## Thesis accuracy (primary measure: was our reason right?)", "", thesis_summary(today), "",
            "Everything below is price outcome: evidence for judging theses, not the verdict itself.", ""]
    out += ["## Trades", "", "| id | ticker | side | opened | entry | status | last/exit | return | R | vs benchmark | conv |",
            "|---|---|---|---|---|---|---|---|---|---|---|", *rows, ""]
    if closed_stats:
        wins = [s for s in closed_stats if s["r"] > 0]
        losses = [s for s in closed_stats if s["r"] <= 0]
        gross_win, gross_loss = sum(s["r"] for s in wins), -sum(s["r"] for s in losses)
        rms, alphas = ([s[k] for s in closed_stats if s[k] is not None] for k in ("rm", "alpha"))
        pf = f"{gross_win / gross_loss:.2f}" if gross_loss else "n/a"
        avg_r = f"{st.mean(rms):.2f}" if rms else "-"
        out += [f"**Closed trades (before costs):** {len(closed_stats)} | win rate {len(wins) / len(closed_stats):.0%} | "
                f"average return {_fmt(st.mean(s['r'] for s in closed_stats))} | average R {avg_r} | profit factor {pf} | "
                f"average vs benchmark {_fmt(st.mean(alphas) if alphas else None)} | "
                f"average hold {st.mean(s['days'] for s in closed_stats):.0f} days", ""]
    if account:
        out += [f"**Paper account ({account[-1][0]}, after commission, borrowing and the market hedge):** ${account[-1][1]:,.0f} from ${account[0][1]:,.0f} "
                f"on {account[0][0]} ({_fmt(account[-1][1] / account[0][1] - 1)})", ""]
    if official:
        out += [f"**Paper equity from the trades alone (before costs and the hedge, informal trades excluded):** ${alone:,.0f} from ${START_EQUITY:,.0f} "
                f"({_fmt(alone / START_EQUITY - 1)})", ""]
    if informal:
        pnl = sum(x["notional"] * _ret(x, _price(x, today, missing), today) for x in informal)
        out += [f"**Informal / backdated trades** ({len(informal)}, tagged 'informal', rule-based, hindsight-prone): "
                f"P&L ${pnl:+,.0f} on ${sum(x['notional'] for x in informal):,.0f} notional. Not part of the official record.", ""]

    # predictions
    res = [p for p in preds if p["status"] == "resolved"]
    out += ["## Predictions", ""]
    if res:
        hits = [p["score"]["hit"] for p in res if "hit" in p["score"]]
        briers = [p["score"]["brier"] for p in res if "brier" in p["score"]]
        lean = [p["score"]["beat_consensus_call"] for p in res if "beat_consensus_call" in p["score"]]
        out.append(f"Resolved {len(res)}: hit rate {sum(hits)}/{len(hits)}"
                   + (f" | leaned the right way vs consensus {sum(lean)}/{len(lean)}" if lean else "")
                   + (f" | mean Brier {st.mean(briers):.3f} (0 perfect, 0.25 = coin flip)" if briers else ""))
        out.append("")
    out += ["| id | made | subject | question | call | resolve by | status | actual | score |", "|---|---|---|---|---|---|---|---|---|"]
    for p in preds:
        call = (f"{p['low']}-{p['high']} (pt {p['point']}, cons {p['consensus']})" if p["kind"] == "range"
                else p["direction"] if p["kind"] == "direction" else f"p={p['probability']}")
        flag = "OVERDUE" if p["status"] == "open" and p["resolve_by"] < today else p["status"]
        sc = ", ".join(f"{k}={v}" for k, v in (p["score"] or {}).items())
        out.append(f"| {p['id']} | {p['made']} | {p['subject']} | {p['question']} | {call} | {p['resolve_by']} | {flag} | "
                   f"{p['actual'] if p['actual'] is not None else (p['outcome'] or '-')} | {sc or '-'} |")
    out.append("")

    # leads
    out += ["## Leads (every idea, traded or not, scored by what the price did in the ten sessions after it)", "",
            "Edge = move relative to the benchmark in the direction of our stance (avoid counts as a bet against).", "",
            "| id | flagged | ticker | stance | acted | ref | then | move | benchmark | edge | idea |",
            "|---|---|---|---|---|---|---|---|---|---|---|"]
    scored = []
    kept = [l for l in leads if l["stance"] != "rejected"]
    rejected = [l for l in leads if l["stance"] == "rejected"]
    for lead in kept:
        try:
            s = _lead_score(lead, today)
        except Exception:
            out.append(f"| {lead['id']} | {lead['flagged']} | {lead['ticker']} | {lead['stance']} | - | - | - | price error | | | {lead['idea']} |")
            continue
        if s["edge"] is not None:
            scored.append((lead, s))
        out.append(f"| {lead['id']} | {lead['flagged']} | {lead['ticker']} | {lead['stance']} | {'yes' if lead['acted'] else 'no'} | "
                   f"{lead['ref']:.4g} | {s['now']:.4g} | {_fmt(s['move'])} | {_fmt(s['bench'])} | {_fmt(s['edge'])} | {lead['idea']} |")
    if scored:
        out += ["", "**Directional leads:** " + _tally(scored)]
        out.append("By source:\n" + source_summary(today))
        out.append("Calls that teach the most (judged by a review shift on signal and reasoning, ranked by surprise x verdict x confidence):\n"
                   + ("\n".join(biggest_calls(today, 8)) or "  none yet"))
        for name, keep in (("acted on", True), ("not acted on", False)):
            grp = [(lead, s) for lead, s in scored if lead["acted"] == keep]
            if grp:
                out.append(f"- {name}: {_tally(grp)}")
    if rejected:
        out += ["", "## Rejected ideas (paper-tracked so we learn whether rejecting them was right)", "",
                "Edge here is a bet AGAINST the idea's implied direction: positive = good rejection, negative = we threw away a winner.", "",
                rejection_summary(today), "",
                "| id | flagged | ticker | implied | stage | ref | then | move | edge | why rejected | idea |",
                "|---|---|---|---|---|---|---|---|---|---|---|"]
        for lead in rejected[-150:]:
            try:
                s = _lead_score(lead, today)
            except Exception:
                continue
            out.append(f"| {lead['id']} | {lead['flagged']} | {lead['ticker']} | {lead.get('implied') or '-'} | {lead.get('stage')} | "
                       f"{lead['ref']:.4g} | {s['now']:.4g} | {_fmt(s['move'])} | {_fmt(s['edge'])} | "
                       f"{lead.get('reason', '')[:120]} | {lead['idea'][:120]} |")
    text = "\n".join(out) + "\n"
    _dir().mkdir(parents=True, exist_ok=True)
    (_dir() / "REPORT.md").write_text(text)
    if chart and curve:
        try:
            _draw(curve, "paper account" if curve is account else "trades alone, before costs", missing)
        except Exception:
            log.exception("equity chart failed")
    return text


def _draw(curve: list[tuple[str, float]], label: str, missing: set[str]) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    spy = [(d, c) for d, _, _, _, c in _last_known("SPY", missing) if d <= curve[-1][0]]
    spy = [x for x in spy if x[0] <= curve[0][0]][-1:] + [x for x in spy if x[0] > curve[0][0]]
    fig, ax = plt.subplots(figsize=(8, 3.5))
    ax.plot([dt.date.fromisoformat(d) for d, _ in curve], [e for _, e in curve], label=label)
    if spy:
        ax.plot([dt.date.fromisoformat(max(d, curve[0][0])) for d, _ in spy], [curve[0][1] * (c + paid_out("SPY", spy[0][0], d)) / spy[0][1] for d, c in spy], label="SPY with dividends", alpha=0.7)
    ax.set_title("Paper equity vs SPY")
    ax.legend()
    fig.tight_layout()
    fig.savefig(_dir() / "equity.png", dpi=120)
    plt.close(fig)
