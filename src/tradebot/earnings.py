"""Earnings protocol. Every core watchlist name gets a prediction every quarter, traded or not:
T-21 open file (consensus) -> T-7 predict (our own bottom-up call vs consensus and the options-implied
move) -> T-1 freeze -> T+1..5 score against the actual print -> lesson. The prediction is mandatory;
the trade is optional and only when our edge beats what options already price."""
from __future__ import annotations

import datetime as dt
import json
import logging
import threading
from typing import Annotated, Any, Literal

import httpx
from pydantic import BaseModel, BeforeValidator, Field, WithJsonSchema

from .brain import Check
from .cards import date_in
from .config import get_settings, load_yaml
from .db import Prediction, Proposal, Thesis, kv_get, kv_set, log_decision, select, session, utcnow
from .knowledge import append_lesson, ensure_security, profile_context
from .llm import claude
from . import market

log = logging.getLogger(__name__)
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
RUNNING = threading.Lock()              # the run after a start and the daily one are two jobs: together they paid twice for one prediction


def calendar(days: int = 30) -> dict[str, dict[str, Any]]:
    """Next report date per core ticker, from Nasdaq's free calendar. Kept for three hours: the run at noon must see what was corrected since the one at six, or it buys after a report that is already out."""
    core = load_yaml("watchlist.yaml").get("core", {})
    today = dt.date.today()
    with session() as db:
        cached = kv_get(db, "earnings_cal")
    if cached:
        c = json.loads(cached)
        if utcnow() - dt.datetime.fromisoformat(c["asof"]) < dt.timedelta(hours=3):
            return c["rows"]
    rows: dict[str, dict[str, Any]] = {}
    from .sources import closed
    answered, silent, shut = 0, [], bool(closed("https://api.nasdaq.com/api/calendar/earnings"))
    for i in range(days):
        d = today + dt.timedelta(days=i)
        if d.weekday() >= 5:
            continue
        if shut:                        # counts as a day that did not answer: nothing on file is taken back
            silent.append(d)
            continue
        try:
            r = httpx.get("https://api.nasdaq.com/api/calendar/earnings", params={"date": d.isoformat()},
                          headers=UA, timeout=20).json()
            listed = (r.get("data") or {}).get("rows") or []
        except Exception:
            silent.append(d)
            continue
        answered += 1
        for row in listed:
            if row["symbol"] in core and row["symbol"] not in rows:
                rows[row["symbol"]] = {"date": d.isoformat(), "time": row.get("time"),
                                       "eps_forecast": row.get("epsForecast"), "n_estimates": row.get("noOfEsts"),
                                       "quarter": row.get("fiscalQuarterEnding"), "last_year_eps": row.get("lastYearEPS")}
    with session() as db:               # a day that does not answer does not take back the report we have on file for it: on that very day there was no bet
        for p in db.scalars(select(Prediction).where(Prediction.event == "earnings", Prediction.stage != "scored", Prediction.event_date.in_(silent))):
            if p.ticker in core:
                rows.setdefault(p.ticker, (p.consensus or {}) | {"date": p.event_date.isoformat()})
    if not answered:                    # an empty calendar would look like a quiet month: said aloud, and asked again at the next run
        log.error("the calendar of company reports did not answer for a single day; going on with the %s reports on file", len(rows))
    if not silent:                      # a day that did not answer is asked again at the next run: it may be the one with the report
        with session() as db:
            kv_set(db, "earnings_cal", json.dumps({"asof": utcnow().isoformat(), "rows": rows}))
    return rows


def usual_move(symbol: str) -> dict[str, Any] | None:
    """Stand-in when nobody shows us option prices: the largest one-day move of each of the last four quarters, averaged. That day is mostly the day of the report. On 23,809
    reports since 2023 it was about a third above the real average move, so it asks for a little more edge, not less. Until 29 December 2026 the stand-in was 8% for everybody:
    Roblox moves 18% on its reports, AppLovin 19%, Exxon under 2%."""
    try:
        c = [b["c"] for b in market.bars(symbol, "1y")]
    except Exception as e:
        log.warning("no prices for the usual move of %s: %s", symbol, type(e).__name__)
        return None
    moves = [abs(b / a - 1) * 100 for a, b in zip(c, c[1:]) if a]
    if len(moves) < 200:
        return None
    n = len(moves) // 4
    return {"implied_move_pct": round(sum(max(moves[i * n:(i + 1) * n]) for i in range(4)) / 4, 1),
            "how": "no option quotes: the largest one-day move of each of the last four quarters, averaged"}


def trade_days(event: dt.date, time: str | None) -> tuple[dt.date, dt.date]:
    """The opening at which a bet on the report begins, and the one at which it ends: the last one before the report, and the first after a full day of trading on it. When the hour is
    not known, both ways are covered. Before, the order went in as soon as the prediction was made, up to a week early, and the time stop could sell it before the report."""
    from .market import _holidays, sessions_later
    before = event - dt.timedelta(days=1)
    while before.weekday() > 4 or before in _holidays(before.year):
        before -= dt.timedelta(days=1)
    after_close = "after" in (time or "")
    return event if after_close else before, sessions_later(event, 1 if "pre" in (time or "") else 2)


def _promise(sym: str, call: EarningsCall, event: dt.date) -> dict[str, Any]:
    """What the report has to show if we are right, in the number on which we differ most from the others. The share price is not it."""
    up = call.expected_reaction_pct > 0
    ours = [(k.ours_mid / k.consensus - 1, k.name, k.ours_mid, k.consensus) for k in call.kpis if k.consensus and (k.ours_mid > k.consensus) == up and k.ours_mid != k.consensus]
    if call.eps_mid is not None and call.eps_consensus and call.eps_mid != call.eps_consensus and (call.eps_mid > call.eps_consensus) == up:
        ours.append(((call.eps_mid - call.eps_consensus) / abs(call.eps_consensus), "earnings per share", call.eps_mid, call.eps_consensus))
    if not ours:
        return {}
    _, name, mid, others = max(ours, key=lambda x: abs(x[0]))
    return {"should": f"{sym}'s report of {event} shows {name} {'above' if up else 'below'} {others:,.10g}, which is what others expect (we say {mid:,.10g})", "by": event.isoformat(),
            "p_happens": round(call.confidence, 2)}


def reaction(symbol: str, event: dt.date, time: str | None) -> float | None:
    """How far the share moved on its report, from the prices: from the last close before it to the first after it. When the hour is not known, the larger of the two days that can be meant."""
    try:
        c = [(b["t"].date(), b["c"]) for b in market.bars(symbol, "3mo")]
    except Exception as e:
        log.warning("no prices for the reaction of %s: %s", symbol, type(e).__name__)
        return None
    before = [x for d, x in c if d < event]
    here = [x for d, x in c if d >= event]                   # the day of the report and the one after it
    early = "pre" in (time or "")
    if not before or len(here) < (1 if early else 2) or event not in {d for d, _ in c}:       # without the day itself the next one would silently take its place
        return None
    morning, evening = (here[0] / before[-1] - 1) * 100, 0.0 if early else (here[1] / here[0] - 1) * 100
    return round(morning if early else evening if "after" in (time or "") else max(morning, evening, key=abs), 2)


def implied_move(symbol: str, event: dt.date) -> dict[str, Any] | None:
    """ATM straddle on the first expiry after the report, as % of spot. The market's own prediction."""
    from .sources import closed
    url = f"https://cdn.cboe.com/api/global/delayed_quotes/options/{symbol}.json"
    if closed(url):
        return None
    try:
        d = httpx.get(url, headers=UA, timeout=20, follow_redirects=True).json()["data"]
    except Exception as e:          # in December 2026 Cboe began to turn scripts away; without this line nobody would notice
        log.warning("no option quotes for %s: %s", symbol, type(e).__name__)
        return None
    spot = d["current_price"]
    by_exp: dict[str, list[dict[str, Any]]] = {}
    for o in d["options"]:
        exp = dt.datetime.strptime(o["option"][len(symbol):len(symbol) + 6], "%y%m%d").date()
        if exp > event:
            by_exp.setdefault(exp.isoformat(), []).append(o)
    if not by_exp:
        return None
    exp = min(by_exp)
    opts = by_exp[exp]
    strike = min({int(o["option"][-8:]) / 1000 for o in opts}, key=lambda k: abs(k - spot))
    legs = [o for o in opts if int(o["option"][-8:]) / 1000 == strike]
    if len(legs) != 2 or not all(o["ask"] > 0 for o in legs):      # one leg alone would halve the move and double the bet
        return None
    mid = sum((o["bid"] + o["ask"]) / 2 for o in legs)
    return {"spot": spot, "expiry": exp, "strike": strike, "straddle": round(mid, 2),
            "implied_move_pct": round(mid / spot * 100, 1)}


PREDICT_SYSTEM = """You are the desk's earnings analyst. Build OUR OWN estimate for the upcoming report,
bottom-up from evidence, not by restating analysts. Use the KPI proxies, the security profile, read-through
from peers, suppliers and customers that already reported, management commentary, and any alt-data you
can find (app rankings, player counts, web traffic, pricing checks, channel checks, job posts).

Then compare: our numbers vs consensus, and our expected stock reaction vs the options-implied move.
A trade only has edge when we expect a move larger than options already price, in a direction we are
confident about. Say 'no_view' when the evidence does not support a call; that is a valid and common answer.
Interrogate the call with the checks (real_and_size, noticed, transmission, reversal, override, reaction).
Write a concise note. End it with these, one per line; another model copies them into a form and may add nothing:
stance (beat, miss, inline, no_view); guidance (raise, maintain, cut, unknown); for each number you forecast: ours low, middle, high and the analysts' figure; earnings per share: ours and the
analysts'; the share's move you expect the day after, in %, with its sign; your confidence that this direction is right, 0 to 1; for each check: pass, concern (also when you do not know) or fail, and why.
A number you do not have: write "none", never a guess."""


class KPI(BaseModel):
    name: str
    ours_low: float
    ours_mid: float
    ours_high: float
    consensus: float | None
    evidence: str


class EarningsCall(BaseModel):
    stance: Literal["beat", "miss", "inline", "no_view"]
    guidance: Literal["raise", "maintain", "cut", "unknown"]
    kpis: list[KPI]
    eps_mid: float | None
    eps_consensus: float | None
    expected_reaction_pct: float = Field(description="signed % stock move we expect the day after")
    confidence: float = Field(ge=0, le=1)
    checks: list[Check]
    trade_idea: str = Field(description="instrument/structure, e.g. long calls, put spread, stock, or pass")
    summary: str


class Actual(BaseModel):
    reported: bool
    eps: float | None
    kpis: Annotated[dict[str, float], BeforeValidator(lambda v: {x["name"]: x["value"] for x in v} if isinstance(v, list) else v), WithJsonSchema(
        {"type": "array", "description": "only numbers that the note gives", "items": {"type": "object", "properties": {"name": {"type": "string", "description": "one of the given names, letter by letter"},
         "value": {"type": "number", "description": "in the unit of our own forecast"}}, "required": ["name", "value"]}})]        # as a plain dict the API gets an object without a single field, and the answer is always empty
    guidance: Literal["raise", "maintain", "cut", "unknown"]
    reaction_pct: float | None = Field(description="stock % move the session after the report")
    notes: str
    report_date: str = Field(default="", description="the day on which this report came out, YYYY-MM-DD; empty if the note does not say")
    report_time: Literal["pre-market", "after-hours", "unknown"] = Field(default="unknown", description="before the market opened or after it closed that day")


def _predict(sym: str, cfg: dict[str, Any], cal: dict[str, Any], event: dt.date) -> tuple[EarningsCall, str, Any]:
    s = get_settings()
    im = implied_move(sym, event) or usual_move(sym)
    mine = select(Prediction).where(Prediction.ticker == sym, Prediction.event == "earnings", Prediction.event_date == event)
    with session() as db:
        note = ((p.payload or {}).get("note") if (p := db.scalars(mine).first()) else None) or ""
    ensure_security(sym, cfg.get("type", "_default"))
    user = (f"Today is {utcnow():%d %B %Y}. COMPANY {sym}, reports {event} ({cal.get('time')}), quarter {cal.get('quarter')}.\n"
            f"Consensus EPS {cal.get('eps_forecast')} from {cal.get('n_estimates')} estimates; last year {cal.get('last_year_eps')}.\n"
            f"KPIs that move the stock: {', '.join(cfg.get('kpis', []))}\n"
            f"Options-implied move: {json.dumps(im, default=str)}\nPrice action: {json.dumps(market.snapshot(sym), default=str)}\n\n"
            f"{profile_context(sym)}")
    if not note:                        # kept before it is taken apart: when that failed, the dearest call of all was made and paid again at every run
        note = claude().research("earnings_predict", s.prediction_model, PREDICT_SYSTEM, user, effort="high", max_searches=25)
        with session() as db:
            if p := db.scalars(mine).first():
                p.payload = (p.payload or {}) | {"note": note[:20000]}
    call = claude().parse("earnings_extract", s.triage_model,
                          "Extract the note's conclusion into the schema exactly as stated.", note, EarningsCall, max_tokens=8000)
    return call, note, im


def _tier(call: EarningsCall, implied_pct: float | None) -> str:
    """Small, or no trade. Until 29 December 2026 it also made "big" ones, three times the money, though no prediction of ours has been checked against a report yet."""
    if call.stance == "no_view" or not implied_pct or any(c.verdict == "fail" for c in call.checks):
        return "watch"
    worth = abs(call.expected_reaction_pct) * (1.5 * call.confidence - .5)       # the order code asks for 1.5% after costs (execution._not_worth_its_costs): a calm share like Exxon was called a trade and then refused
    return "small" if call.confidence >= 0.6 and abs(call.expected_reaction_pct) >= 0.9 * max(implied_pct, 1.0) and worth >= 1.8 else "watch"


def _score(sym: str, p: Prediction) -> None:
    s = get_settings()
    moved, waits = reaction(sym, p.event_date, (p.consensus or {}).get("time")), (dt.date.today() - p.event_date).days < 9
    if moved is None and waits:         # once scored it is never looked at again: tomorrow the prices may answer. Asked before the model is, which costs money each time
        return
    looked = (p.payload or {}).get("looked") or 0
    if looked >= 8:                     # four days, twice a day: a report that never came was looked for, and paid, for ever
        return
    with session() as db:
        row = db.get(Prediction, p.id)
        row.payload = (row.payload or {}) | {"looked": looked + 1}
    note = claude().research("earnings_score", s.triage_model,
                             "Find the actual reported results, the day on which they came out (before the opening or after the close) and the next-session stock reaction. Facts only.",
                             f"Today is {utcnow():%d %B %Y}. {sym} reported around {p.event_date}. Find EPS, these KPIs: "
                             f"{[k['name'] for k in p.payload.get('kpis', [])]}, guidance, and the stock's % move.",
                             effort="low", max_searches=8)
    act = claude().parse("earnings_actual", s.triage_model, "Extract into the schema.",
                         f"Names for the numbers, with our own forecast to show the unit: {'; '.join(f'{k["name"]} {k["ours_mid"]:,.10g}' for k in p.payload.get('kpis', [])) or 'none'}\n\n{note}", Actual)
    if not act.reported:
        return
    came = date_in(act.report_date)
    if came and abs((came - p.event_date).days) > 10:            # it found the report of the quarter before: no answer, tomorrow again
        return
    if came and came != p.event_date:                                               # it came on another day than the last calendar we saw said
        moved = reaction(sym, came, act.report_time)
    act.reaction_pct = act.reaction_pct if moved is None else moved                 # prices before what a model read somewhere
    if act.reaction_pct is None and waits:
        return
    pay = p.payload
    kpi_err = {}
    for k in pay.get("kpis", []):
        if k["name"] in act.kpis and k["ours_mid"]:
            a = act.kpis[k["name"]]
            kpi_err[k["name"]] = {"ours_err_pct": round((k["ours_mid"] / a - 1) * 100, 2) if a else None,
                                  "cons_err_pct": round((k["consensus"] / a - 1) * 100, 2) if a and k.get("consensus") else None,
                                  "in_range": k["ours_low"] <= a <= k["ours_high"]}
    exp, real = pay.get("expected_reaction_pct"), act.reaction_pct
    score = {"stance": pay.get("stance"), "direction_right": (exp or 0) * (real or 0) > 0 if real else None,
             "expected_reaction": exp, "actual_reaction": real, "implied_move": (pay.get("implied") or {}).get("implied_move_pct"),
             "guidance_right": pay.get("guidance") == act.guidance, "kpis": kpi_err}
    with session() as db:
        row = db.get(Prediction, p.id)
        row.actual, row.score, row.stage, row.scored_at = act.model_dump(), score, "scored", utcnow()
        log_decision(db, "earnings_scored", p.id, ticker=sym, **score)
    from . import recorder
    recorder.on_earnings_scored(p.id)
    cfg = load_yaml("watchlist.yaml")["core"].get(sym, {})
    append_lesson(sym, cfg.get("type", "_default"), "lesson",
                  f"Earnings {p.event_date}: called {pay.get('stance')} / {exp}% vs actual {real}%. KPI errors {json.dumps(kpi_err)}",
                  why=act.notes[:500])
    from .telegram import send_later
    send_later(f"EARNINGS SCORED {sym}: we said {pay.get('stance')} {exp}%, actual {real}% "
         f"({'right' if score['direction_right'] else 'wrong'} direction)", topic="Research")


def _exits(usual_pct: float) -> dict[str, float]:
    """Held through the report and sold on its day, whatever happens in between: the desk's own stop (1.5 usual days) stood closer than an ordinary report moves the share, and its trailing stop
    kept winners for weeks. The stop is one usual report away, which also makes the size right: an ordinary bad report costs a quarter of a percent of the account, in Roblox as in Exxon."""
    return {"stop_pct": round(min(max(usual_pct, 5.0), 60.0), 1), "breakeven_at_r": 99, "trail_activate_r": 99, "target_r_min": 10}


def _bet(prediction_id: int, c: dict[str, Any]) -> int | None:
    """The trade on a prediction, made in the hours before the last opening ahead of the report."""
    from . import execution, recorder, simbroker
    with session() as db:
        p = db.get(Prediction, prediction_id)
        sym, event, pay = p.ticker, p.event_date, dict(p.payload or {})
    first, out = trade_days(event, c.get("time"))
    start = simbroker.session_start(sym)
    if pay.get("tier", "watch") == "watch" or pay.get("thesis_id") or start is None or start.date() != first or utcnow() >= start:
        return None
    call = EarningsCall.model_validate(pay)
    implied = (pay.get("implied") or {}).get("implied_move_pct")
    with session() as db:
        th = Thesis(ticker=sym, security_type=load_yaml("watchlist.yaml").get("core", {}).get(sym, {}).get("type", "_default"),
                    driver=f"Earnings {event}: we expect {call.stance}, {call.expected_reaction_pct:+.0f}% where {implied}% is usual or priced in", mechanism=call.summary,
                    direction="long" if call.expected_reaction_pct > 0 else "short", probability=call.confidence, expected_move_pct=abs(call.expected_reaction_pct),
                    horizon_days=(out - first).days + 1, tier=pay["tier"], checks=[x.model_dump() for x in call.checks], catalysts=[f"earnings {event} {c.get('time')}"],
                    kill_criteria=["the report is put off"], summary=call.summary, situation_snapshot=profile_context(sym),
                    meta={"source": "earnings", "hedge_idea": call.trade_idea, "earnings_prediction": prediction_id, "enter": "next_open", "first": first.isoformat(), "out": out.isoformat(),
                          "exits": _exits(implied), "claim": _promise(sym, call, event)})
        db.add(th)
        db.flush()
        db.get(Prediction, prediction_id).payload = pay | {"thesis_id": th.id}
        log_decision(db, "thesis_opened", th.id, tier=pay["tier"], ticker=sym, summary=call.summary, source="earnings")
        new = th.id
    recorder.on_thesis(new)
    execution.propose(new)
    return new


def _follow(db: Any, thesis_id: int, event: dt.date, time: str | None) -> bool:
    """The report has another day or hour than when we bet on it. Shares we hold are kept for the new one, and a bet that is over is not made twice (True); an order still waiting is withdrawn,
    and the bet is made again on its day."""
    from .db import rules_todo
    from .execution import _opening
    th = db.get(Thesis, thesis_id)
    orders = db.scalars(select(Proposal).where(Proposal.thesis_id == thesis_id, Proposal.state.in_(["proposed", "approved", "submitted", "filled", "closed"]))).all() if th else []
    if not any(o.state in ("submitted", "filled", "closed") for o in orders):
        rules_todo(db, {thesis_id: None})                     # or the order is made from that list after all, for the old day
        if th:
            th.status, th.closed_at = "closed", utcnow()
        for o in orders:
            o.state, o.note = "canceled", "the report was put on another day or hour"
        return False
    first, out = trade_days(event, time)
    th.meta = (th.meta or {}) | {"first": first.isoformat(), "out": out.isoformat()}
    for o in orders:
        if o.hold_until and o.state != "closed":
            o.hold_until = _opening(out.isoformat(), th.ticker)
    return True


def _file(sym: str, event: dt.date, c: dict[str, Any], opens: bool) -> Prediction | None:
    """The file of this report. A company that puts its report on another day keeps its file, and the prediction in it: before, a new one was opened, and the prediction waited (and was paid) again.
    What the calendar says last counts, the hour too: the day on which the share is measured hangs on it."""
    from .simbroker import ACTING
    with ACTING, session() as db:           # an order that is on its way is finished first
        mine = select(Prediction).where(Prediction.ticker == sym, Prediction.event == "earnings")
        p = db.scalars(mine.where(Prediction.event_date == event)).first()
        if p and p.stage == "scored":
            return p
        near = [p] if p else [x for x in db.scalars(mine.where(Prediction.stage != "scored")) if abs((x.event_date - event).days) <= 45]       # the next quarter's is 90 days away
        if near:
            p = max(near, key=lambda x: x.event_date)
            old, before = p.event_date, trade_days(p.event_date, (p.consensus or {}).get("time"))
            if p.event_date != event:
                log_decision(db, "earnings_moved", sym, before=p.event_date.isoformat(), event=event.isoformat())
                p.stage = "predicted" if p.stage == "frozen" else p.stage
                p.payload = {k: v for k, v in (p.payload or {}).items() if k != "looked" and (k != "note" or p.stage != "opened")}       # a note not used yet was written for the old day
            p.event_date, p.consensus = event, c
            tid = (p.payload or {}).get("thesis_id")
            if tid:
                from . import recorder
                kept = trade_days(event, c.get("time")) == before or _follow(db, tid, event, c.get("time"))
                th = db.get(Thesis, tid)
                if kept and old != event and (claim := (th.meta or {}).get("claim") if th else None):
                    th.meta = th.meta | {"claim": claim | {"should": claim["should"].replace(old.isoformat(), event.isoformat()), "by": event.isoformat()}}
                if not kept:
                    p.payload = {k: v for k, v in p.payload.items() if k != "thesis_id"}
                if old != event or not kept:
                    recorder.on_report_moved(tid, old, event if kept else None)
        elif opens:
            p = Prediction(ticker=sym, event="earnings", event_date=event, consensus=c, stage="opened")
            db.add(p)
            log_decision(db, "earnings_opened", sym, event=event.isoformat())
        else:
            return None
        db.flush()
        return p


def run_protocol() -> None:
    if not RUNNING.acquire(blocking=False):
        return
    try:
        _run_protocol()
    finally:
        RUNNING.release()


def _is_out(sym: str, event: dt.date, time: str | None) -> bool:
    """The report may be public already: whoever forecasts it now can read it. Before the opening: the first come at 11:00 UTC."""
    from .execution import _opening
    return utcnow() >= (_opening(event.isoformat(), sym, 2) if "after" in (time or "") else dt.datetime.combine(event, dt.time(10)))


def _run_protocol() -> None:
    from .telegram import send_later
    core = load_yaml("watchlist.yaml").get("core", {})
    cal = calendar()
    today = dt.date.today()
    for sym, c in cal.items():
        event = dt.date.fromisoformat(c["date"])
        days = (event - today).days
        p = _file(sym, event, c, opens=days <= 21)
        if p is not None and p.stage == "opened" and days <= 7 and not _is_out(sym, event, c.get("time")):
            from . import budget
            if budget.left("research") <= 0:
                continue
            try:
                call, note, im = _predict(sym, core.get(sym, {}), c, event)
            except Exception:
                log.exception("earnings predict failed %s", sym)
                continue
            tier = _tier(call, (im or {}).get("implied_move_pct"))
            with session() as db:
                row = db.get(Prediction, p.id)
                row.payload = call.model_dump() | {"implied": im, "tier": tier, "note": note[:20000]}
                row.stage = "predicted"
                log_decision(db, "earnings_predicted", sym, tier=tier, stance=call.stance)
            from . import recorder
            recorder.on_earnings_call(p.id)
            kp = "; ".join(f"{k.name} {k.ours_mid:,.10g} vs {k.consensus if k.consensus is None else format(k.consensus, ',.10g')}" for k in call.kpis)
            send_later(f"EARNINGS CALL {sym} ({event}, {days}d): {call.stance.upper()} guidance {call.guidance}\n"
                 f"Expect {call.expected_reaction_pct:+.1f}% vs implied {(im or {}).get('implied_move_pct')}%  "
                 f"conf {call.confidence:.0%}  tier {tier}\nKPIs: {kp}\nTrade: {call.trade_idea}\n\n{call.summary}",
                 topic="Research")
            _bet(p.id, c)                # the report may be tomorrow already
        elif p is not None and p.stage in ("predicted", "frozen"):       # frozen the day before, and a report after the close is bet on that same day
            _bet(p.id, c)
        if p is not None and p.stage == "predicted" and days <= 1:
            with session() as db:
                row = db.get(Prediction, p.id)
                row.stage, row.frozen_at = "frozen", utcnow()
    # score anything past its date
    with session() as db:
        due = db.scalars(select(Prediction).where(Prediction.stage.in_(["predicted", "frozen"]),
                                                  Prediction.event_date < today)).all()
    for p in due:
        if (today - p.event_date).days <= 10 and today >= trade_days(p.event_date, (p.consensus or {}).get("time"))[1]:          # not the morning after an evening report: the share has not moved yet
            try:
                _score(p.ticker, p)
            except Exception:
                log.exception("earnings score failed %s", p.ticker)
