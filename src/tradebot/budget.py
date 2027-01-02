"""Daily API allowance, split between the pipeline's stages so no stage can starve the others.
The month's budget (all key credit minus a reserve, or PIPELINE_BUDGET_USD_MONTH) is spread evenly over the days left;
each group gets a share of today's allowance. Triage, chat and alerts are never blocked here (the hard monthly cap
in llm.py still applies)."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func

from .config import get_settings
from .db import ApiUsage, select, session, utcnow

# Each group's share of the daily allowance, and the ApiUsage.purpose prefixes that count against it. A full diligence ("full_diligence_", about $5) counts
# against the day only, never against the readers' share: out of Opus's share, one in the morning would leave no research for the whole US session. brain.diligence_budget_left decides on it.
# 29 December 2026: research had 0.38 and the readers 0.20. In a month research gave 163 opinions, two trades and no skill in the direction (24 shorts +0.2% in five sessions,
# 7 longs -2.7%); the readers are the only step whose skill passed tests (1,134 old cases both wanted: +1.3%), and up to 40 finds and 40 filings a day need about $4.80.
GROUPS: dict[str, tuple[float, tuple[str, ...]]] = {
    "readers": (0.30, ("reader_",)),
    "explore": (0.24, ("explore", "dossier", "direct")),      # 0.27 until 2 January 2027
    "evaluate": (0.09, ("evaluate",)),       # 0.07 until 29 December 2026: a ranking costs 4 cents by now (2.5 in mid-December), and 32 of them a day more than a January day gives
    "research": (0.17, ("research", "thesis_", "diligence", "earnings")),      # 0.26 until 2 January 2027
    "hunch": (0.12, ("hunch",)),             # the slow bets (hunch.py), once a day, $2.20 on the first one: taken from research and the scouts, so nothing more is spent
    "review": (0.03, ("post_mortem", "weekly_review", "collate", "outsider", "check_promise")),       # nothing of it was spent in December
}


def _spent(since: dt.datetime, prefixes: tuple[str, ...] | None = None) -> float:
    from sqlalchemy import or_
    q = select(func.sum(ApiUsage.cost_usd)).where(ApiUsage.ts >= since)
    if prefixes is not None:
        q = q.where(or_(*[ApiUsage.purpose.like(f"{p}%") for p in prefixes]))
    with session() as db:
        return float(db.scalar(q) or 0)


def daily_allowance() -> float:
    s = get_settings()
    now = utcnow()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    next_month = (month_start + dt.timedelta(days=32)).replace(day=1)
    days_left = max((next_month - day_start).days, 1)
    spent_before_today = _spent(month_start) - _spent(day_start)
    return max(s.pipeline_budget - spent_before_today, 0.0) / days_left


def left(group: str | None = None) -> float:
    """Dollars left today for a group (or overall when group is None)."""
    day_start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    total = daily_allowance()
    if group is None:
        return total - _spent(day_start)
    share, purposes = GROUPS[group]
    mine, day = total * share - _spent(day_start, purposes), total - _spent(day_start)
    if group != "readers":      # they read four times a day; what triage and a full diligence spend beyond the shares must not come out of theirs
        day -= max(left("readers"), 0.0)
    return min(mine, day)


# These groups take their share in parts, so that the money is there when news comes. Until 24 December 2026 the deep dives had used all of
# theirs by 01:00 UTC and the explorers by 02:30, and nobody looked at anything until the next midnight. (hour UTC, share released from then on)
RELEASE = {
    "research": ((0, 0.35), (11, 0.75), (20, 1.0)),                                        # overnight, before the US open, after the close
    "evaluate": ((0, 0.35), (8, 0.55), (13, 0.8), (18, 1.0)),                              # in a rehearsal with a January day's money it was silent from 08:00 UTC on, the whole US session
    "explore": ((0, 0.15), (4, 0.25), (8, 0.4), (11, 0.6), (14, 0.75), (17, 0.85), (20, 1.0)),
}


def left_now(group: str) -> float:
    """What the group may spend at this hour."""
    held = 1 - [share for hour, share in RELEASE[group] if utcnow().hour >= hour][-1]
    return left(group) - daily_allowance() * GROUPS[group][0] * held


def status() -> str:
    lines = [f"Today's allowance ${daily_allowance():.2f}, left ${left():.2f}"]
    for g in GROUPS:
        lines.append(f"  {g}: ${left(g):.2f} left")
    return "\n".join(lines)
