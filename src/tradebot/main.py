"""Scheduler: runs every loop on its interval. One process, restarts itself via Docker."""
from __future__ import annotations

import datetime as dt
import logging

import httpx
from apscheduler.schedulers.blocking import BlockingScheduler

from . import brain, collectors, digest, earnings, evaluate, execution, explore, hedge, inbox, ledger, reflection, review, telegram
from .broker import get_broker
from .config import get_settings
from .db import init_db, kv_get, rules_todo, session

log = logging.getLogger("tradebot")


def _paused() -> bool:
    with session() as db:
        return kv_get(db, "research_paused", "0") == "1"


def _job(name: str, fn):
    """Jobs that spend Claude tokens: run only if listed in ENABLED_JOBS and /pause is off.
    Chat, collectors and trading are not gated."""
    def run():
        if _paused() or not get_settings().job_on(name):
            return
        fn()
    run.__name__ = getattr(fn, "__name__", "job")
    return run


def _safe(fn):
    def run():
        try:
            fn()
        except Exception:
            log.exception("job %s failed", fn.__name__)
    run.__name__ = getattr(fn, "__name__", "job")
    run.__qualname__ = run.__name__
    return run


def _propose(tid: int) -> None:
    try:
        execution.propose_for_thesis(tid)
    except Exception:                               # no prices, for example: tried again with the rules, within ten minutes
        log.exception("proposal failed for thesis %s", tid)
        with session() as db:
            rules_todo(db, {tid: 1})


def research_cycle() -> None:
    s = get_settings()
    brain.followup_diligence()
    brain.recheck_watch()
    for tid in brain.research_top(2):
        _propose(tid)
    telegram.announce_new_theses()
    telegram.announce_new_proposals()


def readers_cycle() -> None:
    from . import readers
    for tid in readers.run():
        _propose(tid)
    telegram.announce_new_theses()
    telegram.announce_new_proposals()


def rules_cycle() -> None:
    """The trades that need no model: new-share filings, stocks that doubled or were halted, and insiders who pay up."""
    from . import insiders, newshares, scan
    for rule in (newshares.run, scan.run, insiders.run):
        try:
            rule()
        except Exception:
            log.exception("rule %s failed", rule.__module__)
    with session() as db:
        todo = rules_todo(db)
    for tid, tries in todo.items():
        try:
            execution.propose_for_thesis(int(tid))
            left = None
        except Exception:                           # prices did not come: twice more on the next passes, the order is for the next open anyway
            log.exception("proposal failed for thesis %s", tid)
            left = tries + 1 if tries < 2 else None
        with session() as db:
            rules_todo(db, {tid: left})
    telegram.announce_new_theses()
    telegram.announce_new_proposals()


def fast_cycle() -> None:
    s = get_settings()
    for tid in brain.fast_lane():
        _propose(tid)
    telegram.announce_new_theses()
    telegram.announce_new_proposals()


def inbox_cycle() -> None:
    s = get_settings()
    for tid in inbox.import_inbox():
        _propose(tid)
    telegram.announce_new_theses()
    telegram.announce_new_proposals()


def trade_cycle() -> None:
    br = get_broker()
    if hasattr(br, "adjust_splits"):
        br.adjust_splits()          # before anything looks at prices
    for step in (execution.execute_approved, execution.sync_fills, execution.manage_exits, hedge.rebalance, getattr(br, "charge_borrowing", None)):
        try:                            # a stop must not wait because a new order failed
            if step:
                step()
        except Exception:
            log.exception("trading step %s failed", step.__name__)


def heartbeat() -> None:
    url = get_settings().heartbeat_url
    if url:
        httpx.get(url, timeout=10)


def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    s = get_settings()
    init_db()
    # Default grace is one second: with every worker busy, a readers run or the daily export would silently not happen.
    sch = BlockingScheduler(timezone=s.timezone, job_defaults={"misfire_grace_time": 1800, "coalesce": True})
    from zoneinfo import ZoneInfo
    now = dt.datetime.now(ZoneInfo(s.timezone))
    sch.add_job(_safe(collectors.run_all), "interval", minutes=10, max_instances=1, next_run_time=now)
    from . import filings
    sch.add_job(_safe(filings.collect), "interval", minutes=4, max_instances=1, next_run_time=now + dt.timedelta(seconds=40))
    sch.add_job(_safe(_job("triage", brain.triage_pending)), "interval", minutes=5, max_instances=1,
                next_run_time=now + dt.timedelta(minutes=2))
    sch.add_job(_safe(_job("fast", fast_cycle)), "interval", minutes=3, max_instances=1)
    sch.add_job(_safe(_job("inbox", inbox_cycle)), "interval", minutes=5, max_instances=1, next_run_time=now + dt.timedelta(minutes=1))
    sch.add_job(_safe(_job("research", research_cycle)), "interval", minutes=30, max_instances=1)
    sch.add_job(_safe(trade_cycle), "interval", minutes=1, max_instances=1)
    sch.add_job(_safe(rules_cycle), "interval", minutes=10, max_instances=1, next_run_time=now + dt.timedelta(minutes=6))
    from . import armed
    sch.add_job(_safe(armed.check), "interval", minutes=3, max_instances=1)
    sch.add_job(_safe(heartbeat), "interval", minutes=5)
    sch.add_job(_safe(_job("reviews", reflection.post_mortems)), "cron", hour=7, minute=0)
    sch.add_job(_safe(_job("earnings", earnings.run_protocol)), "cron", hour=6, minute=0)
    sch.add_job(_safe(_job("earnings", earnings.run_protocol)), "date", run_date=now + dt.timedelta(minutes=5))
    # Collated to-do list for the Ultra-plan research sessions: before the evening scan, pre-open, mid-session, morning
    sch.add_job(_safe(_job("digest", digest.run)), "cron", hour="3,6,12,19,22", minute=30)
    # Exploration swarm: Sonnet picks angles hourly, Haiku explorers run continuously within the daily allowance
    explore.recover()
    sch.add_job(_safe(_job("direct", explore.direct)), "interval", minutes=60, max_instances=1,
                next_run_time=now + dt.timedelta(minutes=4))
    sch.add_job(_safe(_job("explore", explore.dispatch)), "interval", minutes=1, max_instances=1)
    # Sonnet shortlists for Opus every hour, after the explorers have had time to file
    sch.add_job(_safe(_job("evaluate", evaluate.run)), "interval", minutes=30, max_instances=1,
                next_run_time=now + dt.timedelta(minutes=25))
    # Two independent reads of the day's best new ideas: before Europe opens, before the US open, midday and after the close
    for hh, mm in ((2, 25), (8, 40), (12, 10), (16, 50)):
        sch.add_job(_safe(_job("evaluate", readers_cycle)), "cron", hour=hh, minute=mm, timezone="America/New_York", max_instances=1)
    # Daily performance review after the US close (08:20 Sydney covers both daylight-saving settings)
    ledger.seed()
    sch.add_job(_safe(review.send_daily), "cron", hour=8, minute=20)
    def daily_export() -> None:
        from . import feed
        if get_settings().github_feed_token:
            feed.export()
    sch.add_job(_safe(daily_export), "cron", hour=9, minute=17)          # after the scan of the US close (16:40 New York is 08:40 here in summer)
    from . import feed as _feed
    # Catches up after a start (12 days per run), then sends one finished day a day
    sch.add_job(_safe(_feed.export_raw), "interval", minutes=10, max_instances=1, next_run_time=now + dt.timedelta(minutes=3))
    logging.getLogger("tradebot").addHandler(_feed.TALLY)
    logging.getLogger("apscheduler").addHandler(_feed.TALLY)
    sch.add_job(_safe(_feed.export_status), "interval", minutes=30, max_instances=1, next_run_time=now + dt.timedelta(minutes=2))
    sch.add_job(_safe(ledger.auto_resolve), "cron", hour="*/6", minute=5)
    sch.add_job(_safe(_job("reviews", reflection.weekly_review)), "cron", day_of_week="sat", hour=9)
    telegram.start_listener()
    from .broker import broker_label
    telegram.send(f"Tradebot started. Broker: {broker_label()}. AI jobs: {s.enabled_jobs}.\n"
                  f"Models: triage {s.triage_model}, explore {s.explorer_model}, evaluate {s.evaluator_model}, "
                  f"research {s.research_model}, judge {s.judge_model}.\nPaper autotrade: {s.paper_autotrade and s.broker == 'sim'}")
    def startup_selftest() -> None:
        from . import selftest
        telegram.send(selftest.run(), topic="Alerts")
    sch.add_job(_safe(startup_selftest), "date", run_date=now + dt.timedelta(minutes=1))
    sch.start()
