"""Short wild stocks that file to issue new shares. No model: the form type, the size and the daily swing decide.
Evidence (knowledge/replay/2026-12/new_shares.md): against the 15 stocks most alike that day, a stock that swings 6%+ a day and files an S-1, has a registration
go effective or sells unregistered shares then fell 2.6% more in five sessions in 2015 to 2021 (173 cases), 3.8% more in 2022 to 2025 (323) and 6.3% more since (222).
In stocks that swing less there is nothing. Share sale prospectuses (424B) were weaker (-0.9, -4.6, -4.0) and only stop the desk from buying. Shelf
registrations (S-3, F-3) and POS AM were flat or worse in the older years and are ignored. That cut was made after seeing all three periods, so the numbers flatter it;
with every form in, 2015 to 2021 gave only -0.6% (t -0.7) and lost money as a trade. About four in ten trades lose, some badly, so positions are small and have a stop.
Since 28 December 2026 only the wide ones are shorted (two checkers, their own programs, one with companies that no longer exist): where two normal days' range is under 26% of the price
490 shorts since 2018 earned nothing; from 40% on they made 5 to 14% each, dead companies 13% (31), and equally wide stocks without such a filing lose money as shorts.
Two more only warn (filings2.md, rule fixed before 2022 to 2025 was opened): a resale prospectus (424B3) in a stock that swings 5%+, and a notice that the company breaks a listing rule (8-K 3.01)."""
from __future__ import annotations

import datetime as dt
import json
import logging
import math
from typing import Any

from . import borrow, cash, ledger
from .config import load_yaml
from .db import Item, Proposal, Thesis, kv_get, kv_set, log_decision, rules_todo, select, session, utcnow

log = logging.getLogger(__name__)
SHORT = {"S-1": "registration of new shares", "S-1/A": "amended registration of new shares", "F-1": "registration of new shares",
         "F-1/A": "amended registration of new shares", "S-1MEF": "larger registration of new shares", "EFFECT": "registration now effective"}
WARN = {"424B5": "share sale prospectus", "424B4": "share sale prospectus", "424B3": "resale prospectus", "8-K 3.01": "notice that it breaks a listing rule"}
LOOSER = {"424B3": (5.0, 2e6, 1.0), "8-K 3.01": (0.0, 2e6, 1.0)}      # daily swing, dollar volume and price from which these were tested
SMALLER = (6.0, 2e6, 1.0)      # as wild, but too small or cheap to short: 2,574 filings since 2018, -3.4% in five sessions and -9% in twenty; a short earned nothing after costs
KNOWN = {"424B3": "1,324 such cases since 2022 the stock then lagged its lookalikes by 2 to 3%", "8-K 3.01": "505 such cases since 2022 the stock then lagged its lookalikes by 2 to 4%",
         "424B": "692 such cases since 2015 the stock then lagged its lookalikes by 1 to 5%"}
FORMS = SHORT | WARN
KEY = "newshares_seen"


def _cfg() -> dict[str, Any]:
    return {"enabled": False, "min_daily_swing_pct": 6.0, "min_dollar_volume_usd": 2e7, "min_price": 5.0, "flag_days": 7, "ban_days": 28,
            "max_borrow_fee_pct": 50, "max_quarters_of_cash": 4, "max_open": 8, "time_stop_days": 5,
            "time_stop_days_registration": 10, "min_range_pct": 26, "exits": {}, "widest": {"from_range_pct": 40, "max_borrow_fee_pct": 150, "exits": {"risk_multiplier": 1.5}},
            "wildest": {"from_range_pct": 50, "max_borrow_fee_pct": 300}} | (load_yaml("strategy.yaml").get("new_shares") or {})


def what(form: str, items: list[str]) -> str | None:
    """Plain words for a filing this rule knows, or None."""
    if form == "8-K":
        return "unregistered sale of new shares" if "3.02" in (items or []) else WARN["8-K 3.01"] if "3.01" in (items or []) else None
    return FORMS.get(form)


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
    if not s or not s.get("wild"):
        return None
    known = next((v for k, v in KNOWN.items() if s["what"].startswith(k)), None)
    if s["at"] < (utcnow() - dt.timedelta(days=_cfg()["flag_days" if known else "ban_days"])).isoformat():
        return None
    known = known or ("2,574 such cases of smaller companies since 2018 the stock then lagged its lookalikes by 3 to 4% (9% in twenty sessions)" if s.get("smaller") else
                      "718 such cases since 2015 the stock then lagged its lookalikes by 3 to 6%")
    return f"{s['what']} filed {s['filed'][:10]}, in a stock that moves {s['swing']:.0f}% on a normal day: in {known} within five sessions (two times in three)"


def check(ticker: str, filed: dt.datetime, floors: tuple[float, float, float] | None = None, late_too: bool = False) -> dict[str, Any] | None:
    """The numbers the rule needs, or None when the filing is older than the last opening bell (too late to enter as tested). With late_too the numbers
    come anyway, marked late: too late to short, but nobody should be buying the stock either. The same for a stock marked smaller."""
    from . import market
    from .readers import _done
    from .risk import atr_pct
    from .simbroker import fx_to_usd, session_start
    b = market.bars(ticker, "6mo")
    if len(b) < 62:
        return {"wild": False, "why": "short history"}
    bell = session_start(ticker, b[-1]["t"].replace(tzinfo=dt.UTC))
    late = bool(bell and filed < bell)
    if late and not late_too:
        return None
    b, c = _done(b, ticker), _cfg()
    cl, fx = [x["c"] for x in b], fx_to_usd(ticker)
    s, dv = swing(cl), sum(x["c"] * x["v"] for x in b[-20:]) / 20 * fx
    lo = floors or (c["min_daily_swing_pct"], c["min_dollar_volume_usd"], c["min_price"])
    over = lambda low: s >= low[0] and dv >= low[1] and cl[-1] * fx >= low[2]
    less = floors is None and not over(lo) and over(SMALLER)
    ok = less or over(lo)
    if ok and market.is_fund(ticker):
        return {"wild": False, "why": "a fund, not a company"}
    return ({"late": True} if late else {}) | ({"smaller": True} if less else {}) | {"wild": ok, "swing": round(s, 1), "range": round(200 * atr_pct(b)), "dv": round(dv), "price": round(cl[-1] * fx, 2), "why": "" if ok else "too calm, small or cheap"}


def _banned(tk: str, row: dict[str, Any]) -> bool:
    """The long ban after a filing for new shares is on."""
    return bool(row["wild"] and flag(tk) and not row["what"].startswith(tuple(KNOWN)))


def run() -> list[int]:
    """Look at new-share filings since the last bell. Returns ids of new theses."""
    c = _cfg()
    if not c["enabled"]:
        return []
    now, made = utcnow(), []
    with session() as db:
        seen = {k: v for k, v in _seen(db).items() if v["at"] >= (now - dt.timedelta(days=max(14, c["ban_days"]))).isoformat()}
        rows = [(i.id, i.meta["ticker"].upper(), i.meta["form"], i.meta.get("items") or [], i.published_at or i.observed_at, i.url) for i in
                db.scalars(select(Item).where(Item.source.startswith("sec/"), Item.observed_at >= now - dt.timedelta(days=4)).order_by(Item.id))
                if (i.meta or {}).get("ticker") and what((i.meta or {}).get("form", ""), (i.meta or {}).get("items") or [])]
        # Only a short that is on its way or open keeps the company's next filing out (85 cases, +1.0%, chance). Once it is closed the next one counts: 38 such second shorts since 2018 made
        # +14.7% each (t 6.5, both halves), often the registration of shares that were sold privately a week before. Nor does a filing that was refused, or whose order never came about,
        # silence the company for two weeks, as it did until 28 December 2026: the tests looked at every filing.
        ours = db.execute(select(Proposal.symbol, Proposal.id, Proposal.state, Proposal.hold_until).join(Thesis, Proposal.thesis_id == Thesis.id).where(
            Thesis.security_type == "new shares", Proposal.role == "main", Proposal.state.in_(("proposed", "approved", "submitted", "filled")))).all()
        waiting = [int(t) for t in rules_todo(db)]
        busy = {x[0] for x in ours} | set(db.scalars(select(Thesis.ticker).where(Thesis.id.in_(waiting), Thesis.security_type == "new shares", Thesis.status == "open")))
        leaving = {tk: pid for tk, pid, state, until in ours if state == "filled" and until and now <= until <= now + dt.timedelta(hours=17)}      # out at the next opening
    failed: set[str] = set()
    for iid, tk, form, items, filed, url in rows:
        if tk in failed:           # after a failed look the stock's later filings wait too, or this one would be passed over
            continue
        words = what(form, items)
        form = "8-K 3.01" if words == WARN["8-K 3.01"] else form
        short, old = form not in WARN, seen.get(tk)
        if old and (iid <= old.get("id", 0) or (tk in busy and tk not in leaving if short else _banned(tk, old))):
            continue
        try:
            k = check(tk, filed, LOOSER.get(form), late_too=True)
            if not k["wild"] and form == "8-K" and "3.01" in items:      # one report, two events: too calm for the first is not too calm for the second
                form, words, short = "8-K 3.01", WARN["8-K 3.01"], False
                k = check(tk, filed, LOOSER.get(form), late_too=True)
        except Exception as e:
            log.info("new-shares check failed for %s: %s", tk, type(e).__name__)
            failed.add(tk)
            continue      # looked at again on the next pass
        short = short and not k.get("late") and not k.get("smaller")
        if old and (flag(tk) and not k["wild"] or not short and _banned(tk, old)):      # a filing that means nothing does not lift a warning that stands
            seen[tk] = old | {"id": iid}
            continue
        no_list, rich = short and k["wild"] and borrow.look(tk) is None, None      # Interactive Brokers did not answer: warn now, decide on a later pass
        if short and k["wild"] and not no_list:
            try:
                rich = cash.plenty(tk, c["max_quarters_of_cash"])
            except Exception:                                          # nor did the SEC
                no_list = True
        seen[tk] = k | {"short": short and not no_list, "at": now.isoformat(), "filed": filed.isoformat(), "what": f"{form} ({words})",
                                                                      "id": iid - bool(no_list)}
        with session() as db:
            kv_set(db, KEY, json.dumps(seen))
        if form == "424B5" and k["wild"] and k["range"] >= c["wildest"]["from_range_pct"] and tk not in busy and not (old and _banned(tk, old)):
            ledger.reject(tk, "short", "new_shares", "a sale prospectus alone: +18.6% in 27 old cases, too few to trade on; counted from here on", f"{form}, {words}")
        if not k["wild"] or not short or no_list:
            continue
        wide = c["widest"] if k["range"] >= c["widest"]["from_range_pct"] else {}
        limit = (c["wildest"] if k["range"] >= c["wildest"]["from_range_pct"] else wide or c)["max_borrow_fee_pct"]
        days = c["time_stop_days"] if form == "8-K" else c["time_stop_days_registration"]      # after a private sale the second week added nothing (467 cases), after a registration +3.1% (411)
        why = (f"two normal days' range is {k['range']}% of the price: 490 shorts under {c['min_range_pct']}% earned nothing since 2018" if k["range"] < c["min_range_pct"] else "") \
            or borrow.problem(tk, limit) or rich
        if why:
            ledger.reject(tk, "short", "new_shares", why, f"{form}, {words}")      # still tracked, to see what the unborrowable ones do
            continue
        if tk in leaving:                  # the test closed the old short and opened a new one at the same bell: here it simply stays, without paying for both
            from .execution import _hold_until
            with session() as db:
                p = db.get(Proposal, leaving.pop(tk))
                p.hold_until = _hold_until(tk, p.hold_until, days)
                log_decision(db, "kept_longer", p.id, ticker=tk, until=f"{p.hold_until:%Y-%m-%d}", reason=f"{form}, {words}")
            continue
        busy.add(tk)                       # its other filings of the same evening bring no second order
        with session() as db:
            th = Thesis(ticker=tk, security_type="new shares", direction="short", tier="small", probability=.62, expected_move_pct=4,
                        horizon_days=14 if days > 5 else 7, checks=[], catalysts=[], driver=f"Files to issue new shares: {form}, {words}",
                        mechanism=f"New supply in a stock whose range over two normal days is {k['range']}% of its price. Rule tested on more than 800 cases since 2015; no model opinion.",
                        kill_criteria=["The offering is withdrawn"], summary=f"{tk} filed {form} on {filed:%Y-%m-%d}. Stocks this wild then fell 3 to 6% more than "
                        "their lookalikes over five sessions, the widest most of all.", evidence=[{"url": url, "note": json.dumps(k)}],
                        meta={"source": "new_shares", "item_id": iid, "full_diligence_done": True, "enter": "next_open", "no_prediction": True,
                              "time_stop_days": days, "exits": c["exits"] | wide.get("exits", {}),
                              "max_borrow_fee_pct": limit, "loan_fee_pct": round((borrow.look(tk) or (0,))[0])})      # the ones above 150% are counted apart (prereg.md)
            db.add(th)
            db.flush()
            log_decision(db, "thesis_opened", th.id, tier="small", ticker=tk, summary=th.summary, source="new_shares")
            rules_todo(db, {th.id: 0})
            made.append(th.id)
        from . import recorder
        recorder.on_thesis(made[-1])
    with session() as db:
        kv_set(db, KEY, json.dumps(seen))
    return made
