"""One look at every US-listed stock after each close: who moved most, who doubled within five sessions, whose trading was halted. No model.
The movers go into the daily export, so that whatever the desk had no idea about can be studied. Two kinds are looked at for a short (`_fade`):

Doubled (knowledge/replay/2026-12/doubled.md): stocks that close at least twice as high as five sessions before, at $5+ and $20M+ a day, then lag similar
stocks by 10 to 12% in a week, in 2015 to 2021 as in 2021 to 2026. Shorted at the next open with a stop at +50%, 1% fees and dear borrowing: +4.5% a trade since
2021 (644, t 3.0), but only +3.3% (254, t 1.4) in 2015 to 2021: once the price table was corrected it failed its fixed test. So it is only watched (`trade: false`).
Halted (halts.md): stocks whose trading the exchange paused because the price moved too fast (code LUDP), and which ended the day up. Same trade: +6.1% in a fixed test
on June 2021 to September 2025, but only +0.8% since. After any such halt, up or down, similar stocks did 9 to 10% better in a week.
Both kinds go on lagging for a month (sessions 6 to 20: -8 to -19%, in every period), so nobody buys one for 28 days.
Both only count where the shares can really be borrowed."""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from .config import load_yaml
from .db import Item, Lead, Thesis, kv_get, kv_set, log_decision, rules_todo, select, session, utcnow

log = logging.getLogger(__name__)
UA = {"User-Agent": "Mozilla/5.0"}
BAN_DAYS = 28                                                              # calendar days, about 20 sessions
PAUSES = (0, 9, 19, 59, 119, 239)        # minutes to wait before each try of a session's scan: when Yahoo is refusing, it often does for hours
TRIES = len(PAUSES)
NY = ZoneInfo("America/New_York")
LIST = "https://www.nasdaqtrader.com/dynamic/symdir/nasdaqtraded.txt"      # every security listed in the US, updated daily
NOT_COMMON = re.compile(r"warrant|\bright|\bunits?\b|preferred|\bnotes?\b|debenture|%|\betn\b|\bfund\b", re.I)


KINDS = {   # what happened, why it should fade
    "doubled": ("Up {run:.0f}% in five sessions", "Such runs mostly fade within a week: 898 cases since 2015, no model opinion.",
                "{s} at least doubled by {day}. Such stocks then lagged similar ones by 10 to 12% in a week."),
    "halted": ("Trading halted for moving too fast on {day}, up {move:.0f}% that day", "Such spikes mostly fade within a week: 503 cases since 2021, no model opinion.",
               "{s} was halted and closed up on {day}. Such stocks then lagged similar ones by 10 to 13% in a week."),
}
HALTS = "https://www.nasdaqtrader.com/rss.aspx?feed=tradehalts&haltdate="      # all US exchanges


def _cfg(kind: str = "doubled") -> dict[str, Any]:
    return {"enabled": False, "trade": True, "min_run": 2.0, "min_price": 5.0, "min_dollar_volume_usd": 2e7, "max_borrow_fee_pct": 200, "dedupe_days": 14,
            "max_open": 5, "time_stop_days": 5, "exits": {}} | (load_yaml("strategy.yaml").get(kind) or {})


_empty: dict[dt.date, dt.datetime] = {}      # days the exchange answered with no halt of any kind, and when it was asked


def halts(day: dt.date) -> set[str]:
    """Symbols paused that day by the limit on fast moves. Raises LookupError when the list is empty altogether: right on a holiday, but on 79 of 1,398 past sessions
    it was a fault, and a second request got the list. So nothing is taken as "no halts"; it is asked again, at most once an hour."""
    if day in _empty and utcnow() - _empty[day] < dt.timedelta(hours=1):
        raise LookupError("the list was empty")
    r = httpx.get(HALTS + f"{day:%m%d%Y}", headers={"User-Agent": "tradebot research"}, timeout=30)
    r.raise_for_status()
    items, out = re.findall(r"<item>(.*?)</item>", r.text, re.S), set()
    said = re.search(r"<ndaq:numItems>(\d+)<", r.text)
    if len(items) < (int(said[1]) if said else 1) or not items or f"<ndaq:HaltDate>{day:%m/%d/%Y}<" not in r.text:      # empty, cut off, or another day's
        _empty[day] = utcnow()
        raise LookupError("the list is empty or incomplete")
    for x in items:
        f = {k: v.strip() for k, v in re.findall(r"<ndaq:(\w+)>(.*?)</ndaq:", x, re.S)}
        if f.get("ReasonCode") == "LUDP" and f.get("HaltDate") == f"{day:%m/%d/%Y}":
            out.add(f.get("IssueSymbol", "").upper())
    return out


def flag(symbol: str, shorted: bool = False) -> str | None:
    """Why nobody should buy this stock now. With `shorted`: only if a rule that trades has shorted such stocks."""
    with session() as db:
        for kind, key, text in (("halted", "scan_halts", "trading was halted for moving too fast on {}; such stocks then lagged similar ones by 9 to 10% in a week"),
                                ("doubled", "scan_doubled", "it at least doubled within five sessions up to {}; such stocks then lagged similar ones by 10 to 12% in a week")):
            if shorted and not _cfg(kind)["trade"]:
                continue
            day = json.loads(kv_get(db, key, "{}")).get(symbol.upper())
            if day and (utcnow().date() - dt.date.fromisoformat(day)).days <= BAN_DAYS:
                return text.format(day) + " and by about as much again in the three weeks after"
    return None


def _halt_list(day: dt.date) -> set[str]:
    """The day's halts, asked for once. Also fills in days of the last month that were never read, so that `flag` knows them."""
    with session() as db:
        known, read = json.loads(kv_get(db, "scan_halts", "{}")), set(json.loads(kv_get(db, "scan_halts_read", "[]")))
    found = {} if day.isoformat() in read else {day: halts(day)}      # raises when there is no answer: then nothing is marked as read
    for back in range(1, BAN_DAYS + 1):
        d = day - dt.timedelta(days=back)
        if d.weekday() < 5 and d.isoformat() not in read:
            try:
                found[d] = halts(d)
                time.sleep(0.3)
            except LookupError:                    # a holiday, or a fault: the next evening asks again
                continue
            except Exception as e:
                log.info("no list of halts for %s: %s", d, type(e).__name__)
                break
    for d in sorted(found):
        known |= {s: d.isoformat() for s in sorted(found[d]) if known.get(s, "") < d.isoformat()}
    if found:
        oldest = (day - dt.timedelta(days=BAN_DAYS + 3)).isoformat()
        with session() as db:
            kv_set(db, "scan_halts", json.dumps({s: d for s, d in known.items() if d >= oldest}))
            kv_set(db, "scan_halts_read", json.dumps(sorted(d for d in read | {x.isoformat() for x in found} if d >= oldest)))
    return {s for s, d in known.items() if d == day.isoformat()}


def _doubled_lately(px: dict[str, list[float]], day: dt.date, c: dict[str, Any], most: int = 80) -> None:
    """Remember every stock that doubled within five sessions during the last month, for `flag`."""
    from . import market
    with session() as db:
        known = json.loads(kv_get(db, "scan_doubled", "{}"))
    oldest = day - dt.timedelta(days=BAN_DAYS)
    up = lambda v: [i for i in range(5, len(v)) if v[i] >= c["min_run"] * v[i - 5] and v[i] >= c["min_price"]]
    asked = 0
    for s, v in sorted(px.items()):
        i = up(v)
        if market.is_down():                               # the next evening finds the rest
            break
        if not i or (s in known and i[-1] < len(v) - 1) or asked >= most:      # an older run that is already on the list
            continue
        asked += 1
        try:
            b = market.bars(s, "3mo")
            hit = [j for j in up([x["c"] for x in b]) if _day_of(b[j]) >= oldest
                   and sum(x["c"] * x["v"] for x in b[max(0, j - 19):j + 1]) / min(j + 1, 20) >= c["min_dollar_volume_usd"]]
            if hit and not market.splits(s) and not market.is_fund(s):
                known[s] = _day_of(b[hit[-1]]).isoformat()
        except Exception as e:
            log.info("could not look back at %s: %s", s, type(e).__name__)
    with session() as db:
        kv_set(db, "scan_doubled", json.dumps({s: d for s, d in known.items() if d >= oldest.isoformat()}))


_list: list[str] = []
_px: dict[dt.date, dict[str, list[float]]] = {}            # what Yahoo has answered so far for the session being looked at
_refused: set[str] = set()                                  # stocks it gave no answer about in the last round


def universe() -> list[str]:
    """Every US common stock. The last list we got does when today's does not come: it changes by a few names a day."""
    try:
        r = httpx.get(LIST, headers={"User-Agent": "tradebot research"}, timeout=60)
        r.raise_for_status()
        got = [x["Symbol"] for x in csv.DictReader(io.StringIO(r.text), delimiter="|") if x.get("ETF") == "N" and x.get("Test Issue") == "N"
               and (x["Symbol"] or "").isalpha() and not NOT_COMMON.search(x["Security Name"] or "")]
        if not got or "File Creation Time" not in r.text[-200:]:
            raise LookupError("the list of stocks came empty or cut off")
        _list[:] = got
    except Exception as e:
        if not _list:
            raise
        log.warning("no list of stocks today, using the last one: %s", type(e).__name__)
    return list(_list)


def closes(symbols: list[str], day: dt.date, pause: float = 0.25) -> dict[str, list[float]]:
    """Daily closes of about a month up to `day` for each stock that traded that day; 20 stocks a request, about 6 requests a second.
    Those Yahoo gave no answer about are left in `_refused`."""
    failed = [0]                                          # chunks in a row that Yahoo refused: after five, stop asking
    _refused.clear()

    def one(chunk: list[str]) -> dict[str, list[float]]:
        for attempt in range(3):
            if failed[0] >= 5:
                break
            try:
                r = httpx.get("https://query1.finance.yahoo.com/v8/finance/spark", params={"symbols": ",".join(chunk), "range": "1mo", "interval": "1d"},
                              headers=UA, timeout=20)
                if r.status_code == 404:                  # none of the twenty is known: an answer too
                    return {}
                r.raise_for_status()
                out = {}
                for s, d in r.json().items():
                    rows = [(t, c) for t, c in zip(d.get("timestamp") or [], d.get("close") or []) if c]
                    if rows and dt.datetime.fromtimestamp(rows[-1][0], NY).date() == day:
                        out[s] = [c for _, c in rows]
                failed[0] = 0
                return out
            except Exception:
                time.sleep(2 * (attempt + 1))
            finally:
                time.sleep(pause)
        else:
            failed[0] += 1
        _refused.update(chunk)
        return {}
    chunks = [symbols[i:i + 20] for i in range(0, len(symbols), 20)]
    with ThreadPoolExecutor(2) as ex:
        return {k: v for d in ex.map(one, chunks) for k, v in d.items()}


def _now() -> dt.datetime:
    return dt.datetime.now(NY)


def last_session() -> dt.date | None:
    """The last finished US session, or None while the market is open."""
    from . import market
    from .simbroker import market_open
    if market_open("SPY"):
        return None
    return market.bars("SPY", "5d")[-1]["t"].replace(tzinfo=dt.UTC).astimezone(NY).date()


def run() -> list[int]:
    """Once after every US session. Returns ids of new theses."""
    now = _now()
    if now.weekday() < 5 and dt.time(9, 0) <= now.time() < dt.time(16, 40):       # leaves time for the closing prices to settle
        return []
    d = now.date() - dt.timedelta(days=now.time() < dt.time(16, 40))
    while d.weekday() > 4:
        d -= dt.timedelta(days=1)
    with session() as db:
        read = d.isoformat() in json.loads(kv_get(db, "scan_halts_read", "[]"))
    if not read:                                         # before Yahoo is asked for anything: the ban on halted stocks must not wait for it
        try:
            _halt_list(d)
        except LookupError:                          # a holiday; on a session day the look at the whole market below asks again and says so
            log.info("no halts at all listed for %s", d)
        except Exception as e:
            log.warning("no list of trading halts for %s: %s", d, type(e).__name__)
    day = last_session()
    with session() as db:
        if day is None or kv_get(db, "scan_day") == day.isoformat():
            return []
        tried = json.loads(kv_get(db, "scan_tries", "{}"))
        n = tried.get(day.isoformat(), 0)
        if n >= TRIES or tried.get("next", "") > now.isoformat():       # Yahoo is refusing: leave it alone, live prices come from there too
            return []
    stocks = universe()                                  # before the try is counted: this is not Yahoo
    tries = {day.isoformat(): n + 1, "next": (now + dt.timedelta(minutes=PAUSES[n + 1] if n + 1 < TRIES else 0)).isoformat()}
    with session() as db:
        kv_set(db, "scan_tries", json.dumps(tries))
    new = closes([s for s in stocks if s not in _px.get(day, {})], day)      # a repeated look only asks for what is missing
    px = _px.get(day, {}) | new
    _px.clear()
    _px[day] = px
    missing = sum(s not in px for s in stocks)           # about 3% on a normal day: stocks that did not trade
    with session() as db:
        kv_set(db, "scan_tries", json.dumps(tries | {"missing": missing}))
    if missing > .1 * len(stocks):                       # half a market is no market: try again on a later pass, and take what there is on the last
        log.warning("market scan: %s of %s stocks are missing (try %s of %s)", missing, len(stocks), n + 1, TRIES)
        if n + 1 < TRIES or not px:
            return []
    c, h, ids, open_ends, paused = _cfg(), _cfg("halted"), [], int(bool(_refused)), set()
    try:
        paused = _halt_list(day)
    except Exception as e:
        open_ends += 1
        log.warning("no list of trading halts for %s: %s", day, type(e).__name__)
    open_ends += bool(paused & set(stocks) - px.keys())   # it was halted, so it traded: Yahoo left it out
    for s, v in sorted(px.items()):
        # The price feed sometimes leaves a session out, so the first look is generous; _fade counts the sessions properly.
        for kind, cfg, hit in (("doubled", c, len(v) >= 6 and v[-1] >= c["min_run"] * min(v[-7:-1])), ("halted", h, s in paused)):
            if hit and cfg["enabled"] and v[-1] >= cfg["min_price"]:
                try:
                    ids += _fade(s, day, kind, last=n + 1 >= TRIES)
                except Exception as e:
                    open_ends += 1
                    log.info("%s check failed for %s: %s", kind, s, type(e).__name__)
    with session() as db:                               # these two do not depend on the lists that may be missing, and are needed tonight
        movers = json.loads(kv_get(db, "scan_movers", "null")) or {}
    first = movers.get("day") != day.isoformat()
    _doubled_lately(px if first else new, day, c)
    if first:
        movers = {"day": day.isoformat(), "stocks": len(px), "missing": missing, "movers": _movers(px, day)}
        with session() as db:
            kv_set(db, "scan_movers", json.dumps(movers))
    movers = movers["movers"]
    if open_ends and n + 1 < TRIES:                      # the whole look is repeated on the next pass; what was opened now is not opened twice
        return ids
    with session() as db:
        kv_set(db, "scan_day", day.isoformat())
    _px.clear()
    log.info("market scan %s: %s stocks, %s missing, %s movers, %s halted, %s shorted", day, len(px), missing, len(movers), len(paused), len(ids))
    return ids


def _day_of(bar: dict[str, Any]) -> dt.date:
    return bar["t"].replace(tzinfo=dt.UTC).astimezone(NY).date()


def _movers(px: dict[str, list[float]], day: dt.date, n: int = 60, floor: float = 2e7) -> list[dict[str, Any]]:
    """The biggest one-day moves in stocks that trade $20M+ a day, and whether the desk had anything on them beforehand."""
    from . import market
    top = sorted((s for s, v in px.items() if len(v) >= 6 and v[-1] >= 3), key=lambda s: -abs(px[s][-1] / px[s][-2] - 1))[:4 * n]
    since, out = utcnow() - dt.timedelta(days=5), []
    with session() as db:
        named = {str(t).upper() for x in db.scalars(select(Lead.tickers).where(Lead.created_at >= since)) for t in (x or [])}
        filed = {str((m or {}).get("ticker", "")).upper() for m in db.scalars(select(Item.meta).where(Item.observed_at >= since, Item.source.startswith("sec/")))}
    for s in top:
        if market.is_down():
            break
        try:
            b = market.bars(s, "3mo")
            dv = sum(x["c"] * x["v"] for x in b[-21:-1]) / max(len(b[-21:-1]), 1)
            if dv >= floor and len(b) >= 6 and _day_of(b[-1]) == day:
                usual = [abs(y["c"] / x["c"] - 1) for x, y in zip(b[-42:-2], b[-41:-1])] if len(b) > 42 else [abs(y["c"] / x["c"] - 1) for x, y in zip(b[:-2], b[1:-1])]
                out.append({"symbol": s, "name": s, "day_pct": round((b[-1]["c"] / b[-2]["c"] - 1) * 100, 1), "usual_pct": round(100 * sum(usual) / len(usual), 1), "five_day_pct": round((b[-1]["c"] / b[-6]["c"] - 1) * 100, 1),
                            "usd_m_a_day": round(dv / 1e6), "had_lead": s in named, "had_filing": s in filed})
        except Exception:
            continue
    out.sort(key=lambda x: -abs(x["day_pct"]))
    out = out[:n] + sorted(out[n:], key=lambda x: -abs(x["day_pct"]) / max(x["usual_pct"], .5))[:n // 4]       # and those that are smaller but rare for this share: the evening's look-back wants them
    for x in out:
        try:
            x["name"] = market.name(x["symbol"])
        except Exception:
            pass
    return out


def _fade(s: str, day: dt.date, kind: str, last: bool = True) -> list[int]:
    """Short it if it really happened and the shares can be borrowed. Raises when something could not be looked up, so that it is asked again."""
    from . import borrow, cash, ledger, market, recorder
    c, since = _cfg(kind), utcnow() - dt.timedelta(days=_cfg(kind)["dedupe_days"] - .5)      # counted in evenings: to the minute, the 14th day hung on which pass came first
    with session() as db:                                     # one trade per stock; a rule that is only watched writes its case down whatever the other one did
        if db.scalar(select(Thesis.id).where(Thesis.ticker == s, Thesis.opened_at >= since, Thesis.security_type.in_(list(KINDS) if c["trade"] else [kind])).limit(1)):
            return []
    b = market.bars(s, "3mo")
    if _day_of(b[-1]) != day and not last:
        raise LookupError("the chart does not have the day yet")
    if len(b) < 21 or _day_of(b[-1]) != day:
        return []
    dv, run_, move = sum(x["c"] * x["v"] for x in b[-20:]) / 20, b[-1]["c"] / b[-6]["c"], b[-1]["c"] / b[-2]["c"]
    if dv < c["min_dollar_volume_usd"] or b[-1]["c"] < c["min_price"] or (run_ < c["min_run"] if kind == "doubled" else move <= 1):
        return []
    if market.is_fund(s) or market.splits(s):                 # a recent split: the rise may be bookkeeping
        return []
    if borrow.look(s) is None and not last:
        raise LookupError("no list of shares to borrow yet")
    lend, why = borrow.look(s), borrow.problem(s, c["max_borrow_fee_pct"])
    driver, mechanism, summary = (x.format(s=s, day=day, run=(run_ - 1) * 100, move=(move - 1) * 100) for x in KINDS[kind])
    if why or not c["trade"]:                                 # still tracked: what the unborrowable ones do, and what a rule that is only watched would have done
        if ledger.reject(s, "short", kind, why or "this rule is only watched: it did not pass its test", driver) is None and not last:
            raise LookupError("no price to write it down with")
        return []
    bare = cash.no_numbers(s)                                 # mostly small foreign listings: the best shorts of all, 196 cases in 2022 to 2025 and 129 since
    exits = c["exits"] | ({"risk_multiplier": c["no_numbers_risk_multiplier"]} if bare and c.get("no_numbers_risk_multiplier") else {})
    with session() as db:
        th = Thesis(ticker=s, security_type=kind, direction="short", tier="small", probability=.65, expected_move_pct=10, horizon_days=7, checks=[], catalysts=[],
                    driver=driver, mechanism=mechanism, kill_criteria=["A takeover offer above the price"], summary=summary,
                    evidence=[{"note": f"run {run_:.2f}, day {move:.2f}, ${dv / 1e6:.0f}M a day, borrow {lend[0]:.0f}% a year, {lend[1]:,} shares" + (", no US quarterly numbers" if bare else "")}],
                    meta={"source": kind, "full_diligence_done": True, "enter": "next_open", "no_prediction": True, "time_stop_days": c["time_stop_days"], "exits": exits,
                          "max_borrow_fee_pct": c["max_borrow_fee_pct"]})
        db.add(th)
        db.flush()
        log_decision(db, "thesis_opened", th.id, tier="small", ticker=s, summary=th.summary, source=kind)
        rules_todo(db, {th.id: 0})
        tid = th.id
    recorder.on_thesis(tid)
    return [tid]
