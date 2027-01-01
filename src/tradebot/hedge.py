"""One market hedge for all reader trades. The readers' tested edge is against the average stock, not against cash, and three in four
of their trades are long; without a hedge the account mostly follows the index. This keeps one index position opposite to their
net exposure. On the two 2026 news replays that halved the daily swings in one, trimmed them in the other, and cost no return
(knowledge/replay/2026-12/prereg.md). Research trades are left alone: their thesis may be about the market itself."""
from __future__ import annotations

import logging
import time

from .config import get_settings, load_yaml
from .db import Proposal, Thesis, is_halted, log_decision, select, session

log = logging.getLogger(__name__)


def _cfg() -> dict:
    # Its own symbol, so that it never nets against, or is closed with, a desk trade in SPY.
    return {"enabled": False, "symbol": "VOO", "ratio": 1.0, "min_change_pct": 3.0} | (load_yaml("risk.yaml").get("reader_hedge") or {})


def symbol() -> str:
    return _cfg()["symbol"]


def exposure(positions: list[dict]) -> float:
    """Net market value, in dollars, of the positions opened by the Claude Code sessions, the readers and the rules that need no model. The rule for Hong Kong is left out on purpose:
    an American index says nothing about small Chinese shares over five days. So are the slow bets (hunch.py): they are meant to ride with a trend for months, and there are few of them."""
    with session() as db:
        mine = {p.symbol for p, t in db.execute(select(Proposal, Thesis).join(Thesis, Proposal.thesis_id == Thesis.id).where(
            Proposal.state == "filled", Proposal.role == "main")) if (t.meta or {}).get("source") in ("claude_code", "readers", "cards", "new_shares", "doubled", "halted", "insiders", "special_dividend", "after_payout", "fund_rights")}
    return sum(float(p["market_value"]) for p in positions if p["symbol"] in mine)


def result(positions: list[dict]) -> float:
    """What the bet against the market has made since the account began, in dollars, before the broker's fees: also the parts that were bought back, which the open position does not show."""
    from .db import kv_get
    from .simbroker import SimOrder
    with session() as db:
        start = kv_get(db, "sim_reset_at", "") or kv_get(db, "sim_reset_day", "")          # an account that was reset before 29 December 2026 knows only the day
        rows = db.execute(select(SimOrder.side, SimOrder.qty, SimOrder.filled_avg_price, SimOrder.filled_at).where(SimOrder.symbol == symbol(), SimOrder.status == "filled")).all()
    cash = sum((q if side == "sell" else -q) * px for side, q, px, at in rows if at.isoformat() >= start)
    return cash + sum(float(p["qty"]) * float(p["current_price"]) + p.get("paid", 0.0) for p in positions if p["symbol"] == symbol())


def rebalance() -> float:
    """Bring the hedge to minus the readers' net exposure. Small differences are left, so it trades a few times a week. Returns dollars traded."""
    from .broker import get_broker
    c = _cfg()
    from .simbroker import ACTING
    if get_settings().broker != "sim":
        return 0.0
    br = get_broker()
    if not br.clock(c["symbol"])["is_open"]:
        return 0.0
    with ACTING:
        positions = br.positions()
        have = next((float(p["market_value"]) for p in positions if p["symbol"] == c["symbol"]), 0.0)
        want = -exposure(positions) * c["ratio"] if c["enabled"] else 0.0
        with session() as db:
            if is_halted(db):               # the stops go on closing what it stands against: it may shrink, not grow
                want = min(max(want, min(have, 0.0)), max(have, 0.0))
        diff = want - have
        if abs(want) < 1:
            if not have:
                return 0.0
            br.close_position(c["symbol"])
        else:
            if abs(diff) < float(br.account()["equity"]) * c["min_change_pct"] / 100:
                return 0.0
            br.submit_bracket(c["symbol"], "buy" if diff > 0 else "sell", round(abs(diff) / br.last_price(c["symbol"]), 4), None, None,
                              f"hedge-{time.time_ns()}")
    with session() as db:
        log_decision(db, "hedge", c["symbol"], before=round(have), after=round(want))
    log.info("hedge moved from $%.0f to $%.0f", have, want)
    return diff
