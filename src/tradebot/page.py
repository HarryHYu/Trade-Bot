"""One short page of the desk for the owner's phone, the front page of the branch desk-page on GitHub, renewed every half hour, and a second, long one with everything else.
The short one is for somebody who has never seen the desk: is it working, is any of it good, what does it own and why. Until 29 December 2026 there was only the long one, 3,765 words; a stranger who read it could not say whether the bot was any good.
Nothing here that the daily export does not publish already. No model calls."""
from __future__ import annotations

import datetime as dt
import logging
import re
import statistics as st
from collections.abc import Callable
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func

from . import borrow, budget, cards, happened, hedge, hunch, ledger, lookback, market, newspaper, outsider, plain, review, scoreboard
from .broker import get_broker
from .db import ApiUsage, Card, Decision, Item, Proposal, Thesis, select, session, utcnow

log = logging.getLogger(__name__)
BRANCH = "desk-page"
MORE = "MORE.md"
ENOUGH = 30          # finished trades before anybody may say whether it can pick stocks
SPEND = {"readers": "Two readers", "explore": "Explorers", "evaluate": "Sonnet's shortlist", "research": "Opus's research", "hunch": "The slow bets", "review": "Lessons"}


def _t(x: Any, n: int = 160, whole: bool = False) -> str:
    """Text from the news or a model, safe inside a list: no keys, no links, no markup, no line breaks. `whole`: what is too long ends with a sentence and not in the middle of one. The keys go first: once a "_" is escaped, no filter knows them any more."""
    from .feed import public
    from .telegram import redact
    s = " ".join(re.sub(r"(?i)(?:https?|ftp)://\S+|www\.\S+|[^\s@]+@[^\s@]+\.\w+", "", redact(public(str(x or "")))).split())
    if len(s) > n:
        if whole and (end := max(s.rfind(x, 0, n) for x in (". ", "? ", "! "))) > n // 3:
            return _t(s[:end + 1], n)
        s = s[:n].rsplit(" ", 1)[0]
        s = (s[:s.rfind("(")] if s.rfind("(") > max(s.rfind(")"), n // 2) else s).rstrip(" ,;:.") + " ..."     # half a remark in brackets says nothing
    return re.sub(r"([\\`*_\[\]<>|~#@])", r"\\\1", s).replace("\\@", "@\u200b")


def _half(x: str, n: int = 170, whole: bool = False) -> str:
    """The second half of a sentence: it goes on in small letters and ends with one full stop."""
    s = _t(re.sub(r"^(The|A|An|Its?|This|That|These|Those)(?=\s)", lambda m: m[0].lower(), x.strip()), n, whole)
    return s if not s or s.endswith(("...", "\u2026", "?", "!", '."', ".'", ".\u201d")) else s.rstrip(".") + "."


def _entry(head: str, *lines: str) -> str:
    """One item of a list, a line for each part. No tables: on a phone they become tall empty boxes with the reasons out of sight."""
    return "- " + "  \n  ".join([head, *(x for x in lines if x)])


_day = lambda d: f"{d:%-d %b}" if d else "-"
_when = lambda s: _day(dt.date.fromisoformat(s[:10]))
_bet = lambda down: "falls" if down else "rises"


# ---------- the short page ----------

_bold = lambda x: f"**{'-' if round(x) < 0 else '+' if round(x) > 0 else ''}${abs(x):,.0f}**"
_cap = lambda x: x[:1].upper() + x[1:]
_plus = lambda x: review._usd(x) if round(x) else "$0"


def _began(db: Any) -> dt.datetime:
    """When the account began. What was traded before a reset belongs to another one."""
    from .db import kv_get
    return dt.datetime.fromisoformat(kv_get(db, "sim_reset_at", "") or kv_get(db, "sim_reset_day", "") or "2000-01-01")


_made = lambda p: float(p["unrealized_pl"]) + p.get("paid", 0.0)            # with its dividends and borrowing fees: on the day a fund pays, its price falls by as much


def _closed_trades() -> list[tuple[float, float]]:
    """(profit in dollars, in per cent of what was put in) of every finished trade, without the market hedge."""
    with session() as db:
        rows = db.scalars(select(Proposal).where(Proposal.filled_at >= _began(db), Proposal.state == "closed", Proposal.role == "main", Proposal.pnl_usd.is_not(None), Proposal.fill_price.is_not(None))).all()
        return [(p.pnl_usd, 100 * p.pnl_usd / (p.fill_price * p.qty)) for p in rows if p.symbol != hedge.symbol() and p.fill_price and p.qty]


def _headline(gain: float, done: list[tuple[float, float]]) -> str:
    """What the numbers allow to be said, and no more."""
    if len(done) < ENOUGH:
        money = "No profit yet" if gain <= 0 else "It is ahead so far"
        return f"**It runs. {money}, and there is no proof that it can pick stocks.** That takes at least {ENOUGH} finished trades; it has {len(done) or 'none'}."
    v = [x for _, x in done]
    avg, wide = st.mean(v), 1.64 * st.stdev(v) / len(v) ** .5
    luck = "That is more than luck usually gives." if avg > wide else "It loses more than bad luck explains." if avg < -wide else "That can still be luck, good or bad."
    return f"**It runs. {len(v)} finished trades, {avg:+.1f}% each on average.** {luck}"


def _now() -> list[str]:
    from .config import get_settings
    a = get_broker().account()
    eq, start = float(a["equity"]), get_settings().sim_starting_cash
    gain, done = eq - start, _closed_trades()
    held = get_broker().positions()
    open_, guard = sum(_made(p) for p in held if p["symbol"] != hedge.symbol()), hedge.result(held) if get_settings().broker == "sim" else sum(_made(p) for p in held if p["symbol"] == hedge.symbol())
    over = sum(x for x, _ in done)
    parts = f"open bets {_plus(open_)}, {len(done)} finished {_plus(over)}, " + (f"the bet against the market {_plus(guard)}, " if guard else "") + f"fees and the rest {_plus(gain - open_ - over - guard)}"
    out = [_headline(gain, done), "", f"- Pretend money: **${eq:,.0f}** of ${start:,.0f}, so {_bold(gain)} ({parts})"]
    ny = ZoneInfo("America/New_York")
    with session() as db:
        first = db.scalar(select(func.min(Proposal.filled_at)).where(Proposal.filled_at >= _began(db)))
        since = utcnow() - dt.timedelta(days=5)
        acts = [(when.replace(tzinfo=dt.UTC).astimezone(ny).date(), kind) for p in db.scalars(select(Proposal).where(Proposal.role == "main", (Proposal.filled_at >= since) | (Proposal.closed_at >= since)))
                for when, kind in ((p.filled_at, "in"), (p.closed_at if p.fill_price else None, "out")) if when and when >= since]
    if acts:
        day = max(d for d, _ in acts)
        out.append(f"- Last trades, {day:%a %-d %b}: {sum(d == day and k == 'in' for d, k in acts)} bets started, {sum(d == day and k == 'out' for d, k in acts)} ended")
    if first and (spy := review._spy_change((first - dt.timedelta(days=1)).date().isoformat())) is not None:
        out.append(f"- Since the first trade on {_day(first)}: us {review._pct(eq / start - 1)}, the US stock market {review._pct(spy)}")
    return [*out, ""]


def _held() -> list[tuple[Any, ...]]:
    """(position, order, idea, plain words, promise) of everything held but the hedge, by the day on which its reason is judged."""
    with session() as db:
        mine = {p.symbol: (p, th) for p, th in db.execute(select(Proposal, Thesis).outerjoin(Thesis, Thesis.id == Proposal.thesis_id).where(Proposal.state == "filled", Proposal.role == "main"))}
        db.expunge_all()
    rows = [(x, *mine.get(x["symbol"], (None, None))) for x in get_broker().positions() if x["symbol"] != hedge.symbol()]
    rows = [(x, p, th, plain.of(th), ((th.meta or {}).get("claim") if th else None) or {}) for x, p, th in rows]
    return sorted(rows, key=lambda r: (r[4].get("by") or "9999", r[0]["symbol"]))


# Independent count of 29 December 2026 on 383 judged ideas (tuning_log.md); it does not change any more, new ideas carry a chance of their own.
STRICT = "14 of 53 (26%) came true for the reason we gave, against 15 of 61 (25%) of the ideas we threw away. A stranger would have expected about the same. So there is no sign yet that we know more than others."


def _good() -> list[str]:
    """Is the picking any good? Three answers: our reasons on old cases, our finished trades, our promises."""
    got = [plain.verdict(said)[0] for *_, said, _ in _held()]
    out = []
    if got:
        n = lambda k: got.count(k)
        bits = [f"{c} {w}" for c, w in ((n("yes"), "worked"), (n("maybe"), "maybe"), (n("no"), "made next to nothing or worse"), (n("untested"), "never tested")) if c]
        out.append(f"- **The reasons behind what it owns**, tried on old cases: {', '.join(bits)}.")
        if n("no") + n("untested") > len(got) / 2:
            out.append("- **Why own them, then?** Two AI readers picked most of them from the news. The small bets test whether their choice is worth more than the reason alone. If it is not, they stop.")
    done = _closed_trades()
    out.append(f"- **Finished trades:** {len(done)}, {sum(x > 0 for x, _ in done) or 'none'} of them made money. We look for the first time after {ENOUGH}." if done else f"- **Finished trades:** none yet. We look for the first time after {ENOUGH}.")
    known = [(x, ok) for x in ledger.load("leads") if x.get("judgement") and (ok := ledger.came_true(x["judgement"])) is not None]
    promised = [(x["p_happens"], ok) for x, ok in known if x.get("p_happens") and x["stance"] != "rejected"]
    if promised:
        out.append(f"- **Our promises:** each bet says what must happen, and how likely we think it is. {len(promised)} have been checked: we expected {sum(p for p, _ in promised):.1f} to come true, {sum(ok for _, ok in promised)} did.")
    else:
        days = sorted(c["by"] for *_, c in _held() if c.get("by"))
        out.append("- **Our promises:** each bet says what must happen, and how likely we think it is." + (f" The first is checked on {_when(days[0])}." if days else ""))
    out += [said for said in (happened.line(), outsider.line()) if said]
    if kept := [ok for x, ok in known if x["stance"] != "rejected" and not x.get("p_happens")]:
        out.append(f"- **Older ideas**, most of them only watched and not bought: {sum(kept)} of {len(kept)} came true ({sum(kept) / len(kept):.0%}). Many of these only repeated news that was out. Counted strictly, {STRICT}")
    return [*out, ""]


def _owns() -> list[str]:
    held = _held()
    if not held:
        return ["Nothing right now.", ""]
    at = lambda x: float(x["qty"]) * float(x["current_price"])
    up, down = sum(at(x) for x, *_ in held if at(x) > 0), -sum(at(x) for x, *_ in held if at(x) < 0)
    guard = -sum(at(x) for x in get_broker().positions() if x["symbol"] == hedge.symbol())
    out = [f"${up:,.0f} says that shares go up" + (f", ${down:,.0f} that shares go down" if down else "") + (f". Another ${guard:,.0f} bets against the whole US market, so that only the choice of shares counts, not the mood of the market." if guard > 0 else "."),
           "", "The date is the day on which we check whether the reason was right. The percentage is how sure we are of that.", ""]
    for x, _, th, said, claim in held:
        q, val = float(x["qty"]), at(x)
        right = (said or {}).get("right_if") or claim.get("should")
        slow = " (a slow bet, for months)" if th and (th.meta or {}).get("source") == hunch.SOURCE else ""
        out.append(_entry(f"**{_when(claim['by']) + ': ' if claim.get('by') else ''}{_t(market.called(x['symbol']))}**, ${abs(val):,.0f} that it {_bet(q < 0)}, now {_plus(_made(x))}{slow}",
                          _t(said["why"] if said else (th.driver if th else ""), 220),
                          (f"Right if {_half(right)}" if right and _half(right) else "") + (f" {claim['p_happens']:.0%} sure." if claim.get("p_happens") else ""),
                          f"Did this kind of reason work before? **{_cap(_t(plain.verdict(said)[1]))}**" if said else ""))
    return [*out, ""]


DROPPED = "its idea was dropped"
CALLED_OFF = ((re.compile(r"cannot be borrowed: 0 shares.*|only 0 shares to borrow.*"), "nobody lent its shares that day, and only borrowed shares can be bet on a fall"),
              (re.compile(r"only [\d,]+ shares to borrow.*"), "too few of its shares were lent that day, and only borrowed shares can be bet on a fall"),
              (re.compile(r"no list of shares to borrow.*"), "the list of shares that can be borrowed did not come"),
              (re.compile(r"cannot be sold short: .*"), "bets on a fall are not possible in this share"))


def _fell_through(days: int = 4) -> list[str]:
    """Orders called off at the opening. The first Hong Kong short of the year vanished from this page without a word on 29 December 2026. One line for each company, and
    what we dropped ourselves says why: "its idea was dropped" told nobody anything."""
    with session() as db:
        rows = db.scalars(select(Proposal).where(Proposal.state == "canceled", Proposal.role == "main", Proposal.note != "", Proposal.created_at >= utcnow() - dt.timedelta(days=days))
                          .order_by(Proposal.id.desc()).limit(20)).all()
        held = set(db.scalars(select(Proposal.symbol).where(Proposal.role == "main", Proposal.state.in_(("approved", "submitted", "filled")))))
        said: dict[str, tuple[bool, str, str]] = {}
        for p in rows:
            why, ours = p.note, p.note.startswith(DROPPED)
            if ours:
                last = db.scalars(select(Decision).where(Decision.kind == "thesis_killed", Decision.ref == str(p.thesis_id)).order_by(Decision.id.desc()).limit(1)).first()
                why = str((last.payload or {}).get("reason") or "") if last else ""
            why = next((plain_ for bad, plain_ in CALLED_OFF if bad.fullmatch(why)), why)
            if why and p.symbol not in held and (p.symbol not in said or said[p.symbol][0] and not ours):       # what stopped an order counts more than what we dropped before
                said[p.symbol] = (ours, _bet(p.side == "sell"), why)
    return [f"- {'Dropped by us' if ours else 'Called off'}: **{_t(market.called(tk))}**, that it {bet}. Why: {_half(why, 220, True) if ours else _t(why, 220)}" for tk, (ours, bet, why) in list(said.items())[:5]]


def _soon() -> list[str]:
    with session() as db:
        rows = db.execute(select(Proposal, Thesis).outerjoin(Thesis, Thesis.id == Proposal.thesis_id).where(Proposal.state == "approved", Proposal.role == "main").order_by(Proposal.id)).all()
        out = [_entry(f"**{_t(market.called(p.symbol))}**, ${p.notional:,.0f} that it {_bet(p.side == 'sell')}" + (" (only on paper: a real order would have to be bigger)" if borrow.paper_only(p.symbol, p.qty, p.entry_ref_price) else ""),
                      _t((plain.of(th) or {}).get("why") or (th.driver if th else p.rationale), 220), f"Did this kind of reason work before? **{_cap(_t(plain.verdict(plain.of(th))[1]))}**" if plain.of(th) else "") for p, th in rows[:8]]
    return [*(out or ["No order is waiting.", ""]), *_fell_through(), ""]


def _watching(n: int = 6) -> list[str]:
    """The notebook of the slow bets: what it has seen growing, with the first number and the last."""
    said, out = hunch.line(), []
    for r in hunch.watching()[:n]:
        seen = r["seen"]
        then = f" On {_when(seen[0]['day'])}: {_t(seen[0]['number'], 110)}." if len(seen) > 1 else ""
        out.append(f"- **{_cap(_t(r['thing'], 80))}**" + (f" ({_t(r['company'], 50)})" if r["company"] else "") + (f": {_half(seen[-1]['number'], 130)}{then}" if seen else ""))
    return [*([f"{_t(said, 200)}.", ""] if said else []), *(out or ["Nothing yet. Once a day it looks for things that more and more people want, and writes down their numbers here."]), ""]


def _dates() -> list[str]:
    """Only the days themselves; what is decided on them stands on the long page."""
    from . import diary
    until = utcnow() + dt.timedelta(days=10)
    out = [f"- {_day(e['due'])}: {_t(e['title'], 140)}" for e in diary.shown(ahead=8)[0] if e["due"] <= until][:5]
    return [*(out or ["Nothing in the next ten days."]), ""]


SHORT: tuple[tuple[str, Callable[[], list[str]]], ...] = (("", _now), ("Is any of it good?", _good), ("What it owns, and why", _owns), ("Bets that start at the next opening", _soon), ("What it is watching for a slow bet", _watching), ("Dates it waits for", _dates))


# ---------- the long page ----------

def _account() -> list[str]:
    from .config import get_settings
    a = get_broker().account()
    eq, start = float(a["equity"]), get_settings().sim_starting_cash
    return [f"**${eq:,.0f}** of ${start:,.0f} at the start ({review._pct(eq / start - 1)}). Today {review._pct(eq / float(a['last_equity']) - 1)}. Pretend money, real prices.", ""]


def _holding() -> list[str]:
    rows = []
    with session() as db:
        mine = {p.symbol: (p.filled_at, th.driver if th else p.rationale, review._who(th), (th.meta or {}).get("claim") if th else None) for p, th in
                db.execute(select(Proposal, Thesis).outerjoin(Thesis, Thesis.id == Proposal.thesis_id).where(Proposal.state == "filled", Proposal.role == "main"))}
        waiting = db.scalars(select(Proposal).where(Proposal.state == "approved", Proposal.role == "main")).all()
    waits = [f"{_t(market.called(p.symbol))} {_bet(p.side == 'sell')}" + (f" ({small})" if (small := borrow.paper_only(p.symbol, p.qty, p.entry_ref_price)) else "") for p in waiting]
    for p in get_broker().positions():
        q, paid, now = (float(p[k]) for k in ("qty", "avg_entry_price", "current_price"))
        since, why, who, said = mine.get(p["symbol"], (None, "", "", None))
        if p["symbol"] == hedge.symbol():
            why, who = "bets against the whole market, so that the rest is about the stocks and not about the market's mood", "protection"
        rows.append(_entry(f"**{_t(market.called(p['symbol']))} {_bet(q < 0)}**: {review._pct((now / paid - 1) * (1 if q > 0 else -1))} ({review._usd(_made(p))})"
                           + (f" since {_day(since)}" if since else "") + f", {'bought' if q > 0 else 'sold short'} at {paid:,.2f}, now {now:,.2f}", f"{_t(who)}: {_t(why, 300)}" + (f" ({small})" if (small := borrow.paper_only(p["symbol"], q, now)) else ""),
                           f"Our reason was right if{f' by {_when(said['by'])}' if said.get('by') else ''}: {_t(said['should'], 300)}" if said and said.get("should") else ""))
    out = [*rows, ""] if rows else ["Nothing right now.", ""]
    fell = _fell_through()
    return out + ([f"Waiting for the next open: {', '.join(waits[:12])}", ""] if waits else []) + ([*fell, ""] if fell else [])


def _closed(days: int = 14) -> list[str]:
    with session() as db:
        done = db.execute(select(Proposal, Thesis).outerjoin(Thesis, Thesis.id == Proposal.thesis_id)
                          .where(Proposal.closed_at >= utcnow() - dt.timedelta(days=days), Proposal.role == "main").order_by(Proposal.closed_at.desc()).limit(20)).all()
    rows = [_entry(f"**{_t(market.called(p.symbol))} {_bet(p.side == 'sell')}**: {review._usd(p.pnl_usd or 0)}, closed {_day(p.closed_at)} ({_t(review.WHY.get(p.exit_reason or '', p.exit_reason))})",
                   f"{_t(review._who(th))}: {_t(th.driver if th else p.rationale)}") for p, th in done]
    return [*(rows or ["None."]), ""]


def _ideas(days: int = 7) -> list[str]:
    with session() as db:
        last: dict[str, Thesis] = {}
        for t in db.scalars(select(Thesis).where(Thesis.opened_at >= utcnow() - dt.timedelta(days=days)).order_by(Thesis.opened_at.desc())):
            last.setdefault(t.ticker, t)                # what we think of a stock now, not every time we looked
        orders = {p.thesis_id: p.state for p in db.scalars(select(Proposal).where(Proposal.role == "main", Proposal.thesis_id.in_([t.id for t in last.values()])).order_by(Proposal.id))}
        doing = lambda t: ("in it" if orders.get(t.id) == "filled" else "order waiting" if orders.get(t.id) in ("proposed", "approved", "submitted") and t.status == "open" else
                           "traded, over" if orders.get(t.id) == "closed" else "dropped" if t.status == "killed" else "over" if t.status != "open" else "watching" if t.tier == "watch" else "called off at the opening" if orders.get(t.id) == "canceled" else "not traded")
        rank = ["in it", "order waiting", "called off at the opening", "watching", "not traded", "traded, over", "over", "dropped"]
        rows = [_entry(f"**{_t(t.ticker)} {_bet(t.direction == 'short')}**: {doing(t)}, {_t(review._who(t))}, {_day(t.opened_at)}" + (f", chance {t.probability:.0%}" if t.probability else ""),
                       f"What is happening: {_t(t.driver, 220)}") for t in sorted(last.values(), key=lambda t: rank.index(doing(t)))[:12]]
    return [*(rows or ["None this week."]), ""]


VIA = {"free": "found by a scout without an assignment", "link": "two facts put together", "paper": "from the reader of the whole day's news", "sonnet": "passed on by Sonnet", "opus": "passed on by Opus", "diary": "from our diary"}


def _diary() -> list[str]:
    """Decisions that have a date: what comes next, and what the last ones brought."""
    from . import diary
    ahead, past = diary.shown()
    out = [_entry(f"**{_day(e['due'])}**: {_t(e['title'])}", _t(e["rule"], 260), "Judged by hand, the bot cannot trade it." if e["who"] != "bot" else "") for e in ahead]
    if past:
        out += ["", "Lately:", ""] + [_entry(f"**{_day(e['due'])}**: {_t(e['title'])}", _t(said, 260)) for e, said in past[:6]]
    return [*(out or ["Nothing written down."]), ""]


def _found(days: int = 3) -> list[str]:
    """What the scouts brought back, oddest first, and how far it got."""
    f = cards.funnel()
    now = f["now"]
    said = {"new": "just in", "looking": "sent back: something is missing", "ready": "waiting to be read", "read": "read, not traded", "traded": "traded", "out": "not for us", "unread": "no room to read it"}
    out = [f"In the last 24 hours {f['made']} finds, {f['by'].get('free', 0)} of them by scouts without an assignment. {now.get('traded', 0)} traded, {now.get('read', 0) + now.get('no order', 0)} read and not traded, "
           f"{f['waiting']} waiting to be read.", ""] if f["made"] else []
    with session() as db:
        rows = db.scalars(select(Card).where(Card.created_at >= utcnow() - dt.timedelta(days=days)).order_by((Card.status == "traded").desc(), Card.surprise.desc(), Card.id.desc()).limit(10)).all()
        no = cards.stopped(db, rows)
        out += [_entry(f"**{_t(x.ticker) or 'nothing listed yet'}**: {'both readers wanted it, but nothing was bought or sold' if x.id in no else said.get(x.status, x.status)}, {VIA.get(x.via, 'found on an assignment')}, {_day(x.created_at)}", _t(x.boxes.get("what"), 240),
                       f"Why not: {_t(no.get(x.id) or x.result, 200)}" if x.id in no or x.status in ("read", "out") else "") for x in rows]
    return [*(out or ["Nothing yet."]), ""]


def _thrown(days: int = 3) -> list[str]:
    since = (dt.date.fromisoformat(ledger._today()) - dt.timedelta(days=days)).isoformat()
    who = {"claude_code": "Claude Code", "opus": "Opus", "readers": "two readers", "cards": "the card readers", "risk": "the limits", **{r: review.WHO[r] for r in review.RULES}, "sonnet": "Sonnet"}        # in this order: the last word first
    rows = [x for x in ledger.load("leads") if x["stance"] == "rejected" and x["flagged"] >= since and x.get("stage") in who and "no reason given" not in x.get("reason", "")]
    rows.sort(key=lambda x: x["flagged"], reverse=True)
    rows.sort(key=lambda x: list(who).index(x["stage"]))
    return [*([_entry(f"**{_t(x['ticker'])}**, by {who[x['stage']]}, {_when(x['flagged'])}", f"The idea: {_t(x['idea'], 140)}", f"Why not: {_t(x.get('reason'), 220)}") for x in rows[:10]] or ["None."]), ""]


def _reasons() -> list[str]:
    """The owner's measure of success: did what we said would happen happen, whatever the price did. Judged by hand in the review sessions. Asks nobody for prices."""
    known = [(x, ledger.came_true(x["judgement"])) for x in ledger.load("leads") if x.get("judgement")]
    said = [(x, ok) for x, ok in known if ok is not None]
    if not said:
        return ["Nothing judged yet.", ""]
    kept, thrown = ([ok for x, ok in said if (x["stance"] == "rejected") == out] for out in (False, True))
    mute = sum(ledger.said_nothing(x["judgement"]) for x, _ in known)
    share = lambda v: f"{sum(v)} of {len(v)} ({sum(v) / len(v):.0%})" if v else "none yet"
    sure = lambda v: 1.64 * (sum(v) / len(v) * (1 - sum(v) / len(v)) / len(v)) ** .5
    far = kept and thrown and sum(kept) / len(kept) - sum(thrown) / len(thrown)
    says = "" if not kept or not thrown else " Too close to say anything." if min(len(kept), len(thrown)) < 10 or abs(far) < sure(kept) + sure(thrown) else " A clear difference, but no fair one: what we throw away is often a safe guess (\"nothing will change\")."
    out = [f"**{share(kept)}** of the ideas we kept and could check. Of the ideas we threw away, {share(thrown)} came true.{says}",
           f"Another {len(known) - len(said) - mute} cannot be told yet" + (f", and {mute} named nothing that could still happen (many only repeated news that was out), so nobody can check them" if mute else "")
           + ". Right does not mean money made: often the price had moved before us.", ""]
    last: dict[str, tuple[dict[str, Any], bool]] = {}
    for x, ok in sorted(said, key=lambda y: y[0]["flagged"], reverse=True):
        if x["stance"] != "rejected":
            last.setdefault(x["ticker"], (x, ok))
    price = lambda x: f", price {review._pct(x['final']['edge'])} our way in ten sessions" if (x.get("final") or {}).get("edge") is not None else ""
    return out + [_entry(f"**{_t(x['ticker'])}: {'right' if ok else 'wrong'}**, {_when(x['flagged'])}{price(x)}", f"We said: {_t(x['idea'], 180)}",
                         f"What happened: {_t(re.sub(r'^\[[^\]]*\] *', '', x['judgement'].get('notes') or '') or x['judgement'].get('actual_driver'), 260)}") for x, ok in list(last.values())[:8]] + [""]


def _late(days: int = 14) -> list[str]:
    """Big moves of the last days that could have been seen before: what the evening's look-back found."""
    rows = lookback.table(days)
    if not rows:
        return ["Nothing looked back at yet.", ""]
    seen = [x for x in rows if lookback.could(x)]
    why = sum(x.get("known") != "UNKNOWN" for x in rows)
    out = [f"Every evening the scouts ask why the day's most unusual moves happened. {len(rows)} looked at in two weeks, a reason found for {why}, and {len(seen)} could have been seen beforehand.", ""]
    said = {"DATED": "the date was fixed", "EARLIER": "it stood somewhere before", "LINKED": "it followed from something else"}
    return out + [_entry(f"**{_t(x['symbol'])}**, {_when(x['day'])}: {_t(x.get('event'), 100)}", f"Why: {_t(x.get('reason'), 200)}", f"Could have been known, {said.get(x['known'], x['known'])} ({_when(x['stood_on'][:10])}): {_t(x.get('proof'), 260)}",
                         f"What we had: {_t(x.get('had'), 160)}") for x in seen[::-1][:8]] + [""]


def _working() -> list[str]:
    L = [x.strip() for x in scoreboard.summary().splitlines() if "LIVE TEST" in x or "scored so far" in x] + [x.strip() for x in review.rule_record().splitlines()]
    L += [x.removeprefix("- ").capitalize() for x in ledger.picked_or_not(ledger._today(), settled=True)] + [newspaper.line()]
    return [f"- {_t(x, 400)}" for x in L if x] + [""]


def _money() -> list[str]:
    now = utcnow()
    with session() as db:
        spent = lambda since: float(db.scalar(select(func.sum(ApiUsage.cost_usd)).where(ApiUsage.ts >= since)) or 0)
        month, day = spent(now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)), spent(now - dt.timedelta(hours=24))
        items = db.scalar(select(func.count()).select_from(Item).where(Item.observed_at >= now - dt.timedelta(hours=24))) or 0
        read = db.scalar(select(func.count()).select_from(Decision).where(Decision.kind == "read_twice", Decision.ts >= now - dt.timedelta(hours=24))) or 0
    first = now.replace(hour=0, minute=0, second=0, microsecond=0)
    parts = ", ".join(f"{SPEND[g]} ${budget._spent(first, budget.GROUPS[g][1]):.2f}" for g in SPEND)
    from .config import get_settings
    return [f"${month:.0f} this month of the ${get_settings().pipeline_budget:.0f} it may spend, ${day:.2f} in the last 24 hours. Today: {parts}.", "", f"In the last 24 hours it looked at {items:,} items and read {read} ideas twice.", ""]


PARTS: tuple[tuple[str, Callable[[], list[str]]], ...] = (
    ("", _account), ("What we hold", _holding), ("Closed in the last two weeks", _closed), ("Were our reasons right?", _reasons), ("Dates we are waiting for", _diary), ("What the scouts found lately", _found), ("Ideas of this week", _ideas), ("The notebook of the slow bets", lambda: _watching(40)),
    ("Thrown away lately, and why", _thrown), ("Seen too late", _late), ("Is any of it working?", _working), ("What it costs", _money))


def _put(parts: tuple[tuple[str, Callable[[], list[str]]], ...]) -> list[str]:
    out = []
    for title, part in parts:
        try:
            body = part()
        except Exception:               # a missing price must not take the page away
            log.exception("page: %s failed", part.__name__)
            body = ["Not available right now.", ""]
        out += ([f"## {title}", ""] if title else []) + body
    return out


def build() -> dict[str, str | bytes]:
    try:
        ledger.merge_judgements()       # what a review session has just judged; otherwise it waits for the morning
    except Exception:
        log.exception("page: judgements not merged")
    png = Path(ledger._dir()) / "equity.png"
    here = utcnow().replace(tzinfo=dt.UTC).astimezone(ZoneInfo("Pacific/Auckland"))
    when = f"Updated {here:%a %-d %b, %-I:%M} {here:%p}".replace("AM", "am").replace("PM", "pm") + " New Zealand time, every half hour."
    short = ["# Trading robot: is it working?", "", *_put(SHORT), f"{when} [Everything else]({MORE}): what the scouts found, what was thrown away and why, all tests, the costs."]
    long = ["# The paper desk, everything", "", "[Back to the short page](README.md)", ""]
    for part in PARTS:
        long += _put((part,))
        if part[1] is _account and png.exists():
            long += ["![The account against the US market](equity.png)", ""]
    long += [f"{when} The chart is renewed once a day."]
    from .feed import public
    from .telegram import redact
    safe = lambda lines: redact(public("\n".join(lines) + "\n"))
    return {"README.md": safe(short), MORE: safe(long)} | ({"equity.png": png.read_bytes()} if png.exists() else {})


def link() -> str:
    from .config import get_settings
    s = get_settings()
    return f"https://github.com/{s.github_feed_repo}/tree/{BRANCH}" if s.github_feed_token else ""


def export() -> None:
    from . import feed
    from .config import get_settings
    if get_settings().github_feed_token:
        feed.push(build(), f"Page {utcnow():%Y-%m-%d %H:%M} UTC", BRANCH, "", fresh=True)
