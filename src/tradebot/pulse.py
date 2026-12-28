"""What is moving in the world right now, counted at the source and not told by a newspaper: page views, searches, charts, bets, shortages, disasters.
One tool for the explorers, `whats_moving`. Every list is free, needs no key, and is short enough to read in one go."""
from __future__ import annotations

import datetime as dt
import logging
import re
import threading
import time
from collections.abc import Callable
from typing import Any

import httpx

log = logging.getLogger(__name__)
UA = {"User-Agent": "tradebot research"}
_DULL = re.compile(r"^(Main_Page|Special:|Wikipedia:|Portal:|File:|Help:|Category:|Template:|User:|\.xxx|XXX|Pornhub|XHamster|XNXX|Deaths_in_)", re.I)


def _get(url: str, **params: Any) -> Any:
    """With an end to it: a source that drips would otherwise hold an explorer for ever."""
    from .sources import safe_get
    at = str(httpx.URL(url, params=params)) if params else url
    try:
        r = safe_get(at, UA, seconds=30)
    except httpx.TransportError:                # hung up on: once more. A name that leads into our own network is a ValueError and ends here
        time.sleep(1)
        r = safe_get(at, UA, seconds=30)
    if r.status_code == 429:                    # asked too fast: once more, slowly
        time.sleep(PAUSE)
        r = safe_get(at, UA, seconds=30)
    r.raise_for_status()
    return r


def wikipedia(where: str = "en") -> str:
    """Pages of the last finished day against the same weekday a week before, so that what is always popular drops out."""
    lang = where.lower() if re.fullmatch(r"[a-z]{2,3}", where.lower()) else "en"

    def day(d: dt.date) -> dict[str, int]:
        rows = _get(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/{lang}.wikipedia/all-access/{d:%Y/%m/%d}").json()["items"][0]["articles"]
        return {a["article"]: a["views"] for a in rows}
    today = dt.datetime.now(dt.UTC).date()
    for back in (1, 2, 3):
        try:
            now, d = day(today - dt.timedelta(days=back)), today - dt.timedelta(days=back)
            break
        except httpx.HTTPStatusError as e:
            if e.response.status_code != 404:   # 404: the day is not counted yet
                raise
    else:
        raise LookupError("no day counted")
    old = day(d - dt.timedelta(days=7))
    floor = min(old.values(), default=1)        # not among the thousand most read a week ago: fewer than this
    up = sorted(((v / max(old.get(a, floor), 1), v, a) for a, v in now.items() if not _DULL.match(a)), reverse=True)[:40]
    return f"{lang}.wikipedia, {d}, views and how many times those of a week before:\n" + "\n".join(
        f"- {a.replace('_', ' ')}: {v:,} ({'at least ' if a not in old else ''}{x:.0f}x)" for x, v, a in up)


def searches(where: str = "US") -> str:
    import feedparser
    geo = where.upper() if re.fullmatch(r"[A-Za-z]{2}", where) else "US"
    rows = feedparser.parse(_get("https://trends.google.com/trending/rss", geo=geo).text).entries
    if not rows:
        raise LookupError("an empty list")      # a page that keeps scripts out, not a country without searches
    return f"Google searches rising in {geo}:\n" + "\n".join(
        f"- {e.get('title', '')} ({e.get('ht_approx_traffic', '?')} searches): {e.get('ht_news_item_title', '')[:140]}" for e in rows[:25])


def apps(where: str = "us") -> str:
    c = where.lower() if re.fullmatch(r"[A-Za-z]{2}", where) else "us"
    out = []
    for kind in ("top-free", "top-paid"):
        rows = _get(f"https://rss.applemarketingtools.com/api/v2/{c}/apps/{kind}/50/apps.json").json()["feed"]["results"]
        out.append(f"App Store {c}, {kind}: " + "; ".join(f"{i}. {a['name']} ({a['artistName']}{', new ' + a['releaseDate'] if a.get('releaseDate', '') >= _ago(120) else ''})"
                                                          for i, a in enumerate(rows, 1)))
    return "\n".join(out)


def games(where: str = "") -> str:
    rows = _get("https://api.steampowered.com/ISteamChartsService/GetMostPlayedGames/v1/").json()["response"]["ranks"]
    jump = sorted(rows, key=lambda r: -(200 if r.get("last_week_rank", 0) <= 0 else r["last_week_rank"]) + r["rank"])[:12]
    names = {}
    for r in jump:
        try:
            names[r["appid"]] = _get("https://store.steampowered.com/api/appdetails", appids=r["appid"], filters="basic").json()[str(r["appid"])]["data"]["name"]
        except Exception:
            names[r["appid"]] = f"app {r['appid']}"
    return "Steam's hundred most played, those that climbed most in a week:\n" + "\n".join(
        f"- {names[r['appid']]} (app {r['appid']}): rank {r['rank']}, last week {r['last_week_rank'] if r.get('last_week_rank', 0) > 0 else 'not in the list'}, peak today {r['peak_in_game']:,}" for r in jump)


def bets(where: str = "") -> str:
    """Open questions only (3 to 97%), those that moved most in a day first: what is settled says nothing."""
    rows = _get("https://gamma-api.polymarket.com/markets", order="volume24hr", ascending="false", limit=300, closed="false").json()
    dull = re.compile(r"\bvs\.?\b|spread|o/u|over/under|\bwin on 20|up or down|temperature|\b(?:win|draw)\b.*\b(?:match|game|bowl|cup|league)\b", re.I)
    open_ = [(abs(m.get("oneDayPriceChange") or 0), m) for m in rows if .03 <= float(m.get("lastTradePrice") or 0) <= .97 and not dull.search(m.get("question", ""))]
    out = [f"- {m['question']} yes {float(m['lastTradePrice']):.0%} ({(m.get('oneDayPriceChange') or 0) * 100:+.0f} points in a day), ${float(m.get('volume24hr') or 0):,.0f} traded today, "
           f"ends {str(m.get('endDate'))[:10]}" for _, m in sorted(open_, key=lambda x: -x[0])[:25]]
    return "Polymarket, open questions that moved most in a day (odds are opinions: check who has a veto, a vote count or a deadline before believing them):\n" + "\n".join(out)


def shortages(where: str = "") -> str:
    out = []
    try:
        rows = _get("https://api.fda.gov/drug/shortages.json", sort="update_date:desc", limit=20).json()["results"]
        out += [f"- drug: {r.get('generic_name')} ({r.get('company_name')}), {r.get('status')}, {str(r.get('shortage_reason') or r.get('related_info') or '')[:120]}, updated {r.get('update_date')}" for r in rows]
    except Exception:
        out.append("- drug shortages: not available right now")
    try:
        rows = _get("https://api.fda.gov/food/enforcement.json", sort="report_date:desc", limit=20).json()["results"]
        out += [f"- food recall: {r.get('recalling_firm')}: {str(r.get('product_description'))[:90]}, {str(r.get('reason_for_recall'))[:110]}, {r.get('classification')}, {r.get('report_date')}" for r in rows]
    except Exception:
        out.append("- food recalls: not available right now")
    return "US regulator, newest first:\n" + "\n".join(out)


def disasters(where: str = "") -> str:
    import feedparser
    out = []
    try:
        rows = feedparser.parse(_get("https://www.gdacs.org/xml/rss.xml").content).entries
        rows.sort(key=lambda e: e.get("published_parsed") or (0,), reverse=True)
        out += [f"- {e.get('title', '')[:200]} ({e.get('published', '')[:16]})" for e in rows if "green" not in e.get("title", "").lower()][:15]
    except Exception:
        out.append("- disasters: not available right now")
    try:
        rows = _get("https://www.who.int/api/news/diseaseoutbreaknews", **{"$orderby": "PublicationDate desc", "$top": 8}).json()["value"]
        out += [f"- outbreak: {r.get('Title')} ({str(r.get('PublicationDate'))[:10]})" for r in rows]
    except Exception:
        out.append("- outbreaks: not available right now")
    return "Under way now:\n" + "\n".join(out)


def developers(where: str = "") -> str:
    out = []
    try:
        rows = _get("https://hn.algolia.com/api/v1/search", tags="front_page", hitsPerPage=30).json()["hits"]
        out += [f"- {h.get('title')} ({h.get('points')} points, {h.get('num_comments')} comments) {h.get('url') or ''}" for h in rows]
    except Exception:
        out.append("- Hacker News: not available right now")
    try:
        rows = _get("https://huggingface.co/api/trending").json()["recentlyTrending"]
        out.append("AI models and data most fetched now: " + "; ".join(f"{(r.get('repoData') or {}).get('id')} ({r.get('repoType')})" for r in rows[:15]))
    except Exception:
        out.append("- Hugging Face: not available right now")
    return "\n".join(out)


def _ago(days: int) -> str:
    return (dt.date.today() - dt.timedelta(days=days)).isoformat()


LISTS: dict[str, Callable[[str], str]] = {"wikipedia": wikipedia, "searches": searches, "apps": apps, "games": games, "bets": bets, "shortages": shortages,
                                          "disasters": disasters, "developers": developers}


PAUSE, KEEP, KEEP_BAD = 4.0, 1800, 300           # seconds
_kept: dict[tuple[str, str], tuple[float, str]] = {}        # good until, text
_locks: dict[tuple[str, str], threading.Lock] = {}
_lock = threading.Lock()


def whats_moving(what: str, where: str = "") -> str:
    """Kept for half an hour: six explorers at once would otherwise ask the same free source the same thing until it refuses."""
    if what not in LISTS:
        return f"unknown list, choose one of: {', '.join(LISTS)}"
    key = (what, where.strip().lower() or {"wikipedia": "en"}.get(what, "us"))
    with _lock:
        mine = _locks.setdefault(key, threading.Lock())
    with mine:                                  # one list that is slow keeps nobody from the others
        until, text = _kept.get(key, (0.0, ""))
        if not text or time.monotonic() > until:
            try:
                text, keep = LISTS[what](key[1]), KEEP
            except Exception as e:
                log.info("%s %s: %s", what, key[1], type(e).__name__)
                text, keep = f"{what} is not available right now ({type(e).__name__}): that says nothing about what is moving. Take another list or begin elsewhere", KEEP_BAD
            _kept[key] = (time.monotonic() + keep, text)
    return text


TOOL = {"name": "whats_moving",
        "description": "What people are doing right now, counted at the source: 'wikipedia' (pages suddenly looked up; where = language such as en, de, ja, id), 'searches' (Google searches rising; where = "
                       "country such as US, ID, BR), 'apps' (App Store charts; where = country), 'games' (Steam climbers), 'bets' (prediction markets), 'shortages' (US drug shortages and food recalls), "
                       "'disasters' (disasters and outbreaks), 'developers' (what engineers pass around). A place to begin, not a finding.",
        "input_schema": {"type": "object", "properties": {"what": {"type": "string", "enum": list(LISTS)}, "where": {"type": "string"}}, "required": ["what"]}}
