"""Scheduler: runs every loop on its interval. One process, restarts itself via Docker."""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import logging
import sqlite3
import time
from pathlib import Path

import httpx
from apscheduler.schedulers.blocking import BlockingScheduler

from . import brain, cards, collectors, digest, earnings, evaluate, execution, explore, hedge, inbox, ledger, reflection, review, telegram
from .broker import get_broker
from .config import get_settings
from .db import init_db, kv_get, session, utcnow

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


def research_cycle() -> None:
    brain.followup_diligence()
    brain.recheck_watch()
    for tid in brain.research_top(2):
        execution.propose(tid)
    telegram.announce_new_theses()
    telegram.announce_new_proposals()


def readers_cycle(with_cards: bool = True) -> None:
    from . import readers
    for tid in readers.run():
        execution.propose(tid)
    try:
        if with_cards:
            cards.read()                    # after the tested readers, with what is left of their money; rules_cycle makes the orders
    except Exception:
        log.exception("the cards were not read")
    telegram.announce_new_theses()
    telegram.announce_new_proposals()


def readers_again() -> None:
    """One of the four runs fell into an outage of the AI service: once more every quarter of an hour, for an hour and a half at most."""
    from . import readers
    lost = cards.refused()
    if readers.refused():
        readers_cycle(with_cards=lost)      # cards that were read are not lost: a second dozen now would take the places of the evening's
    elif lost:
        cards.read()


def rules_cycle() -> None:
    """The trades that need no model: new-share filings, stocks halted for moving too fast, insiders who pay up, special dividends, shares that have just lost a large dividend, funds that sell new shares to their holders, Hong Kong shares whose first year ends or that are about to pay a large dividend; doubled stocks are only watched."""
    from . import fundrights, hkdividends, hkunlock, insiders, newshares, payouts, recorder, scan, specials
    recorder.catch_up()
    # In a pause too: they keep the bans on buying that price triggers and waiting orders are held against, and drop a short whose reason is gone. What they find then gets no order (execution._propose).
    for rule in (newshares.run, scan.run, insiders.run, specials.run, payouts.run, hkunlock.run, hkdividends.run, fundrights.run):
        try:
            rule()
        except Exception:
            log.exception("rule %s failed", rule.__module__)
    execution.retry_orders()
    telegram.announce_new_theses()
    telegram.announce_new_proposals()


def fast_cycle() -> None:
    for tid in brain.fast_lane():
        execution.propose(tid)
    telegram.announce_new_theses()
    telegram.announce_new_proposals()


def inbox_cycle() -> None:
    for tid in inbox.import_inbox():
        execution.propose(tid)
    telegram.announce_new_theses()
    telegram.announce_new_proposals()


def trade_cycle() -> None:
    from . import health
    health.stops.setdefault("ok", utcnow())
    br = get_broker()
    if hasattr(br, "adjust_splits"):
        br.adjust_splits()          # before anything looks at prices
    # Exits first: what leaves at the open makes room for what comes in at the open.
    for step in (execution.sync_fills, getattr(br, "adjust_dividends", None), execution.manage_exits, execution.execute_approved, execution.sync_fills, hedge.rebalance,
                 getattr(br, "charge_borrowing", None), getattr(br, "book_dividends", None)):
        try:                            # a stop must not wait because a new order failed
            if step:
                step()
            if step is execution.manage_exits:
                health.stops["ok"] = utcnow()
        except Exception:
            log.exception("trading step %s failed", step.__name__)


def heartbeat() -> None:
    from . import health
    url = get_settings().heartbeat_url
    if url and not health.stops_late():         # a sign of life while no stop is looked at would be a lie
        httpx.get(url, timeout=10)


def mind_the_clock(every: float = 30) -> None:
    """The scheduler waits for a time of day: with the clock set back an hour no job runs for that hour, the stops neither. Docker starts us again at once."""
    import os
    import time
    was = time.time() - time.monotonic()
    while True:
        time.sleep(every)
        now = time.time() - time.monotonic()
        if was - now > 120:
            log.error("the clock went back by %.0f seconds: starting again", was - now)
            os._exit(1)
        was = now


def _db_file() -> Path | None:
    """None for a database that is no file. Read as SQLAlchemy reads it: with "?timeout=30" behind the name the file was "gone" at every start."""
    from sqlalchemy.engine import make_url
    url = make_url(get_settings().database_url)
    name = url.database if url.get_backend_name() == "sqlite" else None
    return Path(name) if name and name != ":memory:" and not name.startswith("file:") else None


def only_one(folder: Path):
    """A second copy on the same data waits here until the first is gone: two would sell the same holding twice and be paid twice.
    The lock is the kernel's: it ends with the process, however that ends. Keep what this returns."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        held = open(folder / "bot.lock", "a")
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log.error("another copy of the bot is running on %s: waiting until it has stopped", folder)
            fcntl.flock(held, fcntl.LOCK_EX)
        return held
    except OSError as e:                        # a full disk, somebody else's file, a drive that knows no locks: a second copy is rare, a bot that does not start watches no stop
        log.error("no lock in %s (%s): starting without it", folder, e)


def database_trouble(path: Path) -> str | None:
    """Why the bot must not start: a database that was there and is not, or cannot be read. Without this it starts a new account with the
    starting cash and says nothing, and the nightly copy writes the empty one over the old ones."""
    had = (path.parent / "desk_exists").exists() or any(f.stat().st_size > 4096 for f in path.parent.glob("backup-*.db"))      # one page is the nightly copy of nothing, made on a server where the bot has never run
    if not path.exists() or not path.stat().st_size:
        return f"the database {path} is gone" if had else None
    try:
        with contextlib.closing(sqlite3.connect(path, timeout=30)) as c:
            tables = c.execute("SELECT count(*) FROM sqlite_master WHERE name = 'kv'").fetchone()[0]
    except sqlite3.OperationalError:
        return None                             # locked, or the disk is full: nothing is known about the file
    except sqlite3.DatabaseError as e:
        return f"the database {path} is damaged: {e}"
    return f"the database {path} has no tables" if had and not tables else None


def wait_for_database(path: Path, every: float = 60) -> None:
    """Nothing here may open the database through the bot: that would make a new one."""
    told = False
    while why := database_trouble(path):
        log.error("not starting: %s", why)
        if not told:
            try:
                told = (telegram._api("sendMessage", chat_id=get_settings().telegram_chat_id, text=(
                    f"NOT STARTED: {why}. No stops are watched. Before 03:15 server time, copy data/backup-*.db elsewhere. Then put one in its "
                    f"place (and remove the -wal and -shm files). For a new account instead, delete {path.parent}/desk_exists and the backups.")) or {}).get("ok", False)       # a refusal is an answer too
            except Exception as e:
                log.warning("Telegram cannot be reached: %s", type(e).__name__)
        time.sleep(every)


def run() -> None:
    import threading
    threading.Thread(target=mind_the_clock, daemon=True, name="clock").start()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)        # it logs every address, and Telegram's contains the bot's key
    s = get_settings()
    path = _db_file()
    if path:
        lock = only_one(path.parent)            # noqa: F841  held as long as this process lives
        wait_for_database(path)
    init_db()
    if path and path.exists():                  # the tests start without one: the mark alone would stop every later start in that folder
        with contextlib.suppress(OSError):      # the mark can wait, the stops cannot
            (path.parent / "desk_exists").touch()
    telegram.start_listener()       # first of all: whatever else goes wrong below, the owner can still reach the bot
    # Default grace is one second: with every worker busy, a readers run or the daily export would silently not happen.
    # Stops have workers of their own: a model that hangs holds the others for up to an hour.
    sch = BlockingScheduler(timezone=s.timezone, job_defaults={"misfire_grace_time": 1800, "coalesce": True},
                            executors={"default": {"type": "threadpool", "max_workers": 12}, "trading": {"type": "threadpool", "max_workers": 2}})
    from zoneinfo import ZoneInfo
    now = dt.datetime.now(ZoneInfo(s.timezone))
    sch.add_job(_safe(collectors.run_all), "interval", minutes=10, max_instances=1, next_run_time=now)
    from . import filings, notices
    sch.add_job(_safe(filings.collect), "interval", minutes=4, max_instances=1, next_run_time=now + dt.timedelta(seconds=40))
    sch.add_job(_safe(notices.collect), "interval", minutes=15, max_instances=1, next_run_time=now + dt.timedelta(minutes=3))
    sch.add_job(_safe(_job("triage", brain.triage_pending)), "interval", minutes=5, max_instances=1,
                next_run_time=now + dt.timedelta(minutes=2))
    sch.add_job(_safe(_job("fast", fast_cycle)), "interval", minutes=3, max_instances=1)
    sch.add_job(_safe(_job("inbox", inbox_cycle)), "interval", minutes=5, max_instances=1, next_run_time=now + dt.timedelta(minutes=1))
    sch.add_job(_safe(_job("research", research_cycle)), "interval", minutes=30, max_instances=1, next_run_time=now + dt.timedelta(minutes=8))
    sch.add_job(_safe(trade_cycle), "interval", minutes=1, max_instances=1, executor="trading")
    sch.add_job(_safe(rules_cycle), "interval", minutes=10, max_instances=1, next_run_time=now + dt.timedelta(minutes=6))
    from . import armed
    sch.add_job(_safe(armed.check), "interval", minutes=3, max_instances=1)
    sch.add_job(_safe(heartbeat), "interval", minutes=5, executor="trading")
    from . import health
    sch.add_job(_safe(health.check), "interval", minutes=30, max_instances=1, next_run_time=now + dt.timedelta(minutes=20))
    sch.add_job(_safe(_job("reviews", reflection.post_mortems)), "cron", hour=7, minute=0)
    # Before New York opens, summer and winter: a bet is made on the morning of its last opening. By the owner's clock six in the morning was 19:00 or 20:00 UTC, and no bet would ever have been made
    # (found 29 December 2026, before the first report). The second run is for what failed in the first.
    sch.add_job(_safe(_job("earnings", earnings.run_protocol)), "cron", hour="6,12", minute=0, timezone="UTC", max_instances=1)
    sch.add_job(_safe(_job("earnings", earnings.run_protocol)), "date", run_date=now + dt.timedelta(minutes=5))
    # Collated to-do list for the Ultra-plan research sessions: before the evening scan, pre-open, mid-session, morning
    sch.add_job(_safe(_job("digest", digest.run)), "cron", hour="3,6,12,19,22", minute=30)
    # Exploration swarm: Sonnet picks angles hourly, Haiku explorers run continuously within the daily allowance
    _safe(explore.recover)()
    _safe(brain.recover)()
    _safe(execution.recover)()
    sch.add_job(_safe(_job("direct", explore.direct)), "interval", minutes=60, max_instances=1,
                next_run_time=now + dt.timedelta(minutes=4))
    from . import diary, hunch, lookback, newspaper
    sch.add_job(_safe(_job("explore", lookback.run)), "interval", minutes=15, max_instances=1, next_run_time=now + dt.timedelta(minutes=6))   # why did yesterday's biggest movers move, and who could have known?
    sch.add_job(_safe(_job("explore", diary.run)), "interval", minutes=15, max_instances=1, next_run_time=now + dt.timedelta(minutes=5))      # decisions that have their day today
    sch.add_job(_safe(_job("explore", newspaper.run)), "interval", minutes=15, max_instances=1, next_run_time=now + dt.timedelta(minutes=9))      # once a day: the whole day's news in one head
    sch.add_job(_safe(_job("explore", hunch.run)), "interval", minutes=15, max_instances=1, next_run_time=now + dt.timedelta(minutes=12))      # once a day: the slow bets
    sch.add_job(_safe(_job("explore", explore.dispatch)), "interval", minutes=1, max_instances=1)
    sch.add_job(_safe(_job("explore", cards.advance)), "interval", minutes=3, max_instances=1)          # what they find: boxes filled, empty ones sent back
    # Sonnet shortlists for Opus every hour, after the explorers have had time to file
    sch.add_job(_safe(_job("evaluate", evaluate.run)), "interval", minutes=30, max_instances=1,
                next_run_time=now + dt.timedelta(minutes=25))
    # Two independent reads of the day's best new ideas: before Europe opens, before the US open, midday and after the close
    from . import readers
    for hh, mm in readers.RUNS:
        sch.add_job(_safe(_job("evaluate", readers_cycle)), "cron", hour=hh, minute=mm, timezone="America/New_York", max_instances=1)
    sch.add_job(_safe(_job("evaluate", readers_again)), "cron", minute="2,17,32,47", max_instances=1)          # never in the minute of a run
    # Daily performance review after the US close (08:20 Sydney covers both daylight-saving settings)
    _safe(ledger.seed)()
    sch.add_job(_safe(review.send_daily), "cron", hour=8, minute=20)
    def readers_after_start() -> None:
        if readers.overdue():               # an update or a crash fell into one of the four runs
            readers_cycle()
    sch.add_job(_safe(_job("evaluate", readers_after_start)), "date", run_date=now + dt.timedelta(minutes=4))
    def daily_export() -> None:
        from . import feed
        if get_settings().github_feed_token:
            feed.export()
    sch.add_job(_safe(daily_export), "cron", hour=9, minute=17)          # after the scan of the US close (16:40 New York is 08:40 here in summer)
    from . import feed as _feed
    # Catches up after a start (12 days per run), then sends one finished day a day
    sch.add_job(_safe(_feed.export_raw), "interval", minutes=10, max_instances=1, next_run_time=now + dt.timedelta(minutes=3))
    sch.add_job(_safe(_feed.export_borrow), "interval", minutes=30, max_instances=1, next_run_time=now + dt.timedelta(minutes=5))
    logging.getLogger("tradebot").addHandler(_feed.TALLY)
    logging.getLogger("apscheduler").addHandler(_feed.TALLY)
    sch.add_job(_safe(_feed.export_status), "interval", minutes=30, max_instances=1, next_run_time=now + dt.timedelta(minutes=2))
    from . import happened, outsider, page, plain
    sch.add_job(_safe(_job("evaluate", plain.fill)), "interval", minutes=15, max_instances=1, next_run_time=now + dt.timedelta(minutes=4))         # everyday words for each new trade, for the page and the daily message. Not "reviews": that group is switched off
    sch.add_job(_safe(_job("evaluate", outsider.run)), "interval", minutes=60, max_instances=1, next_run_time=now + dt.timedelta(minutes=7))      # what would somebody expect who never saw our idea?
    sch.add_job(_safe(_job("evaluate", happened.run)), "interval", minutes=60, max_instances=1, next_run_time=now + dt.timedelta(minutes=9))      # the day of a promise has passed: did it happen?
    sch.add_job(_safe(page.export), "interval", minutes=30, max_instances=1, next_run_time=now + dt.timedelta(minutes=5))
    sch.add_job(_safe(ledger.auto_resolve), "cron", hour="*/6", minute=5)
    sch.add_job(_safe(_job("reviews", reflection.weekly_review)), "cron", day_of_week="sat", hour=9)
    from .broker import broker_label

    def hello() -> None:            # Telegram may be down just now; the stops must start all the same
        telegram.send_later(f"Tradebot started. Broker: {broker_label()}. AI jobs: {s.enabled_jobs}.\n"
                      f"Models: triage {s.triage_model}, explore {s.explorer_model}, evaluate {s.evaluator_model}, "
                      f"research {s.research_model}, judge {s.judge_model}.\nPaper autotrade: {s.paper_autotrade and s.broker == 'sim'}")
    _safe(hello)()
    def startup_selftest() -> None:
        from . import selftest
        out = selftest.after_start()
        if out:
            telegram.send(out, topic="Alerts")
    sch.add_job(_safe(startup_selftest), "date", run_date=now + dt.timedelta(minutes=1))
    sch.start()
