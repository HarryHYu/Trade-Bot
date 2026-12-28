"""Free market data from Yahoo's chart endpoint: US/ASX stocks, ETFs, futures (CL=F), forex (AUDUSD=X).
Used for the 'already noticed?' check and the quant timing layer. Not used for order fills."""
from __future__ import annotations

import datetime as dt
import re
import statistics
import time
from collections.abc import Collection
from functools import lru_cache
from typing import Any

import httpx

UA = {"User-Agent": "Mozilla/5.0"}


HOSTS = ("query1", "query2")
_down = [0, 0.0]         # calls in a row without an answer, and when the last one was


class Unknown(LookupError):
    """Yahoo knows no such symbol. Every other failure means that it did not answer."""


def is_down() -> bool:
    """Yahoo has not answered the last five calls."""
    return _down[0] >= 5 and time.time() - _down[1] < 120


def chart(symbol: str, timeout: float = 15, **params: str) -> dict[str, Any]:
    """Yahoo's chart answer for one symbol. Three tries on two servers: a single hiccup must not cost a trade or a whole trading pass.
    Only one try while Yahoo is not answering at all."""
    why = ""
    for n in range(1 if is_down() else 3):
        if n:
            time.sleep(.3 * n)
        try:
            r = httpx.get(f"https://{HOSTS[n % 2]}.finance.yahoo.com/v8/finance/chart/{symbol}", params=params, headers=UA, timeout=timeout)
            code = getattr(r, "status_code", 200)
            if code != 404:
                out = r.json()["chart"]["result"][0]
                _down[0] = 0
                return out
            why = "unknown symbol"
            break
        except Exception as e:
            why = type(e).__name__
    if why == "unknown symbol":
        raise Unknown(f"no prices for {symbol}: {why}")
    _down[:] = [_down[0] + 1, time.time()]
    raise LookupError(f"no prices for {symbol}: {why}")


def dollars_for(cur: str, ask: Any) -> float:
    """Dollars for one unit of a currency. Asked the other way round (won for a dollar): Yahoo rounds its answer to four places, 0.0007 for a won that is worth 0.000747,
    so that a Korean position was worth 6% too little, a Jakarta one 85% too much, and either would have jumped with the last figure."""
    try:
        per = float(ask(f"{cur}=X")["meta"]["regularMarketPrice"])
        if per > 0:
            return 1 / per
    except Exception:
        pass
    r = float(ask(f"{cur}USD=X")["meta"]["regularMarketPrice"])
    if not r >= .01:                            # nothing, or a figure that rounding has spoiled
        raise LookupError(f"no exchange rate for {cur}")
    return r


def fill_gaps(symbol: str, res: dict[str, Any], look: int = 15) -> None:
    """Yahoo sometimes leaves the latest finished day empty for a while. Rebuild such days from hourly bars, in place;
    a skipped day would hide a move and shift every 1-day and 5-day return."""
    ts, q = res.get("timestamp") or [], res["indicators"]["quote"][0]
    holes = [i for i in range(max(0, len(ts) - look), len(ts)) if q["close"][i] is None]
    if not holes:
        return
    try:
        h = chart(symbol, range="1mo", interval="1h")
        hq = h["indicators"]["quote"][0]
        for i in holes:
            end = ts[i] + 23 * 3600 if i + 1 >= len(ts) else min(ts[i + 1], ts[i] + 23 * 3600)
            k = [j for j, t in enumerate(h["timestamp"]) if ts[i] <= t < end and hq["close"][j] is not None]
            if k:
                q["open"][i], q["close"][i] = hq["open"][k[0]], hq["close"][k[-1]]
                q["high"][i], q["low"][i] = max(hq["high"][j] for j in k), min(hq["low"][j] for j in k)
                if q.get("volume"):
                    q["volume"][i] = sum(hq["volume"][j] or 0 for j in k)
    except Exception:
        return


def one_row_a_day(res: dict[str, Any]) -> None:
    """Yahoo can send a finished day twice, once as the day's bar and once as a live row (every Australian stock after its close).
    Merge rows of the same exchange day, in place, keeping the first row's time; otherwise the 1-day return reads 0%."""
    ts, q = res.get("timestamp") or [], res["indicators"]["quote"][0]
    off = (res.get("meta") or {}).get("gmtoffset") or 0
    rows: list[dict[str, Any]] = []
    for i, t in enumerate(ts):
        r = {"t": t} | {k: (q.get(k) or [None] * len(ts))[i] for k in ("open", "high", "low", "close", "volume")}
        if rows and (rows[-1]["t"] + off) // 86400 == (t + off) // 86400:
            p = rows[-1]
            if r["close"] is None:
                continue
            if p["close"] is not None:
                hi, lo = [x for x in (p["high"], r["high"]) if x is not None], [x for x in (p["low"], r["low"]) if x is not None]
                r |= {"open": p["open"] if p["open"] is not None else r["open"], "high": max(hi, default=None), "low": min(lo, default=None),
                      "volume": max(p["volume"] or 0, r["volume"] or 0)}
            rows[-1] = r | {"t": p["t"]}
        else:
            rows.append(r)
    res["timestamp"] = [r["t"] for r in rows]
    for k in ("open", "high", "low", "close", "volume"):
        q[k] = [r[k] for r in rows]


def _answered(symbol: str, res: dict[str, Any]) -> dict[str, Any]:
    """Yahoo sometimes answers for a stock it knows with a chart that has no day in it. That is no answer: taken as one it reads "no split", "no dividend",
    "nothing traded", and a filing or an idea is put aside for good."""
    if not res.get("timestamp"):
        raise LookupError(f"no prices for {symbol}: an empty chart")
    return res


def bars(symbol: str, range_: str = "6mo", interval: str = "1d") -> list[dict[str, Any]]:
    """Never empty: raises LookupError when there is nothing."""
    res = _answered(symbol, chart(symbol, range=range_, interval=interval))
    if interval == "1d":
        fill_gaps(symbol, res)
        one_row_a_day(res)
    q = res["indicators"]["quote"][0]
    out = []
    for i, ts in enumerate(res.get("timestamp") or []):
        if q["close"][i] is None:
            continue
        out.append(dict(t=dt.datetime.fromtimestamp(ts, dt.UTC).replace(tzinfo=None),
                        o=q["open"][i], h=q["high"][i], l=q["low"][i], c=q["close"][i], v=q["volume"][i] or 0))
    if not out:
        raise LookupError(f"no prices for {symbol}: an empty chart")
    return out


def snapshot(symbol: str) -> dict[str, Any]:
    """Price action summary for the research prompt: returns, volatility, volume anomaly, trend."""
    b = bars(symbol, "1y")
    if len(b) < 30:
        return {"symbol": symbol, "error": "not enough history"}
    c = [x["c"] for x in b]
    rets = [c[i] / c[i - 1] - 1 for i in range(1, len(c))]
    vol20 = statistics.pstdev(rets[-20:]) * (252 ** 0.5)
    v = [x["v"] for x in b]
    vavg = statistics.mean(v[-60:-5]) or 1

    def ret(n: int) -> float | None:
        return round((c[-1] / c[-1 - n] - 1) * 100, 1) if len(c) > n else None

    return {"symbol": symbol, "last": round(c[-1], 4), "ret_5d_pct": ret(5), "ret_20d_pct": ret(20),
            "ret_60d_pct": ret(60), "ret_250d_pct": ret(min(250, len(c) - 1)),
            "ann_vol_20d_pct": round(vol20 * 100, 1), "volume_5d_vs_60d": round(statistics.mean(v[-5:]) / vavg, 2),
            "above_50dma": c[-1] > statistics.mean(c[-50:]), "pct_from_52w_high": round((c[-1] / max(c) - 1) * 100, 1)}


def move_since(symbol: str, since: dt.datetime) -> float | None:
    """% move from the first close on/after `since` to now. Answers 'has the price already reacted?'"""
    b = [x for x in bars(symbol, "1y") if x["t"] >= since - dt.timedelta(days=1)]
    if len(b) < 2:
        return None
    return round((b[-1]["c"] / b[0]["c"] - 1) * 100, 1)


def name(symbol: str) -> str:
    """Company name as Yahoo has it, or the symbol itself (not remembered: next time it may answer)."""
    try:
        return _name(symbol)
    except Exception:
        return symbol


@lru_cache(maxsize=2048)
def _name(symbol: str) -> str:
    m = chart(symbol, range="1d")["meta"]
    return m.get("longName") or m["shortName"]


_LEGAL = re.compile(r"(?i)[\s,]+(?:the|inc|incorporated|corp|corporation|co|company|companies|ltd|limited|plc|llc|lp|l\.p|n\.v|s\.a|s\.e|se|ag|holdings?|group|class [a-c]|common stock|joint stock)\.?$")


_called: dict[str, str] = {}


def called(symbol: str) -> str:
    """For people: "TeraWulf (WULF)". A symbol alone, "2513.HK", says nothing to the owner. Without an answer from Yahoo it stays the symbol, until the next time."""
    if symbol not in _called:
        s = symbol if is_down() else " ".join(name(symbol).split())
        if s == symbol:
            return symbol
        while (short := _LEGAL.sub("", s)) != s:
            s = short
        _called[symbol] = f"{s if len(s) <= 34 else s[:34].rsplit(' ', 1)[0]} ({symbol})"
    return _called[symbol]


def splits(symbol: str) -> list[tuple[dt.date, float]]:
    """(day, new shares per old share) for the splits of the last month. A 1-for-10 reverse split is 0.1."""
    res = _answered(symbol, chart(symbol, range="1mo", interval="1d", events="split"))
    off = (res.get("meta") or {}).get("gmtoffset") or 0
    return sorted((dt.datetime.fromtimestamp(e["date"] + off, dt.UTC).date(), e["numerator"] / e["denominator"])
                  for e in ((res.get("events") or {}).get("splits") or {}).values() if e.get("numerator") and e.get("denominator"))


def dividends(symbol: str) -> list[tuple[dt.date, float]]:
    """(day from which the buyer no longer gets it, amount per share in the stock's own currency) for the last month."""
    res = _answered(symbol, chart(symbol, range="1mo", interval="1d", events="div"))
    off = (res.get("meta") or {}).get("gmtoffset") or 0
    return sorted((dt.datetime.fromtimestamp(e["date"] + off, dt.UTC).date(), e["amount"])
                  for e in ((res.get("events") or {}).get("dividends") or {}).values() if e.get("amount"))


def is_fund(symbol: str) -> bool:
    """ETFs and other funds issue shares every day as a matter of routine."""
    return chart(symbol, range="1d")["meta"]["instrumentType"] != "EQUITY"


def _holidays(year: int) -> set[dt.date]:
    """Days on which the New York exchanges are closed (rules since 2022)."""
    nth = lambda m, wd, n: (d := dt.date(year, m, 1)) + dt.timedelta(days=(wd - d.weekday()) % 7 + 7 * (n - 1))
    a, b, c = year % 19, year // 100, year % 100                                  # Easter, for Good Friday
    d = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - c % 4) % 7
    f = d + e - 7 * ((a + 11 * d + 22 * e) // 451) + 114
    may = dt.date(year, 5, 31)
    fixed = [dt.date(year, 1, 1), dt.date(year, 6, 19), dt.date(year, 7, 4), dt.date(year, 12, 25)]
    moved = {x + dt.timedelta(days={5: -1, 6: 1}.get(x.weekday(), 0)) for x in fixed if not (x.month == 1 and x.weekday() == 5)}      # a New Year on a Saturday is not made up for
    return moved | {nth(1, 0, 3), nth(2, 0, 3), dt.date(year, f // 31, f % 31 + 1) - dt.timedelta(days=2), may - dt.timedelta(days=may.weekday()), nth(9, 0, 1), nth(11, 3, 4)}


def sessions_later(day: dt.date, n: int, us: bool = True, closed: Collection[dt.date] = ()) -> dt.date:
    """The n-th trading day after `day`; outside the US every weekday counts as one, but for the days in `closed`."""
    while n > 0:
        day += dt.timedelta(days=1)
        n -= day.weekday() < 5 and day not in (_holidays(day.year) if us else closed)
    return day
