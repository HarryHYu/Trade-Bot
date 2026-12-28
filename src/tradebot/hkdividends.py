"""Buy a Hong Kong share ten sessions before it goes without a large dividend, sell at the opening of that day. No model.
Who wants the payment has to buy before a day everybody can see, and the exchange makes companies name that day about two weeks ahead. 609 cases of 2003 to 2014, years nobody had looked at when the rule was
written: +3.0% against all shares of the same turnover (t 9), every single year above zero; 1,804 cases since 2015: +1.4%, but since 2021 little is left after costs, and all of it hangs on the opening price of that day. About half comes in the last night: the price falls by only 80 to 90% of the dividend.
Only written down (`trade: false`): an order in Hong Kong costs at least HK$18, which is 3.7% in and out for a position of $124. knowledge/replay/2026-12/hk_dividends.md
The days and amounts come from the exchange's own list, "Dividends & Other Entitlements"."""
from __future__ import annotations

import datetime as dt
import html
import json
import logging
import re
from typing import Any

from . import ledger, pulse
from .config import load_yaml
from .db import Proposal, Thesis, kv_get, kv_set, log_decision, rules_todo, select, session, utcnow

log = logging.getLogger(__name__)
SOURCE, KEY = "hk_dividend", "hk_dividends_seen"
LISTS = ("https://www3.hkexnews.hk/reports/doe/eent.htm", "https://www3.hkexnews.hk/reports/doe/eentgem.htm")
_CASH = re.compile(r"\b(HKD|RMB|CNY|USD)\s*([\d,]*\.?\d+)\s+PER\s+(?:([\d,]+)\s+)?(?:ORDINARY\s+|H\s+)?SHARES?\b", re.I)
MONEY = {"RMB": "CNY"}
_read: dict[str, Any] = {"at": None, "rows": []}


def _cfg() -> dict[str, Any]:
    return {"enabled": False, "trade": False, "min_pct": 3.0, "max_pct": 25.0, "min_turnover_hkd": 1e7, "sessions": 10, "at_least": 6, "max_open": 8, "exits": {}} | (load_yaml("strategy.yaml").get(SOURCE) or {})


# ---------- the exchange's list ----------
def _cells(row: str) -> list[str]:
    return [" ".join(html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", c, flags=re.I))).replace("\n", " | ").split()) for c in re.split(r"<td\b[^>]*>", row)[1:]]


def _ex_day(text: str, closing: str) -> dt.date | None:
    """The list gives the day as 04/01; the year stands with the day the books close, which is never before it."""
    m, c = re.fullmatch(r"(\d\d)/(\d\d)", text.strip()), re.search(r"(\d\d)/(\d\d)/(\d{4})", closing)
    if not m or not c:
        return None
    try:
        books = dt.date(int(c[3]), int(c[2]), int(c[1]))
        day = dt.date(books.year, int(m[2]), int(m[1]))
        day = day.replace(year=day.year - 1) if day > books else day
    except ValueError:
        return None
    return day if (books - day).days <= 21 else None


def parse(page: str) -> list[dict[str, Any]]:
    """One entry for each share and day: the cash a holder gets, by currency. A usual and a special dividend of the same day are added up."""
    out: dict[tuple[str, dt.date], dict[str, Any]] = {}
    name = code = ""
    for row in re.split(r"<tr\b[^>]*>", page):
        c = _cells(row)
        if len(c) < 6:
            continue
        who, what, ex, closing = c[1], c[3], c[4], c[5]
        if m := re.search(r"^(.*?)\s*\|?\s*\((\d{1,5})\)", who):
            name, code = m[1].strip(" |"), m[2].zfill(4)
        elif who.strip(" |"):
            name = code = ""                              # a row we cannot read must not get the name of the one above
        if not code or len(code) > 4 or re.search(r"-T$|-R$|-U$", name):          # second counters in other money, and American shares on trial
            continue
        cash, day = _CASH.search(what.replace("|", " ")), _ex_day(ex, closing)
        if not cash or not day or re.search(r"\bRIGHTS|\bOPEN OFFER|IN SPECIE|PER UNIT", what, re.I):
            continue
        cur = MONEY.get(cash[1].upper(), cash[1].upper())
        x = out.setdefault((code, day), {"code": f"{code}.HK", "name": name, "ex": day, "cash": {}})
        x["cash"][cur] = round(x["cash"].get(cur, 0) + float(cash[2].replace(",", "")) / float((cash[3] or "1").replace(",", "")), 6)
    return list(out.values())


def coming() -> list[dict[str, Any]]:
    """The list, read again after three hours."""
    if _read["at"] and utcnow() - _read["at"] < dt.timedelta(hours=3):
        return _read["rows"]
    page = pulse._get(LISTS[0]).text
    rows = parse(page)
    if "Dividends &amp; Other Entitlements" not in page and "Dividends & Other Entitlements" not in page or page.count("<tr") < 20:
        raise ValueError("the exchange's list of dividends looks different")
    try:
        rows += parse(pulse._get(LISTS[1]).text)          # the small market: nearly always nothing of size
    except Exception as e:
        log.info("list of the small market: %s", type(e).__name__)
    _read.update(at=utcnow(), rows=rows)
    return rows


def in_hkd(cash: dict[str, float]) -> float:
    from . import market
    dollar = market.dollars_for("HKD", lambda s: market.chart(s, range="1d"))
    return sum(a if cur == "HKD" else a * (1.0 if cur == "USD" else market.dollars_for(cur, lambda s: market.chart(s, range="1d"))) / dollar for cur, a in cash.items())


# ---------- the trades ----------
def run() -> list[int]:
    """Between two Hong Kong sessions: which shares go without a large dividend in six to ten sessions? Returns ids of new theses."""
    from . import market, recorder
    from .hkunlock import HK, _now, is_session, session_from, turnover
    from .readers import _done
    c, now = _cfg(), _now()
    if not c["enabled"] or dt.time(9, 25) <= now.time() < dt.time(16, 30) and is_session(now.date()):
        return []
    opens = session_from(now.date() if now.time() < dt.time(9, 25) else now.date() + dt.timedelta(days=1))
    if (dt.datetime.combine(opens, dt.time(9, 30), HK) - now) > dt.timedelta(hours=17):      # decided on the evening before
        return []
    near, far = session_from(opens, c["at_least"]), session_from(opens, c["sessions"])
    due = [x for x in coming() if near <= x["ex"] <= far and is_session(x["ex"])]
    with session() as db:
        seen = {k: v for k, v in json.loads(kv_get(db, KEY) or "{}").items() if v["ex"] >= (now.date() - dt.timedelta(days=30)).isoformat()}
        ours = set(db.scalars(select(Proposal.symbol).where(Proposal.state.in_(("proposed", "approved", "submitted", "filled")))))
    found = []
    for x in due:
        tk, key = x["code"], f"{x['code']} {x['ex']}"
        if key in seen and seen[key].get("cash") == x["cash"]:          # the same again; a special dividend added later is looked at anew
            continue
        try:
            b = _done(market.bars(tk, "3mo"), tk)
            if len(b) < 25:
                raise ValueError("short history")
            hkd, price, turn = in_hkd(x["cash"]), b[-1]["c"], turnover(b)
        except Exception as e:                               # looked at again on the next pass, until the market opens
            log.info("dividend of %s not weighed: %s %s", tk, type(e).__name__, str(e)[:100])
            continue
        pct = round(100 * hkd / price, 1)
        why = "small" if pct < c["min_pct"] else "too large: an error, or the company is being emptied" if pct >= c["max_pct"] else "too little traded" if turn < c["min_turnover_hkd"] else "we hold it" if tk in ours else ""
        found.append((x, key, hkd, pct, turn, why))
    made: list[int] = []
    for x, key, hkd, pct, turn, why in sorted(found, key=lambda f: -f[3]):       # the largest first, for there are only so many places
        tk, day = x["code"], x["ex"]
        seen[key] = {"ex": day.isoformat(), "pct": pct, "turnover_hkd": round(turn), "why": why, "cash": x["cash"]}
        driver = f"{x['name']} pays HK${hkd:.3g} a share, {pct:g}% of the price; from {day:%d %B %Y} a buyer no longer gets it"
        if why == "we hold it" or not why and not c["trade"]:
            if ledger.reject(tk, "long", SOURCE, why or "only written down: at our size the fees take more than it brings", driver, ex_day=day.isoformat(), dividend=hkd) is None:       # no price just now: on the next pass
                seen.pop(key)
                continue
            seen[key]["why"] = why or "only written down"
        with session() as db:                                 # marked as seen together with the trade, or not at all
            kv_set(db, KEY, json.dumps(seen))
            if seen[key]["why"]:
                continue
            days = sum((opens + dt.timedelta(days=k)).weekday() < 5 for k in range(1, (day - opens).days + 1))        # the desk counts weekdays abroad; holidays are weekdays there
            th = Thesis(ticker=tk, security_type=SOURCE, direction="long", tier="small", probability=.6, expected_move_pct=5, horizon_days=(day - opens).days + 1, checks=[], catalysts=[], driver=driver,
                        mechanism="Who wants the payment has to buy before a day everybody can see. Rule counted on 2,413 cases since 2003; no model opinion.", kill_criteria=["The dividend is withdrawn or its day is moved"],
                        summary=f"{tk}: {driver}. Such Hong Kong shares then did 1 to 3% better than others until that morning, six in ten did better.",
                        evidence=[{"url": LISTS[0], "note": driver}, {"note": f"HK${turn / 1e6:.0f}M traded a day; sold at the opening of {day:%d %B}"}],
                        meta={"source": SOURCE, "full_diligence_done": True, "enter": "next_open", "no_prediction": True, "time_stop_days": days, "out": day.isoformat(), "exits": c["exits"], "dividend_pct": pct})
            db.add(th)
            db.flush()
            log_decision(db, "thesis_opened", th.id, tier="small", ticker=tk, summary=th.summary, source=SOURCE)
            rules_todo(db, {th.id: 0})
            made.append(th.id)
        recorder.on_thesis(made[-1])
    return made
