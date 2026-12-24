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
    out = {}
    free = disk_free_gb()
    if free < MIN_FREE_GB:
        out["disk"] = f"The server's disk is nearly full: {free} GB left. On the server: docker image prune -af"
    for name in ("risk.yaml", "strategy.yaml", "sources.yaml"):
        try:
            load_yaml(name)
        except Exception as e:
            out[name] = f"{name} cannot be read at all: {type(e).__name__}"
    for name, why in dict(config.broken_yaml).items():
        out[name] = f"{name} does not parse, so the last good copy is used: {why}"
    with session() as db:
        newest = db.scalar(select(func.max(Item.observed_at)))
        late = kv_get(db, "update_differs_since")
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


def check() -> dict[str, str]:
    found, now = problems(), utcnow()
    with session() as db:
        told = json.loads(kv_get(db, "health_told", "{}"))
        kv_set(db, "health", json.dumps(found))
    again = lambda k: dt.timedelta(days=7 if k == "config" else 1)
    new = {k: v for k, v in found.items() if k not in told or now - dt.datetime.fromisoformat(told[k]) > again(k)}
    if new:
        from .telegram import send
        send("NEEDS ATTENTION\n" + "\n".join(new.values()), topic="Alerts")
    with session() as db:
        kv_set(db, "health_told", json.dumps({k: v for k, v in told.items() if now - dt.datetime.fromisoformat(v) <= again(k)} | {k: now.isoformat() for k in new}))
    return found
