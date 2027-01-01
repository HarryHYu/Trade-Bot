"""Daily performance review for Telegram: how the paper account did, what the desk did in the last 24 hours, and how
its calls are scoring. Built from the broker, the database and the ledger; no model calls."""
from __future__ import annotations

import datetime as dt
import logging
import statistics as st
import textwrap
from pathlib import Path

from sqlalchemy import func

from . import borrow, budget, hedge, ledger, market, newspaper, plain, scoreboard
from .broker import get_broker
from .db import Decision, Item, Lead, Mission, Proposal, Thesis, select, session, utcnow
from .llm import spend_by_key


log = logging.getLogger(__name__)


WHO = {"claude_code": "Claude Code", "readers": "two readers", "cards": "the card readers", "hunch": "the slow bets", "new_shares": "rule: new shares", "doubled": "rule: doubled", "halted": "rule: halted", "insiders": "rule: insiders", "hk_unlock": "rule: Hong Kong, first year over",
       "special_dividend": "rule: special dividend", "after_payout": "rule: after a large dividend", "hk_dividend": "rule: Hong Kong, before a dividend", "fund_rights": "rule: fund selling new shares to its holders"}
RULES = ("doubled", "halted", "new_shares", "insiders", "hk_unlock", "special_dividend", "after_payout", "hk_dividend", "fund_rights")


def _who(t: Thesis | None) -> str:
    src = ((t.meta or {}) if t else {}).get("source", "opus")
    return WHO.get(src, "Opus" if src == "opus" else src)


def rule_record() -> str:
    """Every rule that trades without a model, judged after 30 closed trades (knowledge/tuning_log.md)."""
    with session() as db:
        rows = db.execute(select(Proposal, Thesis).join(Thesis, Thesis.id == Proposal.thesis_id).where(Proposal.role == "main")).all()
        out = []
        for k in RULES:
            mine = [p for p, t in rows if (t.meta or {}).get("source") == k and p.state in ("filled", "closed")]      # not the orders that were cancelled
            done = [100 * p.pnl_usd / ((p.fill_price or 0) * p.qty or p.notional) for p in mine if p.state == "closed" and p.pnl_usd is not None and p.notional]
            if mine:
                out.append(f"  {WHO[k]}: {len(done)} closed of {len(mine)}" + (f", {st.mean(done):+.1f}% each" if done else "") + (" - 30 REACHED, JUDGE IT" if len(done) >= 30 else ""))
    return "Trades by fixed rules (judged after 30 each):\n" + "\n".join(out) if out else ""


def _pct(x: float | None) -> str:
    return "-" if x is None else f"{round(x * 100, 1) or 0:+.1f}%"


def _us_day(day: dt.date) -> bool:
    from .market import _holidays
    return day.weekday() < 5 and day not in _holidays(day.year)


def _spy_change(since: str) -> float | None:
    """The US market since the close of that day, with what it paid out: our account is counted with its dividends too."""
    try:
        day, now = ledger.last_close("SPY")
        move = (now + ledger.paid_out("SPY", since, day)) / ledger.close_on("SPY", since) - 1
        return None if ledger.stale("SPY") else move
    except Exception:
        return None


def build(hours: int = 24) -> str:
    since = utcnow() - dt.timedelta(hours=hours)
    today = ledger._today()
    lines = [f"DAILY REVIEW {today}"]

    # account
    try:
        br = get_broker()
        a = br.account()
        eq, last = float(a["equity"]), float(a["last_equity"])
        from .config import get_settings
        start = get_settings().sim_starting_cash
        lines.append(f"Paper account ${eq:,.0f}  day {_pct(eq / last - 1)}  since start {_pct(eq / start - 1)}"
                     f"  | SPY day {_pct(_spy_change((dt.date.today() - dt.timedelta(days=1)).isoformat()))}")
        pos = br.positions()
        if pos:
            lines.append("Open positions:")
            for p in pos:
                q, avg, cur = float(p["qty"]), float(p["avg_entry_price"]), float(p["current_price"])
                lines.append(f"  {p['symbol']} {'long' if q > 0 else 'short'} {abs(q):g} @ {avg:.2f} -> {cur:.2f} "
                             f"({_pct((cur / avg - 1) * (1 if q > 0 else -1))}, ${float(p['unrealized_pl']) + p.get('paid', 0.0):+,.0f})"
                             + (" market hedge" if p["symbol"] == hedge.symbol() else ""))
        else:
            lines.append("No open positions.")
    except Exception as e:
        lines.append(f"(account unavailable: {e})")

    # last 24h activity
    with session() as db:
        items = db.scalar(select(func.count()).select_from(Item).where(Item.observed_at >= since)) or 0
        leads = db.scalar(select(func.count()).select_from(Lead).where(Lead.created_at >= since, Lead.signal_kind != "evaluated")) or 0
        shortlisted = db.scalar(select(func.count()).select_from(Lead).where(Lead.created_at >= since, Lead.signal_kind == "evaluated")) or 0
        missions = db.scalar(select(func.count()).select_from(Mission).where(Mission.finished_at >= since, Mission.status == "done", Mission.kind.not_in(("lookup", "lookback")))) or 0
        theses = db.scalars(select(Thesis).where(Thesis.opened_at >= since)).all()
        opened = db.scalars(select(Proposal).where(Proposal.filled_at >= since, Proposal.role == "main")).all()
        closed = db.scalars(select(Proposal).where(Proposal.closed_at >= since, Proposal.role == "main")).all()
        lessons = db.scalars(select(Thesis).where(Thesis.closed_at >= since, Thesis.outcome.is_not(None))).all()
        th_rows = [(t.ticker, t.tier, t.direction, t.probability, t.expected_move_pct, t.driver, _who(t)) for t in theses]
        op_rows = [(p.symbol, p.side, p.fill_price, p.notional) for p in opened]
        cl_rows = [(p.symbol, p.exit_reason, p.pnl_usd) for p in closed]
        ls_rows = [(t.ticker, (t.outcome or {}).get("lesson_for_security", "")) for t in lessons]
    lines.append(f"\nPipeline (24h): {items} items read, {leads} Haiku flags, {missions} explorer dossiers, "
                 f"{shortlisted} shortlisted by Sonnet, {len(th_rows)} new theses")
    for tk, tier, d, p, mv, drv, who in th_rows:
        lines.append(f"  [{tier}] {tk} {d} p={p:.0%} move {mv:.0f}% ({who}): {drv[:110]}")
    for sym, side, px, notional in op_rows:
        lines.append(f"  OPENED {sym} {'long' if side == 'buy' else 'short'} @ {px:.2f} (${notional or 0:,.0f})")
    for sym, reason, pnl in cl_rows:
        lines.append(f"  CLOSED {sym} ({reason}) pnl ${pnl or 0:+,.0f}")
    for tk, lesson in ls_rows:
        if lesson:
            lines.append(f"  LESSON {tk}: {lesson[:160]}")

    # scorecard: thesis accuracy first, price outcomes second
    lines.append("\nThesis accuracy (was our reason right?):\n" + ledger.thesis_summary(today))
    from .happened import told
    if ripe := ledger.due(today):
        lines.append(f"\nThe day has come, did it happen? ({len(ripe)}, to be judged in a review session; the share price is no proof)")
        lines += [f"  {l['id']} {l['ticker']} {l['stance']}, said {l['flagged']} for {l['by']}" + (f" ({l['p_happens']:.0%})" if l.get("p_happens") else "") + f": {l['should'][:240]}{told(l)}" for l in ripe[:25]]
    trades = ledger.load("trades")
    closed_t = [t for t in trades if t["status"] == "closed" and t.get("exit")]
    if closed_t:
        rets = [ledger._ret(t, t["exit"]) for t in closed_t]
        lines.append(f"\nScorecard: {len(closed_t)} closed trades, win rate {sum(r > 0 for r in rets) / len(rets):.0%}, "
                     f"average {_pct(st.mean(rets))}, best {_pct(max(rets))}, worst {_pct(min(rets))} (all before costs)")
    preds = [p for p in ledger.load("predictions") if p["status"] == "resolved"]
    hits = [p["score"]["hit"] for p in preds if "hit" in (p["score"] or {})]
    briers = [p["score"]["brier"] for p in preds if "brier" in (p["score"] or {})]
    if preds:
        lines.append(f"Predictions: {len(preds)} resolved, hit rate {sum(hits)}/{len(hits)}"
                     + (f", mean Brier {st.mean(briers):.3f} (0.25 = coin flip)" if briers else ""))
    newly = [p for p in preds if p.get("resolved", "") >= (dt.date.today() - dt.timedelta(days=1)).isoformat()]
    for p in newly:
        lines.append(f"  resolved {p['id']} {p['subject']}: {p['question'][:80]} -> {p['outcome'] or p['actual']}")
    lines.append("Ideas over their ten sessions, by who picked them (without stops and costs: judge the rules by their trades, below):\n" + ledger.source_summary(today))
    lines.append("Rejected ideas over their ten sessions (a minus means we threw away winners):\n" + ledger.rejection_summary(today))
    lines.append(scoreboard.summary())
    from . import hunch
    if slow := hunch.line():
        lines.append(slow)
    if rec := rule_record():
        lines.append(rec)

    # spend
    lines.append(f"\nAPI: month ${sum(spend_by_key().values()):.2f}; {budget.status().splitlines()[0]}")
    return "\n".join(lines)


WHY = {"restart": "sold just as the bot restarted", "no_price": "no price for days (taken over or delisted?), closed at the last one", "time_stop": "time was up", "stop": "hit its stop", "trailing_stop": "profit locked in", "breakeven_stop": "back at the price we paid", "target": "reached its target", "thesis_killed": "the reason fell away"}


def _usd(x: float) -> str:
    return f"{'-' if x < 0 else '+'}${abs(x):,.0f}"


def _some(rows: list[str], n: int) -> str:
    return ", ".join(rows[:n]) + (f" and {len(rows) - n} more" if len(rows) > n else "")


def brief(hours: int = 24) -> str:
    """The daily message to the owner's phone: what the account did, what was bought and sold, whether our reasons were right. The long version is build()."""
    since, today, L = utcnow() - dt.timedelta(hours=hours), ledger._today(), []
    try:
        from .config import get_settings
        br = get_broker()
        a = br.account()
        eq, start = float(a["equity"]), get_settings().sim_starting_cash
        L += [f"DAILY REVIEW {today}", f"Paper account ${eq:,.0f}: {_pct(eq / float(a['last_equity']) - 1)} today, {_pct(eq / start - 1)} since the start. "
              + (f"US market {_pct(_spy_change((dt.date.today() - dt.timedelta(days=1)).isoformat()))} today." if _us_day(dt.date.today()) else "The US market was closed today.")]
        pos = [(p["symbol"], float(p["qty"]), (float(p["current_price"]) / float(p["avg_entry_price"]) - 1) * (1 if float(p["qty"]) > 0 else -1), float(p["unrealized_pl"]) + p.get("paid", 0.0))
               for p in br.positions() if p["symbol"] != hedge.symbol()]
        if pos:
            pos.sort(key=lambda x: -x[2])
            name = lambda x: f"{market.called(x[0])}{' (a bet that it falls)' if x[1] < 0 else ''} {_pct(x[2])}"
            longs = sum(x[1] > 0 for x in pos)
            guard = [float(p["unrealized_pl"]) + p.get("paid", 0.0) for p in br.positions() if p["symbol"] == hedge.symbol()]
            L.append(f"\nHolding {len(pos)} bets, {longs} that a share rises and {len(pos) - longs} that one falls: together {_usd(sum(x[3] for x in pos))}" + (f", and {_usd(guard[0])} on the bet against the whole market that protects them. " if guard else ". ")
                     + (f"Best {name(pos[0])}, worst {name(pos[-1])}." if len(pos) > 1 else name(pos[0]) + "."))
        else:
            L.append("\nHolding nothing.")
    except Exception as e:
        L = [f"DAILY REVIEW {today}", f"(account unavailable: {type(e).__name__})"]
    with session() as db:
        by = {t.id: t for t in db.scalars(select(Thesis).where(Thesis.opened_at >= utcnow() - dt.timedelta(days=90)))}
        opened = db.scalars(select(Proposal).where(Proposal.filled_at >= since, Proposal.role == "main").order_by(Proposal.notional.desc(), Proposal.id)).all()      # only six are shown: the large ones
        closed = db.scalars(select(Proposal).where(Proposal.closed_at >= since, Proposal.role == "main").order_by(Proposal.id)).all()
        waiting = db.scalars(select(Proposal).where(Proposal.state == "approved", Proposal.role == "main").order_by(Proposal.id)).all()
        items = db.scalar(select(func.count()).select_from(Item).where(Item.observed_at >= since)) or 0
        read = db.scalar(select(func.count()).select_from(Decision).where(Decision.kind == "read_twice", Decision.ts >= since)) or 0
    side = lambda p: "rises" if p.side == "buy" else "falls"
    words = lambda p: (plain.of(by.get(p.thesis_id)) or {}).get("why") or textwrap.shorten(by[p.thesis_id].driver if p.thesis_id in by else p.rationale or "", 170, placeholder=" ...")
    done = [f"  {market.called(p.symbol)}: {_usd(p.pnl_usd or 0)}, we said it {side(p)} ({WHY.get(p.exit_reason or '', p.exit_reason)})" for p in closed]
    new = [f"  {market.called(p.symbol)} {side(p)} ({_who(by.get(p.thesis_id))}): {words(p)}" for p in opened]
    wait = [f"{market.called(p.symbol)} {side(p)}" for p in waiting]
    small = sorted({market.called(p.symbol) for p in [*opened, *waiting] if borrow.paper_only(p.symbol, p.qty, p.entry_ref_price)})
    for head, rows in (("Closed", done), ("Opened", new)):
        if rows:
            L.append(f"\n{head} {len(rows)}:\n" + "\n".join(rows[:6]) + (f"\n  and {len(rows) - 6} more" if len(rows) > 6 else ""))
    if wait:
        L.append(f"\nWaiting for the next open: {_some(wait, 8)}")
    if small:
        L.append(f"Only possible on paper, a real order there would be too large for this account: {_some(small, 8)}")
    from . import page
    try:
        good = [x.removeprefix("- ").replace("**", "").replace("\\", "") for x in page._good() if x]
    except Exception:
        log.exception("daily message: is any of it good")
        good = ["Not available right now."]
    L.append("\nIs any of it good?\n" + "\n".join(f"  {x}" for x in good))
    test = [x.strip().replace("THE LIVE TEST: ", "").split(" (judge")[0] + ": " + x.split("): ", 1)[1].split(" (90%")[0] for x in scoreboard.summary().splitlines() if "THE LIVE TEST" in x]
    rules = [x.strip().removeprefix("rule: ") for x in rule_record().splitlines()[1:]]
    if test or rules:
        L.append("Tests on live data so far:\n" + "\n".join(f"  {x}" for x in [f"readers' {t}" for t in test] + rules))
    L.append(f"\nLooked at {items:,} items, read {read} ideas twice. API ${sum(spend_by_key().values()):.2f} this month.\nAsk in Chat for the full report.")
    if page.link():
        L.append(f"One short page, always fresh: {page.link()}")
    return "\n".join(L)


def note_equity() -> None:
    """The account after costs, borrowing and the hedge goes on file once a day, for the curve in the report."""
    from .config import get_settings
    from .simbroker import SimOrder
    eq = float(get_broker().account()["equity"])
    with session() as db:
        first = db.scalar(select(func.min(SimOrder.filled_at)))
    ledger.note_equity(ledger._today(), eq, ((first - dt.timedelta(days=1)).date().isoformat(), get_settings().sim_starting_cash) if first else None)


def send_daily() -> None:
    from . import telegram
    for step in (note_equity, ledger.merge_judgements, ledger.auto_resolve, ledger.settle_ideas, scoreboard.update, newspaper.follow, ledger.check, ledger.report,
                 lambda: (Path(ledger._dir()) / "DAILY.md").write_text(build())):       # the long version goes into the export for the review sessions
        try:
            step()
        except Exception:   # a price look-up must not cost the owner the daily review
            log.exception("daily review: %s failed", step.__name__)
    telegram.send(brief(), topic="Brief")
    png = Path(ledger._dir()) / "equity.png"
    if png.exists():
        telegram.send_file(png, caption="Paper equity vs SPY", topic="Brief")
