"""Things that stop the desk without anybody noticing: a full disk, a config file that does not parse, updates that no longer arrive, news that no
longer comes in. Looked at every half hour; the owner hears of each at most once a day."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import shutil
from pathlib import Path

import httpx
from sqlalchemy import func

from . import config
from .config import get_settings, load_yaml
from .db import Item, kv_get, kv_set, select, session, utcnow

log = logging.getLogger(__name__)
MIN_FREE_GB = 3.0
UPDATE_LATE = dt.timedelta(minutes=90)       # the server looks for updates every ten minutes, a rebuild takes a few
NEWS_LATE = dt.timedelta(hours=3)
API_LATE, PASS_LATE, PRICE_LATE = dt.timedelta(hours=1), dt.timedelta(minutes=30), dt.timedelta(hours=2)
stops: dict[str, dt.datetime] = {}           # "ok": when main.trade_cycle last got through the stops (its first try, until then)


def stops_late() -> bool:
    return bool(stops) and utcnow() - stops["ok"] > PASS_LATE


# What must never fall silent, and after how many hours: the metrics that the bot writes down itself every hour (Roblox, Steam) kept the old check quiet for ever.
# For exchanges and the SEC only the hours of working days count; two of them, because each country has holidays of its own.
QUIET = {"news/": (6, False), "reuters-business": (30, False), "sec/": (20, True)} | {f"notices/{b}": (50, True) for b in ("JP", "KR", "TW", "HK", "AU", "NO", "NORDIC", "GB", "BR", "FR")}


HOME = {"JP": ".T", "KR": ".KS", "TW": ".TW", "HK": ".HK", "AU": ".AX", "NO": ".OL", "NORDIC": ".ST .HE", "GB": ".L", "BR": ".SA", "FR": ".PA"}


def _shut(prefix: str, year: int) -> set[dt.date]:
    """Weekdays on which nobody there files anything. At New Year 2027 Tokyo is shut for two of them side by side, and the SEC on a Friday."""
    from . import market, simbroker
    if prefix != "sec/":
        return {d for s in HOME[prefix.split("/")[1]].split() for d in simbroker.closed_days(f"X{s}")}
    october = dt.date(year, 10, 1)              # the SEC keeps two holidays more than the exchange
    return {d for y in (year - 1, year) for d in market._holidays(y)} | {october + dt.timedelta(days=(0 - october.weekday()) % 7 + 7), dt.date(year, 11, 11)}


def silent(last: dict[str, dt.datetime], now: dt.datetime) -> dict[str, str]:
    """`last`: when each source brought something last. A source that never did is none of ours: `never` lists those."""
    from . import notices
    out = {}
    for prefix, (limit, working) in QUIET.items():
        newest = max((at for s, at in last.items() if s.startswith(prefix)), default=None)
        if newest is None or prefix.startswith("notices/") and notices.barred(prefix.split("/")[1]):
            continue
        hours = int((now - newest).total_seconds() // 3600)
        if working and hours < 24 * 60:
            shut = _shut(prefix, now.year)
            hours = sum((at := newest + dt.timedelta(hours=h)).weekday() < 5 and at.date() not in shut for h in range(hours))
        if hours >= limit:
            out[f"silent {prefix}"] = f"Nothing from {prefix.rstrip('/')} since {newest:%d %b %H:%M} UTC: a holiday there, or it is broken."
    return out


def last_seen() -> dict[str, dt.datetime]:
    with session() as db:          # by the highest number, which the index knows: the latest time would mean reading every item with its text, seconds with 300,000 of them
        return dict(db.execute(select(Item.source, Item.observed_at).where(Item.id.in_(select(func.max(Item.id)).group_by(Item.source)))).all())


def never(days: int = 14) -> dict[str, str]:
    """For the status file: every active source that has brought nothing for two weeks, or never."""
    from .sources import NEEDS_KEY, closed, list_active
    last, now, out = last_seen(), utcnow(), {}
    for s in list_active():
        name = {"rss": s.name, "news_query": f"news/{s.name[:40]}", "web_page": f"web/{s.name[:50]}", "subreddit": f"reddit/{s.key}", "youtube_channel": f"youtube/{s.name or s.key}"}.get(s.kind)
        if name and now - s.created_at > dt.timedelta(days=1) and (name not in last or now - last[name] > dt.timedelta(days=days)):
            need = NEEDS_KEY.get(s.kind)
            shut = s.kind in ("rss", "web_page") and closed(s.key)
            out[name] = f"not asked any more, closed to programs: {shut}" if shut else f"{last[name]:%Y-%m-%d}" if name in last else f"never: {need} is missing" if need and not getattr(get_settings(), need) else "never"
    return out


def disk_free_gb() -> float:
    here = Path("data") if Path("data").exists() else Path(".")
    return round(shutil.disk_usage(here).free / 1e9, 1)


def _behind() -> list[str]:
    """Files whose content differs from the repository's main branch: the code this process runs, and the settings."""
    s = get_settings()
    h = {"Accept": "application/vnd.github+json"} | ({"Authorization": f"Bearer {s.github_feed_token.split()[0]}"} if s.github_feed_token else {})
    r = httpx.get(f"https://api.github.com/repos/{s.github_feed_repo}/git/trees/main", params={"recursive": "1"}, headers=h, timeout=30, follow_redirects=True)
    r.raise_for_status()
    there = {x["path"]: x["sha"] for x in r.json().get("tree", []) if x.get("type") == "blob"}
    mine = {f"src/tradebot/{f.name}": f for f in Path(__file__).parent.glob("*.py")} | {f"config/{f.name}": f for f in Path(s.config_dir).glob("*.yaml")}
    sha = lambda b: hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()
    return sorted(p for p in set(mine) | {p for p in there if p.startswith("src/tradebot/") and p.endswith(".py")}
                  if p not in mine or p not in there or sha(mine[p].read_bytes()) != there[p])


def problems() -> dict[str, str]:
    from .sources import closed_faults
    out = {}
    free = disk_free_gb()
    if free < MIN_FREE_GB:
        out["disk"] = f"The server's disk is nearly full: {free} GB left. On the server: docker image prune -af"
    for name in ("risk.yaml", "strategy.yaml", "sources.yaml"):
        try:
            load_yaml(name)
        except Exception as e:
            out[name] = f"{name} cannot be read at all: {type(e).__name__}"
    if odd := closed_faults():
        out["closed"] = f"sources.yaml, the lists of sites that do not want programs: {'; '.join(odd[:3])}. The bot may be asking there again."
    for name, why in dict(config.broken_yaml).items():
        out[name] = f"{name} does not parse, so the last good copy is used: {why}"
    with session() as db:
        late = kv_get(db, "update_differs_since")
        blind = {s: at for s, at in json.loads(kv_get(db, "sim_no_price", "{}")).items() if utcnow() - dt.datetime.fromisoformat(at) > PRICE_LATE}
    from . import llm
    from .telegram import redact
    for model, (first, last, why) in list(llm.failing.items()):
        if last - first > API_LATE and utcnow() - last < dt.timedelta(days=1):      # one that nobody asks any more says nothing
            out[f"api {model}"] = f"{model} has not answered since {first:%d %b %H:%M} UTC: {redact(why)[:200]}"
    if stops_late():
        out["stops"] = f"The stops have not been looked at since {stops['ok']:%d %b %H:%M} UTC: every trading pass fails or hangs."
    if blind:
        out["prices"] = f"No price since {min(blind.values())[:16]} UTC for {', '.join(sorted(blind))}, which we hold: no stop works there."
    last = last_seen()
    out |= silent(last, utcnow())
    newest = max(last.values(), default=None)
    if newest and utcnow() - newest > NEWS_LATE:
        out["news"] = f"No news has come in since {newest:%d %b %H:%M} UTC."
    try:
        differs = _behind()
    except Exception as e:
        log.info("could not compare with the repository: %s", type(e).__name__)
        differs = None
    if differs is not None:
        now = utcnow().isoformat(timespec="seconds")
        since = (late or now) if differs else ""
        if since != late:
            with session() as db:
                kv_set(db, "update_differs_since", since)
        if since and utcnow() - dt.datetime.fromisoformat(since) > UPDATE_LATE:
            hours = (utcnow() - dt.datetime.fromisoformat(since)).total_seconds() / 3600
            if any(p.startswith("src/") for p in differs):
                out["updates"] = f"Updates have not arrived on the server for {hours:.0f} hours ({', '.join(differs[:4])})."
            else:
                out["config"] = f"The server's copy of {', '.join(differs)} differs from the repository's. Tell Claude Code; nothing else is wrong."
    return out


_told: dict[str, str] = {}               # said, but not written down yet


def check() -> dict[str, str]:
    found, now = problems(), utcnow()
    with session() as db:
        told = json.loads(kv_get(db, "health_told", "{}")) | _told
    again = lambda k: dt.timedelta(days=7 if k == "config" or k.startswith("silent notices/") else 1)
    new = {k: v for k, v in found.items() if k not in told or now - dt.datetime.fromisoformat(told[k]) > again(k)}
    if new:
        from .telegram import send
        try:
            taken = send("NEEDS ATTENTION\n" + "\n".join(new.values()), topic="Alerts") is not False
        except Exception as e:                  # no way to Telegram: the status file must say it all the same
            log.warning("health: Telegram cannot be reached: %s", type(e).__name__)
            taken = False
        if not taken:
            new = {}                            # Telegram would not take it: again in half an hour
    _told.update({k: now.isoformat() for k in new})
    with session() as db:                       # after the message: with a full disk nothing can be written, and that is what it says
        kv_set(db, "health", json.dumps(found))
        kv_set(db, "health_told", json.dumps({k: v for k, v in told.items() if now - dt.datetime.fromisoformat(v) <= again(k)} | {k: now.isoformat() for k in new}))
    _told.clear()
    return found
