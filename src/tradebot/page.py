"""One readable page of the desk for the owner's phone: the front page of the branch desk-page on GitHub, renewed every half hour.
Nothing here that the daily export does not publish already. No model calls."""
from __future__ import annotations

import datetime as dt
import logging
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy import func

from . import borrow, budget, cards, hedge, ledger, lookback, market, review, scoreboard
from .broker import get_broker
from .db import ApiUsage, Card, Decision, Item, Proposal, Thesis, select, session, utcnow

log = logging.getLogger(__name__)
BRANCH = "desk-page"
SPEND = {"readers": "Two readers", "explore": "Explorers", "evaluate": "Sonnet's shortlist", "research": "Opus's research", "review": "Lessons"}


def _t(x: Any, n: int = 160) -> str:
    """Text from the news or a model, safe inside a list: no keys, no links, no markup, no line breaks. The keys go first: once a "_" is escaped, no filter knows them any more."""
    from .feed import public
    from .telegram import redact
    s = " ".join(re.sub(r"(?i)(?:https?|ftp)://\S+|www\.\S+|[^\s@]+@[^\s@]+\.\w+", "", redact(public(str(x or "")))).split())
    s = s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " ..."
    return re.sub(r"([\\`*_\[\]<>|~#@])", r"\\\1", s).replace("\\@", "@\u200b")


def _entry(head: str, *lines: str) -> str:
    """One item of a list, a line for each part. No tables: on a phone they become tall empty boxes with the reasons out of sight."""
    return "- " + "  \n  ".join([head, *(x for x in lines if x)])


_day = lambda d: f"{d:%-d %b}" if d else "-"
_when = lambda s: _day(dt.date.fromisoformat(s[:10]))
_bet = lambda down: "falls" if down else "rises"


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
        rows.append(_entry(f"**{_t(market.called(p['symbol']))} {_bet(q < 0)}**: {review._pct((now / paid - 1) * (1 if q > 0 else -1))} ({review._usd(float(p['unrealized_pl']))})"
                           + (f" since {_day(since)}" if since else "") + f", {'bought' if q > 0 else 'sold short'} at {paid:,.2f}, now {now:,.2f}", f"{_t(who)}: {_t(why, 300)}" + (f" ({small})" if (small := borrow.paper_only(p["symbol"], q, now)) else ""),
                           f"Our reason was right if{f' by {_when(said['by'])}' if said.get('by') else ''}: {_t(said['should'], 300)}" if said and said.get("should") else ""))
    out = [*rows, ""] if rows else ["Nothing right now.", ""]
    return out + ([f"Waiting for the next open: {', '.join(waits[:12])}", ""] if waits else [])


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
                           "traded, over" if orders.get(t.id) == "closed" else "dropped" if t.status == "killed" else "over" if t.status != "open" else "watching" if t.tier == "watch" else "not traded")
        rank = ["in it", "order waiting", "watching", "not traded", "traded, over", "over", "dropped"]
        rows = [_entry(f"**{_t(t.ticker)} {_bet(t.direction == 'short')}**: {doing(t)}, {_t(review._who(t))}, {_day(t.opened_at)}" + (f", chance {t.probability:.0%}" if t.probability else ""),
                       f"What is happening: {_t(t.driver, 220)}") for t in sorted(last.values(), key=lambda t: rank.index(doing(t)))[:12]]
    return [*(rows or ["None this week."]), ""]


VIA = {"free": "found by a scout without an assignment", "link": "two facts put together", "sonnet": "passed on by Sonnet", "opus": "passed on by Opus", "diary": "from our diary"}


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
    said = {"new": "just in", "looking": "sent back: something is missing", "ready": "waiting for the two readers", "read": "read, not traded", "traded": "traded", "out": "not for us", "unread": "no room to read it"}
    out = [f"In the last 24 hours {f['made']} finds, {f['by'].get('free', 0)} of them by scouts without an assignment. {now.get('traded', 0)} traded, {now.get('read', 0) + now.get('no order', 0)} read and not traded, "
           f"{f['waiting']} waiting to be read.", ""] if f["made"] else []
    with session() as db:
        rows = db.scalars(select(Card).where(Card.created_at >= utcnow() - dt.timedelta(days=days)).order_by((Card.status == "traded").desc(), Card.surprise.desc(), Card.id.desc()).limit(10)).all()
        no = cards.stopped(db, rows)
        out += [_entry(f"**{_t(x.ticker) or 'nothing listed yet'}**: {'both readers wanted it, but no order was made' if x.id in no else said.get(x.status, x.status)}, {VIA.get(x.via, 'found on an assignment')}, {_day(x.created_at)}", _t(x.boxes.get("what"), 240),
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
    says = "" if not kept or not thrown else " That is too close to say whether our choosing helps." if min(len(kept), len(thrown)) < 10 or abs(far) < sure(kept) + sure(thrown) else \
        " So our choosing helps." if far > 0 else " So our choosing does harm."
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
    L += [x.removeprefix("- ").capitalize() for x in ledger.picked_or_not(ledger._today(), settled=True)]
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
    ("", _account), ("What we hold", _holding), ("Closed in the last two weeks", _closed), ("Were our reasons right?", _reasons), ("Dates we are waiting for", _diary), ("What the scouts found lately", _found), ("Ideas of this week", _ideas),
    ("Thrown away lately, and why", _thrown), ("Seen too late", _late), ("Is any of it working?", _working), ("What it costs", _money))


def build() -> dict[str, str | bytes]:
    try:
        ledger.merge_judgements()       # what a review session has just judged; otherwise it waits for the morning
    except Exception:
        log.exception("page: judgements not merged")
    out = ["# The paper desk", ""]
    png = Path(ledger._dir()) / "equity.png"
    for title, part in PARTS:
        try:
            body = part()
        except Exception:               # a missing price must not take the page away
            log.exception("page: %s failed", part.__name__)
            body = ["Not available right now.", ""]
        out += ([f"## {title}", ""] if title else []) + body
        if part is _account and png.exists():
            out += ["![The account against the US market](equity.png)", ""]
    out += [f"Updated {utcnow():%-d %B %Y, %H:%M} UTC, every half hour. The chart is renewed once a day."]
    from .feed import public
    from .telegram import redact
    return {"README.md": redact(public("\n".join(out) + "\n"))} | ({"equity.png": png.read_bytes()} if png.exists() else {})


def link() -> str:
    from .config import get_settings
    s = get_settings()
    return f"https://github.com/{s.github_feed_repo}/tree/{BRANCH}" if s.github_feed_token else ""


def export() -> None:
    from . import feed
    from .config import get_settings
    if get_settings().github_feed_token:
        feed.push(build(), f"Page {utcnow():%Y-%m-%d %H:%M} UTC", BRANCH, "", fresh=True)
