"""The eyes. Each collector pulls one free source and stores new Items with an observed_at stamp.
Sources and their tiers come from config/sources.yaml. 1=primary, 2=established reporting,
3=expert communities, 4=general social."""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import logging
import re
from typing import Any, Iterable
from urllib.parse import urlparse

import feedparser
import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .config import get_settings
from .db import Item, kv_get, kv_set, session, utcnow

log = logging.getLogger(__name__)
UA = {"User-Agent": "tradebot/0.1"}


def _ts(struct: Any) -> dt.datetime | None:
    try:
        return dt.datetime(*struct[:6]) if struct else None
    except Exception:
        return None


SEARCH_BEGINS = 12      # hours: the first answer to a search in new words holds the news of days, sixty each; what is older than this is kept, but no model reads it
OLD_DAYS = 7      # news feeds and searches bring up articles that are months or years old, a third of everything in December 2026


def store(items: Iterable[dict[str, Any]]) -> int:
    """Insert items, skipping ones already seen (unique on source+external_id). Old news is kept, but no model reads it."""
    n, old = 0, utcnow() - dt.timedelta(days=OLD_DAYS)
    for it in items:
        if it.get("published_at") and it["published_at"] < old and not it.get("triaged") and not it["source"].startswith("sec/"):
            it = it | {"triaged": True, "triage": {"reason": "old news"}}
        try:
            with session() as s:
                s.add(Item(**it))
            n += 1
        except IntegrityError:
            pass
    return n


def rss(feeds: list[dict[str, Any]]) -> int:
    from .sources import closed, safe_get
    out: list[dict[str, Any]] = []
    failed: dict[str, int] = {}
    with session() as db:
        known = set(json.loads(kv_get(db, "searches_known", "[]")))
    asked, before = set(), utcnow() - dt.timedelta(hours=SEARCH_BEGINS)
    for f in feeds:
        if closed(f["url"]):                    # no failure: it must not silence other feeds of the same site, nor fill the log
            continue
        host = urlparse(f["url"]).netloc
        if failed.get(host, 0) >= 3:            # most feeds are searches at one address: when it is down, do not ask it eighty times
            continue
        try:
            r = safe_get(f["url"], UA, seconds=20)      # feedparser's own download waits for ever for a server that does not answer
        except Exception as e:
            log.warning("feed %s failed: %s", f.get("name"), type(e).__name__)
            failed[host] = failed.get(host, 0) + 1
            continue
        parsed = feedparser.parse(io.BytesIO(r.content), response_headers=dict(r.headers))      # given plain text, it would open a file of that name
        if r.status_code >= 400 or not parsed.entries and not parsed.version:      # a refusal or a page for humans looked like a feed without news: from 7 to 26 November 2026 nobody noticed
            log.warning("feed %s is no feed: status %s", f.get("name"), r.status_code)
            failed[host] = failed.get(host, 0) + 1
            continue
        failed[host] = 0                        # three in a row: three searches that never work must not silence all those after them
        mark = hashlib.sha1(f["url"].encode()).hexdigest()[:12] if str(f.get("name")).startswith("news/") else ""
        asked |= {mark} - {""}
        for e in parsed.entries[:60]:
            at = _ts(e.get("published_parsed"))
            out.append(dict(
                source=f.get("name", "rss"), source_tier=f.get("tier", 2),
                external_id=e.get("id") or e.get("link", ""), url=e.get("link"),
                title=e.get("title"), text=(e.get("summary") or "")[:4000],
                published_at=at, meta={"feed": f["url"]},
            ) | ({"triaged": True, "triage": {"reason": "older than this search"}} if mark and mark not in known and at and at < before else {}))
    made = store(out)
    if asked - known:
        with session() as db:
            kv_set(db, "searches_known", json.dumps(sorted(known | asked)))
    return made


def reddit(subs: list[dict[str, Any]]) -> int:
    s = get_settings()
    if not s.reddit_client_id:
        return 0
    tok = httpx.post(
        "https://www.reddit.com/api/v1/access_token",
        auth=(s.reddit_client_id, s.reddit_client_secret),
        data={"grant_type": "client_credentials"}, headers={"User-Agent": s.reddit_user_agent}, timeout=30,
    ).json()["access_token"]
    h = {"Authorization": f"bearer {tok}", "User-Agent": s.reddit_user_agent}
    out = []
    with httpx.Client(headers=h, timeout=30) as c:
        for sub in subs:
            r = c.get(f"https://oauth.reddit.com/r/{sub['name']}/new", params={"limit": 50})
            for ch in r.json().get("data", {}).get("children", []):
                d = ch["data"]
                out.append(dict(
                    source=f"reddit/{sub['name']}", source_tier=sub.get("tier", 4),
                    external_id=d["id"], url="https://reddit.com" + d["permalink"],
                    title=d.get("title"), text=(d.get("selftext") or "")[:6000], author=d.get("author"),
                    published_at=dt.datetime.fromtimestamp(d["created_utc"], dt.UTC).replace(tzinfo=None),
                    meta={"score": d.get("score"), "comments": d.get("num_comments"),
                          "link": d.get("url"), "upvote_ratio": d.get("upvote_ratio")},
                ))
    return store(out)


def youtube(channels: list[dict[str, Any]]) -> int:
    """New uploads per channel with transcript. Velocity is tracked via meta.views on re-poll."""
    s = get_settings()
    if not s.youtube_api_key:
        return 0
    from youtube_transcript_api import YouTubeTranscriptApi
    out = []
    with httpx.Client(timeout=30) as c:
        for ch in channels:
            r = c.get("https://www.googleapis.com/youtube/v3/search", params=dict(
                key=s.youtube_api_key, channelId=ch["id"], part="snippet", order="date",
                maxResults=5, type="video"))
            for v in r.json().get("items", []):
                vid = v["id"]["videoId"]
                try:
                    tr = YouTubeTranscriptApi().fetch(vid)
                    text = " ".join(x.text for x in tr)[:40000]
                except Exception:
                    text = v["snippet"].get("description", "")
                out.append(dict(
                    source=f"youtube/{ch.get('name', ch['id'])}", source_tier=ch.get("tier", 3),
                    external_id=vid, url=f"https://youtu.be/{vid}", title=v["snippet"]["title"],
                    text=text, author=v["snippet"]["channelTitle"],
                    published_at=dt.datetime.fromisoformat(v["snippet"]["publishedAt"].rstrip("Z")),
                ))
    return store(out)


def alpaca_news() -> int:
    s = get_settings()
    if not s.alpaca_key_id:
        return 0
    r = httpx.get("https://data.alpaca.markets/v1beta1/news", params={"limit": 50},
                  headers={"APCA-API-KEY-ID": s.alpaca_key_id, "APCA-API-SECRET-KEY": s.alpaca_secret_key},
                  timeout=30)
    out = [dict(
        source="alpaca/benzinga", source_tier=2, external_id=str(n["id"]), url=n.get("url"),
        title=n.get("headline"), text=(n.get("summary") or "")[:4000], author=n.get("author"),
        published_at=dt.datetime.fromisoformat(n["created_at"].rstrip("Z")),
        meta={"symbols": n.get("symbols", [])},
    ) for n in r.json().get("news", [])]
    return store(out)


_letters_at: list[dt.datetime] = []


def fda_letters() -> int:
    """The refusal letters of the FDA, in its own words, published some days after the company told its version: Praxis fell 13% on the day (18 December 2026) on which the letter was in the list.
    Asked every half hour. The first time, everything older than ten days is only remembered."""
    if _letters_at and utcnow() - _letters_at[-1] < dt.timedelta(minutes=29):
        return 0
    from .sources import safe_get
    _letters_at[:] = [utcnow()]
    r = safe_get("https://api.fda.gov/transparency/crl.json?sort=letter_date:desc&limit=60", UA, seconds=40)
    r.raise_for_status()
    with session() as s:
        first = not s.scalar(select(Item.id).where(Item.source == "fda/letters").limit(1))
    out = []
    for x in r.json()["results"]:
        text, name = re.sub(r"\s+", " ", x.get("text") or ""), str(x.get("file_name") or "")
        try:
            day = dt.datetime.strptime(x.get("letter_date") or "", "%m/%d/%Y")
        except ValueError:
            continue
        if x.get("approval_status") != "Unapproved" or len(text) < 500 or not name.lower().endswith(".pdf"):    # approved since, or the text is not out yet
            continue
        cut = re.search(r"recommendations to address these issues[. ]*|(?=we cannot grant)|(?=deficiencies)", text)
        why = text[cut.end() if cut else 0:].strip()
        old = utcnow() - day > dt.timedelta(days=10 if first else 120)
        out.append(dict(source="fda/letters", source_tier=1, external_id=name[:500], url=f"https://open.fda.gov/crltable/#{name}", published_at=utcnow(),
                        title=f"The FDA publishes its refusal letter to {x.get('company_name')} ({', '.join(x.get('application_number') or [])}, letter of {day:%-d %B %Y}): {why[:160]}",
                        text=f"What the regulator itself wrote. Compare it with what the company said when it announced the refusal: is anything worse, and does it name a new trial, a factory or a time?\n\n{why[:3700]}",
                        author="FDA", meta={"letter": f"{day:%Y-%m-%d}"}, **({"triaged": True, "triage": {"reason": "old news"}} if old else {})))
    return store(out)


def roblox_games(universe_ids: list[int]) -> int:
    """Concurrent players per game. One item per poll, so velocity is a time series in the DB."""
    from .sources import closed
    if not universe_ids or closed("https://games.roblox.com/v1/games"):
        return 0
    r = httpx.get("https://games.roblox.com/v1/games",
                  params={"universeIds": ",".join(map(str, universe_ids))}, timeout=30)
    now = dt.datetime.now(dt.UTC).replace(tzinfo=None)
    out = [dict(
        source="roblox/games", source_tier=1,
        external_id=f"{g['id']}:{now:%Y%m%d%H%M}", title=g["name"],
        text=f"{g['name']}: {g.get('playing', 0)} playing, {g.get('visits', 0)} visits",
        published_at=now, meta={"universe_id": g["id"], "playing": g.get("playing"),
                                "visits": g.get("visits"), "kind": "metric"},
    ) for g in r.json().get("data", [])]
    return store(out)


_asked_in: dict[str, str] = {}


def _once_an_hour(what: str, url: str) -> bool:
    """One line an hour is kept of these counts, and until 29 December 2026 they were asked for six times an hour, up to forty pages each time."""
    from .sources import closed
    hour = f"{utcnow():%Y%m%d%H}"
    if closed(url) or _asked_in.get(what) == hour:
        return False
    _asked_in[what] = hour
    return True


def roblox_charts(pages: int = 20) -> int:
    """Roblox explore charts: 'top-earning' (ranked by Robux spent in the last 7 days) and 'top-playing-now'.
    One snapshot item per chart per hour, so spend concentration and new-game share become time series."""
    if not _once_an_hour("roblox_charts", "https://apis.roblox.com/explore-api/"):
        return 0
    now = dt.datetime.now(dt.UTC).replace(tzinfo=None)
    out = []
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, timeout=30) as c:
        for sort_id in ("top-earning", "top-playing-now"):
            games, tok = [], ""
            for _ in range(pages):
                params = {"sessionId": "tradebot", "sortId": sort_id, "device": "all", "country": "all"}
                if tok:
                    params["pageToken"] = tok
                r = c.get("https://apis.roblox.com/explore-api/v1/get-sort-content", params=params).json()
                games += [{"id": g["universeId"], "name": g["name"], "ccu": g.get("playerCount")} for g in r.get("games", [])]
                tok = r.get("nextPageToken") or ""
                if not tok:
                    break
            top = ", ".join(f"{i + 1}. {g['name']} ({g['ccu']})" for i, g in enumerate(games[:10]))
            out.append(dict(source=f"roblox/{sort_id}", source_tier=1, external_id=f"{sort_id}:{now:%Y%m%d%H}",
                            title=f"Roblox {sort_id} snapshot", text=top, published_at=now, triaged=True,
                            meta={"kind": "metric", "games": games[:500]}))
    return store(out)


def steam_players(apps: list[dict[str, Any]]) -> int:
    """Live concurrent players per Steam game, one item per poll, so retention is a time series.
    Free, no key. Pair each game with the listed company that earns from it."""
    if not _once_an_hour("steam", "https://api.steampowered.com/"):
        return 0
    now = dt.datetime.now(dt.UTC).replace(tzinfo=None)
    out = []
    with httpx.Client(timeout=20) as c:
        for a in apps:
            r = c.get("https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/",
                      params={"appid": a["appid"]})
            n = r.json().get("response", {}).get("player_count")
            if n is None:
                continue
            out.append(dict(
                source="steam/players", source_tier=1, external_id=f"{a['appid']}:{now:%Y%m%d%H}",
                title=a["name"], text=f"{a['name']} ({a.get('ticker', '')}): {n} playing on Steam",
                published_at=now, triaged=True,  # metrics feed the trackers, not triage
                meta={"appid": a["appid"], "players": n, "ticker": a.get("ticker"), "kind": "metric"},
            ))
    return store(out)


def run_all() -> dict[str, int]:
    """Read every active source in the registry. One broken source never stops the rest."""
    from . import sources as reg
    reg.seed_from_config()
    by: dict[str, list] = {}
    for s in reg.list_active():
        by.setdefault(s.kind, []).append(s)
    jobs = {
        "rss": lambda: rss([{"name": s.name, "url": s.key, "tier": s.tier} for s in by.get("rss", [])]),
        "news_query": lambda: rss([{"name": f"news/{s.name[:40]}", "url": reg.news_query_url(s.key), "tier": s.tier}
                                   for s in by.get("news_query", [])]),
        "reddit": lambda: reddit([{"name": s.key, "tier": s.tier} for s in by.get("subreddit", [])]),
        "youtube": lambda: youtube([{"id": s.key, "name": s.name, "tier": s.tier} for s in by.get("youtube_channel", [])]),
        "alpaca_news": alpaca_news,
        "fda_letters": fda_letters,
        "roblox": lambda: roblox_games([int(s.key) for s in by.get("roblox_game", [])]),
        "roblox_charts": roblox_charts,
        "steam": lambda: steam_players([{"appid": int(s.key), "name": s.name, "ticker": s.ticker} for s in by.get("steam_app", [])]),
        "web_pages": lambda: store([x for s in by.get("web_page", []) if (x := _safe_page(s))]),
    }
    counts = {}
    for name, fn in jobs.items():
        try:
            counts[name] = fn()
        except Exception as e:
            log.warning("collector %s failed: %s", name, e)
            counts[name] = -1
            _asked_in.pop(name, None)           # that hour has no count yet: again in ten minutes, as before
    return counts


_FAILED: dict[int, tuple[int, dt.datetime]] = {}


def _safe_page(s):
    """A page that failed three times in a row is asked again only every six hours: some sites refuse programs, and three such pages were asked 144 times a day each."""
    from .sources import closed, fetch_web_page
    if closed(s.key):
        return None
    n, at = _FAILED.get(s.id, (0, utcnow()))
    if n >= 3 and utcnow() - at < dt.timedelta(hours=6):
        return None
    try:
        item = fetch_web_page(s)
        _FAILED.pop(s.id, None)
        return item
    except Exception as e:
        _FAILED[s.id] = (n + 1, utcnow())
        log.warning("web page %s failed: %s", s.key, e)
        return None
