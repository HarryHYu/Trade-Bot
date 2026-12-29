"""Short a Hong Kong share when its first year ends. No model.
A company from mainland China lists with a small slice of its shares; the law freezes all older ones for twelve months. Then they come free, often five times as many as trade.
Evidence (knowledge/replay/2026-12/hk_lockups.md): 63 H shares since 2019, short two sessions before the day: +8.7% against other young listings in five sessions (t 4.5), a second program +9.2% (t 4.1).
All of it came from the 42 companies that trade only in Hong Kong (+13.3%, t 4.3); where the old shares are mainland shares nothing comes free and nothing happened (21). That split was seen
afterwards, so those are written down as the comparison. A few crashes make most of the gain and one case in ten goes 25% or more against the short: small positions, wide stop."""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import time
from typing import Any
from zoneinfo import ZoneInfo

from . import borrow, ledger, papers, pulse, sheets
from .config import load_yaml
from .db import Proposal, Thesis, kv_get, kv_set, log_decision, rules_todo, select, session, utcnow

log = logging.getLogger(__name__)
HK = ZoneInfo("Asia/Hong_Kong")
KEY, FREE_DAYS = "hk_unlock_seen", "hk_holidays"
REPORT = "https://www2.hkexnews.hk/-/media/HKEXnews/Homepage/New-Listings/New-Listing-Information/New-Listing-Report/Main/NLR{y}_Eng.xlsx"
HOLIDAYS = "https://www.1823.gov.hk/common/ical/en.json"
NEWS = "https://www1.hkexnews.hk"
_lists: dict[int, tuple[dt.date, list[dict[str, Any]]]] = {}
_asked = {"at": 0.0}


def _cfg() -> dict[str, Any]:
    return {"enabled": False, "min_turnover_hkd": 2e7, "sessions": 5, "max_borrow_fee_pct": 100, "max_open": 5, "exits": {}} | (load_yaml("strategy.yaml").get("hk_unlock") or {})


def _now() -> dt.datetime:
    return dt.datetime.now(HK)


# ---------- days on which Hong Kong trades ----------
def holidays(year: int) -> set[dt.date]:
    """The city's own calendar, kept in the database. Without the year in it the rule does not trade: the day would be a guess."""
    with session() as db:
        kept = json.loads(kv_get(db, FREE_DAYS) or "{}")
    old = str(year) not in kept.get("years", []) or kept.get("at", "") < (utcnow() - dt.timedelta(days=30)).isoformat()
    if old and time.time() - _asked["at"] > 600:            # this is asked hundreds of times in one pass; a city that does not answer is asked again after ten minutes
        _asked["at"] = time.time()
        try:
            events = json.loads(pulse._get(HOLIDAYS).content.decode("utf-8-sig"))["vcalendar"][0]["vevent"]
            days = sorted({d for e in events if re.fullmatch(r"\d{8}", d := str(e["dtstart"][0]))})
            kept = {"at": utcnow().isoformat(), "days": days, "years": sorted(y for y in {d[:4] for d in days} if sum(d[:4] == y for d in days) >= 12)}
            with session() as db:
                kv_set(db, FREE_DAYS, json.dumps(kept))
        except Exception as e:
            log.info("Hong Kong's holidays unavailable: %s", type(e).__name__)
    if str(year) not in kept.get("years", []):
        raise ValueError(f"no Hong Kong holidays for {year}")
    return {dt.datetime.strptime(d, "%Y%m%d").date() for d in kept["days"] if d[:4] == str(year)}


def is_session(day: dt.date) -> bool:
    return day.weekday() < 5 and day not in holidays(day.year)


def session_from(day: dt.date, n: int = 0) -> dt.date:
    """The first session on or after `day`, then n further on (or back)."""
    step = dt.timedelta(days=1 if n >= 0 else -1)
    while not is_session(day):
        day += dt.timedelta(days=1)
    while n:
        day += step
        if is_session(day):
            n -= step.days
    return day


def year_later(day: dt.date) -> dt.date:
    try:
        return day.replace(year=day.year + 1)
    except ValueError:                                       # 29 February
        return dt.date(day.year + 1, 2, 28)


# ---------- which companies ----------
def listings(year: int) -> list[dict[str, Any]]:
    """The exchange's report of new main board listings: H shares sold in an offer."""
    today = _now().date()
    if year in _lists and _lists[year][0] == today:
        return _lists[year][1]
    rows = sheets.rows(pulse._get(REPORT.format(y=year)).content)
    head = next(i for i, r in enumerate(rows) if any("Stock Code" in c for c in r) and any("Date of Listing" in c for c in r))
    at = {k: next(i for i, c in enumerate(rows[head]) if k in c) for k in ("Stock Code", "Company Name", "Date of Listing", "Funds Raised")}
    out = []
    for r in rows[head + 1:]:
        r = r + [""] * (len(rows[head]) - len(r))
        code, name, day = r[at["Stock Code"]].strip(), " ".join(r[at["Company Name"]].split()), r[at["Date of Listing"]].strip()
        if not re.fullmatch(r"\d{1,5}(\.0)?", code):
            continue
        if re.search(r"H[ -]*shares?", name, re.I) and re.match(r"\d", r[at["Funds Raised"]].strip()) and not re.search(r"\bETF\b|\bfund\b|\btrust\b|acquisition corp", name, re.I):
            try:
                d = dt.date(1899, 12, 30) + dt.timedelta(days=int(float(day))) if re.fullmatch(r"\d{5}(\.\d+)?", day) else dt.datetime.strptime(day[:10], "%d/%m/%Y").date()
            except ValueError:
                log.warning("Hong Kong's report of new listings: %s has the date %r", code, day[:40])      # this one is lost, not the whole year
                continue
            out.append({"code": f"{int(float(code)):04d}.HK", "name": re.sub(r"\s*-?\s*H[ -]*shares?.*$", "", name, flags=re.I), "listed": d})
    if len(out) < (10 if year < today.year else 0):
        raise ValueError(f"only {len(out)} H shares in the report of {year}")
    _lists[year] = (today, out)
    return out


def also_mainland(code: str) -> bool:
    """Does the company also trade in Shanghai, Shenzhen or Beijing? Its monthly return to the exchange lists every class of its shares. Raises when that cannot be read."""
    num = code.removesuffix(".HK").zfill(5)
    found = pulse._get(f"{NEWS}/search/prefix.do?callback=callback&lang=EN&type=A&name={num}&market=SEHK").text
    stock = next(x["stockId"] for x in json.loads(found[found.index("(") + 1:found.rindex(")")])["stockInfo"] if x["code"] == num)
    day = _now().date()
    rows = json.loads(pulse._get(f"{NEWS}/search/titleSearchServlet.do?sortDir=0&sortByOptions=DateTime&category=0&market=SEHK&stockId={stock}&documentType=-1&fromDate={day - dt.timedelta(days=100):%Y%m%d}"
                                 f"&toDate={day:%Y%m%d}&title=Monthly%20Return&searchType=0&t1code=-2&t2Gcode=-2&t2code=-2&rowRange=20&lang=E").json()["result"])
    paper = next(x["FILE_LINK"] for x in rows if "monthly return" in x["TITLE"].lower())
    return mainland_class(papers.text(NEWS + paper), num)


def mainland_class(text: str, num: str) -> bool:
    text = " ".join(text.split())
    if num not in text or not re.search(r"Stock code \(if listed\)", text):
        raise ValueError("this is not a monthly return")
    return bool(re.search(r"Stock code \(if listed\)\s*(?:6\d{5}|[03]0\d{4}|920\d{3})\b", text) or re.search(r"Type of shares\s+(?:Class )?A\b", text)
                or re.search(r"listed (?:and traded )?on (?:the )?(?:main board of |ChiNext (?:Market )?of |STAR Market of )?(?:the )?(?:Shanghai|Shenzhen|Beijing) Stock Exchange", text, re.I))


# ---------- the rule ----------
def _seen(db: Any) -> dict[str, dict[str, Any]]:
    return json.loads(kv_get(db, KEY) or "{}")


def flag(ticker: str) -> str | None:
    """A sentence when nobody should be buying this share: its old shares come free about now."""
    if not ticker.upper().endswith(".HK"):
        return None
    with session() as db:
        s = _seen(db).get(ticker.upper())
    if not s or not s.get("free") or not s["from"] <= _now().date().isoformat() <= s["until"]:
        return None
    return f"its first year in Hong Kong ends on {s['unlock']}: shares frozen since the listing may be sold. In 42 such cases since 2019 the stock then lagged other young listings by 13% within five sessions"


def short_now(db: Any) -> set[str]:
    """Shares the desk is short, or is about to be. An idea stays "open" long after its trade is over, so its order decides; one without any order counts while it is fresh and nobody has refused it."""
    from .execution import LIVE
    out = set()
    for th in db.scalars(select(Thesis).where(Thesis.status == "open", Thesis.direction == "short", Thesis.tier.not_in(("watch", "none")), Thesis.ticker.like("%.HK"))):
        states = list(db.scalars(select(Proposal.state).where(Proposal.thesis_id == th.id, Proposal.role == "main")))
        if any(s in LIVE for s in states) or not states and not (th.meta or {}).get("order_checked") and th.opened_at >= utcnow() - dt.timedelta(days=4):
            out.add(th.ticker)
    return out


def called_off(db: Any) -> set[str]:
    """Shorts whose order was called off at the opening (nobody lent the shares that minute, no place was free) and that nobody has dropped: asked again for the next opening, a day late still worked.
    On 29 December 2026 the first one of the year went that way and could not have come back."""
    rows = db.execute(select(Thesis.ticker).join(Proposal, Proposal.thesis_id == Thesis.id).where(
        Thesis.status == "open", Thesis.direction == "short", Thesis.ticker.like("%.HK"), Proposal.role == "main", Proposal.state == "canceled", Proposal.created_at >= utcnow() - dt.timedelta(days=5)))
    return {tk for tk, in rows}


def turnover(bars: list[dict[str, Any]]) -> float:
    return sum((b["c"] or 0) * (b["v"] or 0) for b in bars[-20:]) / 20


def due(opens: dt.date) -> list[dict[str, Any]]:
    """Companies whose shares come free two sessions after `opens`, or one: a day late still worked in the test."""
    out = []
    for y in sorted({(opens + dt.timedelta(days=k)).year - 1 for k in (-7, 14)}):
        try:
            rows = listings(y)
        except Exception as e:                               # the other year's companies are looked at all the same
            log.warning("Hong Kong's report of new listings %s cannot be read: %s %s", y, type(e).__name__, str(e)[:120])
            continue
        for x in rows:
            if not -10 <= (year_later(x["listed"]) - opens).days <= 21:      # also: no calendar is needed for days a year away
                continue
            free = session_from(year_later(x["listed"]))
            if opens in (session_from(free, -2), session_from(free, -1)):
                out.append(x | {"unlock": free})
    return out


def run() -> list[int]:
    """Between two Hong Kong sessions: whose year ends? Returns ids of new theses."""
    from . import market, recorder
    from .readers import _done
    c, now = _cfg(), _now()
    if not c["enabled"] or now.time() >= dt.time(9, 25) and now.time() < dt.time(16, 30) and is_session(now.date()):
        return []
    opens = session_from(now.date() if now.time() < dt.time(9, 25) else now.date() + dt.timedelta(days=1))
    if (dt.datetime.combine(opens, dt.time(9, 30), HK) - now) > dt.timedelta(hours=17):      # after a weekend or a holiday: decided on the evening before, with the last news
        return []
    with session() as db:
        seen = {k: v for k, v in _seen(db).items() if v["unlock"] >= (now.date() - dt.timedelta(days=60)).isoformat()}
        ours = short_now(db)
        back = called_off(db) - ours
    made: list[int] = []
    for x in due(opens):
        tk, before = x["code"], seen.get(x["code"])
        late = tk in back and before and before.get("entry", "") < opens.isoformat()       # once per opening
        if before and not late and not before.get("again", before["why"].startswith(("only ", "borrowing costs"))):      # rows from before 28 December do not say
            continue
        try:
            bars = _done(market.bars(tk, "3mo"), tk)
            if len(bars) < 25:
                raise ValueError("short history")
            turn = turnover(bars)
            row = {"unlock": x["unlock"].isoformat(), "from": (before or {}).get("from") or now.date().isoformat(), "entry": opens.isoformat(), "until": session_from(opens, c["sessions"]).isoformat(), "turnover_hkd": round(turn), "name": x["name"], "free": False}
            driver = (f"{x['name']} listed on {x['listed']:%d %B %Y}. Shares from before the listing were frozen for twelve months and may be sold from {x['unlock']:%d %B %Y}")
            why, again = "" if turn >= c["min_turnover_hkd"] else "too little traded", False
            if not why:
                if not (before or {}).get("free") and also_mainland(tk):      # the paper that says so is opened once
                    why = "also trades in mainland China: its old shares are mainland shares and cannot be sold in Hong Kong. Comparison group of the rule, expected to do nothing"
                else:
                    row["free"] = True
                    lend = borrow.look(tk)
                    if lend is None and borrow.allowed_hk(tk) is None:
                        raise ValueError("no list of shares to borrow")
                    why = "already short on another idea" if tk in ours else borrow.problem(tk, c["max_borrow_fee_pct"]) if lend is not None else ""
                    again = bool(why)      # what nobody lends at noon may be lent in the evening, or a day later, when the trade still worked; and the readers' short in the same share may be over by then: asked until it is too late
        except Exception as e:                               # looked at again on the next pass, until the market opens
            log.warning("Hong Kong unlock check failed for %s: %s %s", tk, type(e).__name__, str(e)[:120])
            continue
        seen[tk] = row | {"why": why, "again": again}
        if why:
            with session() as db:
                kv_set(db, KEY, json.dumps(seen))
            if turn >= c["min_turnover_hkd"] and tk not in ours and (not before or before["why"].startswith("already short")):
                ledger.reject(tk, "short", "hk_unlock", why, driver, group="other reasons" if row["free"] else "nothing comes free")        # still followed: mainland companies are the comparison
            continue
        out = session_from(opens, c["sessions"])
        days = sum((opens + dt.timedelta(days=k)).weekday() < 5 for k in range(1, (out - opens).days + 1))      # the desk counts weekdays abroad; holidays are weekdays there
        with session() as db:                                 # marked as seen together with the trade, or not at all
            kv_set(db, KEY, json.dumps(seen))
            th = Thesis(ticker=tk, security_type="hk unlock", direction="short", tier="small", probability=.6, expected_move_pct=9, horizon_days=(out - opens).days + 1, checks=[], catalysts=[], driver=driver,
                        mechanism="Holders who could not sell for a year now can, into a market that is small for them. Rule tested on 63 cases since 2019; no model opinion.",
                        kill_criteria=["Holders of MOST of the frozen shares promise to keep them (a promise by the founder or one investor changes nothing: 6 of 6 such cases fell, by 19%)", "A takeover offer or a trading halt"],
                        summary=f"{tk}: {driver}. It trades only in Hong Kong. 42 such shares then did 13% worse than other young listings within five sessions, seven in ten fell, a few crashes made most of it.",
                        evidence=[{"url": REPORT.format(y=x["listed"].year), "note": f"listed {x['listed']}, turnover HK${turn / 1e6:.0f}M a day"}],
                        meta={"source": "hk_unlock", "full_diligence_done": True, "enter": "next_open", "no_prediction": True, "time_stop_days": days, "exits": c["exits"],
                              "max_borrow_fee_pct": c["max_borrow_fee_pct"]})
            db.add(th)
            db.flush()
            log_decision(db, "thesis_opened", th.id, tier="small", ticker=tk, summary=th.summary, source="hk_unlock")
            rules_todo(db, {th.id: 0})
            made.append(th.id)
        recorder.on_thesis(made[-1])
    return made
