"""How long a company's cash lasts, from its own reports at the SEC. No model.
Wild stocks with cash for less than two quarters lag similar stocks by about 4% over the next 20 sessions: 3,912 cases in 2022 to September 2025
(all four years), 2,339 since. The rule was fixed before the older years were opened: knowledge/replay/2026-12/cash.md."""
from __future__ import annotations

import datetime as dt
import json
import logging
import time
from typing import Any

from .config import load_yaml
from .db import utcnow

log = logging.getLogger(__name__)
FORMS = ("10-Q", "10-K", "10-KT", "10-QT")
CASH = ("CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "Cash",
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsIncludingDisposalGroupAndDiscontinuedOperations")
SHORT_TERM = ("ShortTermInvestments", "MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecuritiesCurrent")
TOTAL = "CashCashEquivalentsAndShortTermInvestments"
INCOME = ("OperatingIncomeLoss", "NetIncomeLoss", "ProfitLoss")
PROFIT = 99.0                              # quarters of cash of a company that does not lose money
_cache: dict[str, tuple[float, dict[str, Any] | None]] = {}
_down = [0.0]                              # until when the SEC is left alone after it did not answer


def _cfg() -> dict[str, Any]:
    return {"enabled": False, "min_quarters": 2, "min_daily_swing_pct": 4.0, "min_dollar_volume_usd": 2e6, "min_price": 1.0} | (load_yaml("strategy.yaml").get("cash") or {})


def _days(e: dict[str, Any]) -> int:
    return (dt.date.fromisoformat(e["end"]) - dt.date.fromisoformat(e["start"])).days


def read(facts: dict[str, Any], today: dt.date) -> dict[str, Any] | None:
    """The last reported quarter: {left, cash, loss, end, filed}. None when the company files no 10-Q or 10-K; {} when it does but the numbers
    cannot be read (labels of its own, or nothing new for a year)."""
    g = facts.get("us-gaap") or {}
    if not any(e.get("form", "").removesuffix("/A") in FORMS for t in g.values() for u in t.get("units", {}).values() for e in u):
        return None

    def rows(tag: str) -> list[dict[str, Any]]:
        out = {}                                       # a later report of the same period replaces the earlier one
        for e in sorted((g.get(tag) or {}).get("units", {}).get("USD", []), key=lambda e: e["filed"]):
            if e.get("form", "").removesuffix("/A") in FORMS:
                out[e.get("start"), e["end"]] = e
        return list(out.values())

    flows = {t: [e for e in rows(t) if e.get("start")] for t in INCOME}
    ends = [e["end"] for v in flows.values() for e in v]
    if not ends or (today - dt.date.fromisoformat(max(ends))).days > 400:
        return {}
    end = max(ends)
    quarter = None
    for t in INCOME:
        now = [e for e in flows[t] if e["end"] == end]
        if short := [e for e in now if 60 <= _days(e) <= 120]:
            quarter = short[0]["val"]
        elif now:                                      # a year, or a year to date: take off the quarters already reported, else the average
            e = max(now, key=_days)
            before = {x["end"]: x for x in flows[t] if 60 <= _days(x) <= 120 and x["start"] >= e["start"] and x["end"] < end}
            n, val, days = round(_days(e) / 91), e["val"], _days(e)
            if n > 1 and len(before) == n - 1:
                val, days = val - sum(x["val"] for x in before.values()), days - sum(_days(x) for x in before.values())
            quarter = val if 80 <= days <= 100 else val * 91 / max(days, 1)
        if quarter is not None:
            break
    at = lambda t: next((e for e in rows(t) if e["end"] == end), None)
    have = next((e for t in CASH if (e := at(t))), None)
    total = at(TOTAL)
    if have is None and total is None or quarter is None:
        return {}
    cash = max((have["val"] if have else 0) + max([e["val"] for t in SHORT_TERM if (e := at(t))] or [0]), total["val"] if total else 0)
    return {"left": cash / -quarter if quarter < 0 else PROFIT, "cash": cash, "loss": max(0, -quarter), "end": end, "filed": (have or total)["filed"]}


_hollow: dict[str, int] = {}


class Hollow(LookupError):
    """The SEC answered with nothing in it."""


def look(ticker: str) -> dict[str, Any] | None:
    """As read(), looked up at the SEC at most twice a day. Raises when the SEC cannot be reached: that is not the same as having no numbers."""
    tk = ticker.upper()
    hit = _cache.get(tk)
    if hit and time.time() - hit[0] < 43200:
        return hit[1]
    if time.time() < _down[0]:
        raise ConnectionError("the SEC did not answer a moment ago")
    try:
        out = _ask(tk)
    except Hollow:                                         # the SEC is there; only this one answer was empty
        _hollow[tk] = _hollow.get(tk, 0) + 1
        if _hollow[tk] < 6:
            raise
        _hollow.pop(tk)
        out = {}                                           # an hour of it: that is all the SEC has
    except Exception:
        _down[0] = time.time() + 120                       # a list of 80 stocks must not wait 30 seconds for each
        raise
    if len(_cache) > 2000:
        _cache.clear()
    _cache[tk] = (time.time(), out)
    return out


def _ask(tk: str) -> dict[str, Any] | None:
    from . import datatools, filings
    try:
        cik = datatools.cik_for(tk)
    except ValueError as e:
        if not str(e).startswith("No SEC CIK"):        # a broken answer is a ValueError too
            raise
        return None
    import httpx
    try:
        d = json.loads(filings._get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"))
    except httpx.HTTPStatusError as e:
        if e.response.status_code != 404:              # 404: this company has never filed numbers
            raise
        return None
    try:
        if not d["facts"]:                             # neither "files no quarterly numbers" nor "has little cash": asked again, not remembered
            raise Hollow(f"no numbers at all for {tk}")
        return read(d["facts"], utcnow().date())
    except (KeyError, TypeError, ValueError) as e:     # one odd answer is no reason to stop asking about the others
        log.warning("cannot read the numbers of %s: %s", tk, type(e).__name__)
        return {}


def flag(ticker: str) -> str | None:
    """A sentence when nobody should buy this stock because the company is running out of money."""
    c = _cfg()
    if not c["enabled"] or "." in ticker:
        return None
    from . import market
    from .newshares import swing
    from .readers import _done
    try:
        b = _done(market.bars(ticker, "6mo"), ticker)
        cl = [x["c"] for x in b]
        s, dv = swing(cl), sum(x["c"] * x["v"] for x in b[-20:]) / 20
        if s < c["min_daily_swing_pct"] or dv < c["min_dollar_volume_usd"] or cl[-1] < c["min_price"]:
            return None
        k = look(ticker)
    except Exception as e:
        log.warning("no cash check for %s: %s", ticker, type(e).__name__)
        return None
    if not k or k["left"] >= c["min_quarters"]:
        return None
    return (f"the company has ${k['cash'] / 1e6:,.0f}M and lost ${k['loss'] / 1e6:,.0f}M in the quarter to {k['end']}: cash for {k['left']:.1f} quarters. Stocks this wild with under "
            f"{c['min_quarters']:g} quarters of cash lagged their lookalikes by 4% over the next 20 sessions (6,300 cases since 2022), because such companies sell new shares, above all into a spike")


def plenty(ticker: str, quarters: float) -> str | None:
    """Why a filing for new shares means nothing here: the company does not need the money. Raises when the SEC does not answer."""
    k = look(ticker)
    if not k or k["left"] < quarters:
        return None
    return "makes a profit, does not need the money" if k["left"] >= PROFIT else f"has cash for {k['left']:.0f} quarters, does not need the money"


def no_numbers(ticker: str) -> bool:
    """True only when the SEC answered and the company files no 10-Q or 10-K."""
    try:
        return look(ticker) is None
    except Exception:
        return False
