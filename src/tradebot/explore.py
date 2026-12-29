"""The free half of the desk: finding things. Half of the Haiku explorers go out with no assignment at all and bring back whatever makes them say "wait, what?".
The others dig where Sonnet (the director) sends them, and Sonnet may send nobody back to a story of the last three days without a new fact. Nothing is dropped here
for being strange or for fitting no category. What an explorer brings back goes on a card, and from there on the way is the same for everything (cards.py).
Spend is paced by a daily allowance so the month's pipeline budget is used evenly, never blown in an hour."""
from __future__ import annotations

import datetime as dt
import json
import logging
import random
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field, create_model
from sqlalchemy import func

from . import cards, company, datatools, depends, lookback, notices, papers, pulse
from .config import get_settings, load_yaml
from .db import Card, Item, Lead, Mission, select, session, utcnow
from .llm import CutShort, claude

log = logging.getLogger(__name__)
UA = {"User-Agent": "Mozilla/5.0 (tradebot research)"}


# ---------- budget pacing ----------

def allowance_left() -> float:
    from . import budget
    return budget.left_now("explore")


# ---------- free tools for explorers ----------

# Google News has an edition for each of these, in its own language: the local paper where the plant stands, not the wire story a day later.
EDITIONS = {"US": "en-US", "GB": "en-GB", "AU": "en-AU", "CA": "en-CA", "IN": "en-IN", "IE": "en-IE", "NZ": "en-NZ", "ZA": "en-ZA", "NG": "en-NG", "KE": "en-KE", "SG": "en-SG", "PH": "en-PH", "PK": "en-PK", "MY": "ms-MY",
            "DE": "de", "AT": "de", "CH": "de", "FR": "fr", "BE": "nl", "NL": "nl", "IT": "it", "ES": "es", "PT": "pt-PT", "BR": "pt-BR", "MX": "es-419", "AR": "es-419", "CL": "es-419", "CO": "es-419", "PE": "es-419",
            "PL": "pl", "CZ": "cs", "SK": "sk", "HU": "hu", "RO": "ro", "BG": "bg", "GR": "el", "TR": "tr", "RS": "sr", "SE": "sv", "NO": "no", "DK": "da", "FI": "fi-FI", "UA": "uk", "RU": "ru",
            "JP": "ja", "KR": "ko", "TW": "zh-TW", "HK": "zh-HK", "CN": "zh-CN", "ID": "id", "VN": "vi", "TH": "th", "IL": "he", "EG": "ar", "SA": "ar", "AE": "ar"}
_CEID = {"zh-TW": "zh-Hant", "zh-HK": "zh-Hant", "zh-CN": "zh-Hans", "pt-BR": "pt-419", "pt-PT": "pt-150", "es-419": "es-419"}


def news_search(q: str, country: str = "US", days: int = 0, n: int = 15) -> str:
    """Bing News (direct article URLs) plus Google News headlines, in the edition of a country, of the last days only if asked."""
    at = {"UK": "GB"}.get(country.upper().strip(), country.upper().strip()) if country else "US"
    if at not in EDITIONS:
        return f"no edition for {country}. There are: {', '.join(EDITIONS)}"
    days, words, down = max(int(days or 0), 0), q.split(), []
    for some in dict.fromkeys((len(words), 3, 2)):           # a paper must hold every word: six in a row find nothing even where the story is on every front page
        if some > len(words) or (some < len(words) and re.search(r'["():]|\bOR\b', q)):
            continue
        ask = " ".join(words[:some])
        out = _news(ask, at, days, n)
        if any(x.startswith("-") for x in out):
            return "\n".join(([] if some == len(words) else [f"(nothing holds all {len(words)} words; this is what '{ask}' brings)"]) + out)
        down += out                             # only "(bing failed" or "(google failed": fewer words may still bring something out of the other one
    if down:
        return "\n".join(dict.fromkeys(down)) + "\nNot every search engine answered: that is no sign that nothing happened. Ask again later."
    own = "" if EDITIONS[at].startswith("en") else ", and in this country in its own language"
    return f"no results in {at}{f' in {days} days' if days else ''}. That does not say that nothing happened: a paper must hold every word you give, so give two or three{own}."


def _news(q: str, at: str, days: int, n: int) -> list[str]:
    import feedparser
    lang, out = EDITIONS[at], []
    try:
        r = httpx.get("https://www.bing.com/news/search", params={"q": q, "format": "rss"} | ({"cc": at, "setmkt": f"{lang[:2]}-{at}"} if at != "US" else {}) | ({"qft": f'interval="{7 if days == 1 else 8 if days <= 7 else 9}"'} if days else {}),
                      headers=UA, timeout=20, follow_redirects=True)          # now and then it sends a visitor once round the corner (307 to the same page)
        r.raise_for_status()
        for e in feedparser.parse(r.text).entries[:n]:
            link = urllib.parse.parse_qs(urllib.parse.urlparse(e.get("link", "")).query).get("url", [e.get("link", "")])[0]
            out.append(f"- {e.get('published', '')[:16]} | {e.get('title', '')} | {link}")
    except Exception as ex:
        out.append(f"(bing failed: {type(ex).__name__})")
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q + (f" when:{days}d" if days else ""), "hl": lang, "gl": at, "ceid": f"{at}:{_CEID.get(lang, lang.split('-')[0])}"})
    try:
        g = httpx.get(url, headers=UA, timeout=20, follow_redirects=True)
        g.raise_for_status()
        for e in feedparser.parse(g.text).entries[:n]:
            out.append(f"- {e.get('published', '')[:16]} | {e.get('title', '')} | (google redirect, search the title to open)")
    except Exception as ex:
        out.append(f"(google failed: {type(ex).__name__})")
    return out


def gdelt_search(q: str, timespan: str = "3d", n: int = 25) -> str:
    """GDELT: worldwide news in many languages, updated every 15 minutes."""
    r = httpx.get("https://api.gdeltproject.org/api/v2/doc/doc",
                  params={"query": q, "mode": "artlist", "format": "json", "maxrecords": n, "timespan": timespan,
                          "sort": "datedesc"}, headers=UA, timeout=25)
    if not r.text.strip().startswith("{"):                  # it answers a visitor who asks too fast with a sentence; until 28 December 2026 that was handed on as "no results"
        return f"GDELT did not answer the question ({r.text.strip()[:120] or r.status_code}). That is no sign that there is nothing. Use news_search with country."
    arts = r.json().get("articles", [])
    return "\n".join(f"- {a.get('seendate', '')[:8]} | {a.get('domain', '')} | {a.get('title', '')} | {a.get('url', '')}"
                     for a in arts) or "no results"


def fetch_url(url: str, start: int = 0, find: str = "") -> str:
    """Readable text of a page plus its outbound links, so the explorer can follow them. With `find` only the places where those words stand."""
    import trafilatura
    from lxml import html as lh
    try:
        if find:
            r, text, article = papers.whole(url)
            said = papers.passages(text, find, start, article=article)
            return f"URL: {r}\n\n{said}" + ("\n(Of this page a program gets little more than its menus: what is not found here may well be in the article. Other papers have the same story: search for its headline.)" if article == "" else "")
        r = papers.fetch(url)
    except papers.Refused as e:
        return f"NOTHING WAS READ of {url}: {e}. That says nothing about what is in it. Other papers have the same story: search for its headline."
    if r.content[:1024].lstrip()[:5] == b"%PDF-":
        text = papers.pdf_text(r.content)
        return f"URL: {r.url}\n\n{text[start:start + 8000]}" + (f"\n[more text: call again with start={start + 8000}]" if len(text) > start + 8000 else "")
    data = r.text.lstrip()[:1] in ("{", "[")                # a data service: its numbers are what was asked for
    text = r.text[:60000] if data else trafilatura.extract(r.text) or r.text[:3000]
    links = []
    try:
        doc = lh.fromstring(r.text)
        doc.make_links_absolute(str(r.url))
        seen, host = set(), urllib.parse.urlparse(str(r.url)).netloc
        external, internal = [], []
        for a in doc.iter("a"):
            href, label = a.get("href", "").split("#")[0], " ".join(a.text_content().split())[:80]
            if href.startswith("http") and href not in seen and len(label) > 3 and href != str(r.url):
                seen.add(href)
                (internal if urllib.parse.urlparse(href).netloc == host else external).append(f"- {label} -> {href}")
        links = external[:30] + internal[-20:]   # off-site links first: sources, filings, other coverage
    except Exception:
        pass
    chunk = text[start:start + 8000]
    more = f"\n[more text: call again with start={start + 8000}]" if len(text) > start + 8000 else ""
    shut = "" if len(text or "") > 400 or start else "\n(This page shows a program little or nothing. Other papers have the same story: search for its headline.)"
    return f"URL: {r.url}\n\n{chunk}{more}{shut}\n\nLINKS:\n" + "\n".join(links)


def steam_players(appid: int) -> str:
    r = httpx.get("https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/",
                  params={"appid": appid}, timeout=15).json()
    return json.dumps(r.get("response", {}))


EXPLORER_TOOLS: list[dict[str, Any]] = [
    {"name": "news_search", "description": "News search, fast and free: use it a lot, with many different phrasings. country (two letters, default US) takes the papers of that country, and then the words have to be in its language: "
     f"{', '.join(EDITIONS)}. days: only the last so many days.",
     "input_schema": {"type": "object", "properties": {"q": {"type": "string"}, "country": {"type": "string"}, "days": {"type": "integer"}}, "required": ["q"]}},
    {"name": "gdelt_search", "description": "GDELT worldwide news search (all languages, local outlets). Slow and often out of order: news_search with country is better. timespan like 1d, 3d, 2w.",
     "input_schema": {"type": "object", "properties": {"q": {"type": "string"}, "timespan": {"type": "string"}}, "required": ["q"]}},
    {"name": "fetch_url", "description": "Read any web page or PDF: returns its text and its outbound links. Follow links that look like primary sources or new leads. " + datatools.FIND + " Without find: page by page with start.",
     "input_schema": {"type": "object", "properties": {"url": {"type": "string"}, "find": {"type": "string"}, "start": {"type": "integer"}}, "required": ["url"]}},
    {"name": "steam_players", "description": "Current concurrent players for a Steam app id.",
     "input_schema": {"type": "object", "properties": {"appid": {"type": "integer"}}, "required": ["appid"]}},
    pulse.TOOL,
    notices.TOOL,
    depends.TOOL,
    company.TOOL,
    *datatools.TOOL_DEFS,
]
_FUNCS = {"news_search": news_search, "gdelt_search": gdelt_search, "fetch_url": fetch_url, "steam_players": steam_players, "whats_moving": pulse.whats_moving,
          "company_notices": notices.company_notices, "company": company.company, "who_depends_on": depends.who_depends_on}


def run_tool(name: str, inp: dict[str, Any]) -> str:
    if name == "sec_document":
        inp = {"length": 11000} | inp            # what is cut off below would be missed for good: the next page begins after it
    out = _FUNCS[name](**inp) if name in _FUNCS else datatools.run(name, inp)
    return out[:12000]   # keeps Haiku under its 100k-token price step


# ---------- director (Sonnet) ----------

DIRECTOR_SYSTEM = """You direct a swarm of cheap research explorers for a trading desk. You do not evaluate trades and you
do not look for the final answer yourself. Your job is to pick ANGLES: the most promising things to dig into right now,
and how to approach each one so the explorers come back with something a senior analyst can act on.

What the desk lives on is the moment somebody says "wait, what?": a thing that is happening now, that is odd or bigger than people think, and that nobody has
connected to the company it hits. Think like a curious, well-read investigator: things first (an outbreak, a shortage, a viral product, a collapse, a
ruling, a data spike, a political shift), then the chains around them: suppliers, buyers, competitors, substitutes,
landlords, lenders, partners' partners, the market nobody is watching. No topic is too strange or too small.

You are free to send them anywhere, with three habits:
- At least half of your missions start from something that is NOT in the flags below: your own knowledge of how the world hangs together, a place nobody
  watches, a question nobody asks. The flags are what everybody else reads as well.
- Do not go back to a story that is on the list of the last three days, unless something NEW and dated has happened to it since; then say in whats_new what
  and when. In December 2026 four missions in five went back to a story of the three days before and found what was known already. Missions that go back
  without such a fact are struck out by code.

Kinds: 'event' (a happening), 'theme' (a trend or area), 'security' (one company deep-dive), 'chain' (map who gains/loses around a driver), 'sweep' (broad scan
of an area: small caps moving on no news, a country's business press, a niche community), 'link' (two facts that may belong together). Another half of the
explorers is out with no assignment at all, so you need not cover everything. Give each explorer a sharp brief and good seeds (search queries, URLs, tickers)."""


class MissionSpec(BaseModel):
    angle: str = Field(description="short title")
    kind: Literal["event", "theme", "security", "chain", "sweep", "link"]
    brief: str = Field(description="what to find out, what perspective to take, what would be surprising")
    seeds: list[str] = Field(description="starting search queries, URLs or tickers")
    whats_new: str = Field(default="", description="only if the story is on the list of the last three days: the new fact and its date; else empty")


class Direction(BaseModel):
    missions: list[MissionSpec]


FREE_SYSTEM = """You are a scout with no assignment. Go and find something true that is happening right now and that makes a well-read person say "wait, what?":
something odd, something that stopped, something far bigger or smaller than anybody thinks, a number that cannot be right, two facts from different places that
belong together. Anything counts: an illness, a queue, a cracked bridge, a strange job advertisement, a game nobody expected, a clause in a contract, a frozen port,
a price list, a rumour among people who do the work. Nothing is too odd, too small or too far from the stock market to look at, and you never have to justify where
you look. If ten newspapers have it, it is not what you are looking for.

How:
- You get a place to begin and a way of looking, so that not everybody starts in the same spot. Begin there: your first five calls go to that place, looked at in that way. Drop it when
  something better turns up, not before you have been there. On 28 December four scouts got four places, and all four typed the same searches: they found the same nothing.
- Follow what surprises you, link by link, for as long as it stays interesting. When it turns out to be ordinary, leave it and start somewhere else, at once. You have time
  for four or five starts; most scouts give up after one or two.
- Everybody who does this job reads the same English headlines, and so everybody finds the same stories. Do not. Look where a thing is counted or written down first, in its
  own language: `company_notices` (what companies had to tell their own stock exchange today, in ten places from Seoul to Oslo), `news_search` with `country` and `days` (the
  local papers of 55 countries: write the words in the language of that country, you can read them all), `sec_search` (every sentence in every paper American-listed companies filed,
  contracts included: ask for the words a lawyer would have had to write if the thing you are after had happened, one or two short phrases, in the kind of paper where they would stand), the register, the docket, the tender, the price list, the timetable,
  the data series, the forum of the people who do the work. PDFs are opened for you. An English article is only a pointer.
- Nothing found is no fact. A list that is empty, a page that does not open, a search without a hit: say it in other words or go round it, two or three times, before you believe it.
- Then ask what follows from it, step by step: who pays for this, who sells more, who is stuck, who has to replace, insure, refund or hoard something? Walk along
  the chain until you reach a company that is listed somewhere, on any exchange in the world. If you reach none, report the find all the same.
- Then ask who it is BIG for. The first name that comes to mind is nearly always a giant to whom it is nothing: of the first finds the desk read, nearly half were true and failed
  on that alone. So before you think of a company yourself, give the name of whoever it happened to to `who_depends_on`: it finds the listed companies that wrote in their own reports how much of
  their business hangs on that name. The trouble at one data centre firm was pinned on Dell and Caterpillar by our scouts, while a landlord nobody named had 90% of its sales from it. As a rule of thumb one
  plant, one customer, one recall matters only to a company worth less than twenty times the money at stake. Then put the companies along the chain through `company`, with that money, and walk on to the small one: the only supplier, the customer who has no other, the
  landlord, the lender, the maker of the one part, the rival next door, in whatever country it is listed. What happens in one country is often bigger for a company in another,
  and nobody has written that down.
- Try to break it before you report it: is it really new, is it really this company, has somebody already paid for it?

One real find is worth more than five so-so ones, and an honest "nothing today" is worth more than an ordinary story dressed up."""

EXPLORER_SYSTEM = """You are a research explorer for a trading desk. You get a mission (an angle and a brief) but you are
NOT limited to it: dig very deep. Cover the main ground first (the key facts, numbers, dates, who is involved), then
follow the rabbit holes: open the links in what you read, chase primary sources (company announcements, filings,
government and regulator pages, official data, trackers, local press, niche communities), and pull on anything
surprising even if it leads somewhere new. Search many different phrasings, and in the language of the place where it happens (`news_search` with
`country` and `days`, `company_notices`); use fetch_url on the best results and follow their links, PDFs too. In a long report never turn pages: `find` takes you to the passage. Note every listed company that is touched, on any exchange, and how. If it is touched
through another company as its supplier, customer, lender, landlord or owner, look up how much: which share of its own
sales, loans or profit hangs on that company, with the source. If you cannot find it, write "size not found"; never
estimate it. For a rival, name the product or market where the two compete. Do not stop at the big name: ask `who_depends_on` with the name of whoever it happened to, then put the companies along the chain through
`company`, with the money at stake, and look for the one it is big for, however small and wherever it is listed."""

RULES = """
Rules: record facts with their source URL and date; mark anything second-hand or unverified; never invent numbers,
tickers or URLs. Do not decide trades. When you have covered the ground and followed the best threads, stop and write
your notes: what you found, the surprises, who is affected, what you could not verify, and angles worth a follow-up.

WHEN COUNTS AS MUCH AS WHAT. In December 2026 half of all finds were ten days old when they were handed over; by then a story is in the price or in ten newspapers. So look at the date before you follow
a thread. A find is something that first became public in the last three days, anywhere, in any language, or a set day still ahead that nobody seems to have noticed. An older story counts for what was
added to it in the last three days: then the addition is the find, and its day goes into the box 'seen'. Ask the tools for it (`days` = 3). Something older is worth handing over only if you can show that
nobody has connected it to the company yet: say so, and say how you checked.

HANDING OVER. End your notes with your best finds, three at most and none if there is none, each with the listed company it touches most (its full name will do, code
finds the symbol), or none, and these facts. They are the same for every find, so look them up while you are at it; "not found" is a fine answer, a guess is not.
What decides is whether it is true and how surprising it is. You found no listed company, it is private, you do not know how big it is, it looks too small to trade: hand it over all
the same and say so. The desk looks up what is missing; what you leave out nobody ever sees.
"""


def explorer_system(kind: str) -> str:
    from . import diary
    return {"free": FREE_SYSTEM, "diary": diary.SYSTEM}.get(kind, EXPLORER_SYSTEM) + "\n" + RULES + cards.boxes_text()


def _flow() -> dict[str, Any]:
    f = load_yaml("flow.yaml") or {}
    return {"free_share": 0.0, "repeat_words": 2} | (f.get("explore") or {}) | {"starts": f.get("starts") or {}}


def _stories(days: int = 3, limit: int = 400) -> list[Mission]:
    """What has been looked into or is about to be. A mission that failed or expired has told nobody anything, and where a free one begins is no story."""
    with session() as db:
        return list(db.scalars(select(Mission).where(Mission.created_at >= utcnow() - dt.timedelta(days=days), Mission.kind.not_in(("lookup", lookback.KIND)), Mission.status.in_(["queued", "running", "done"]),
                                                     ~Mission.angle.startswith("Free: ")).order_by(Mission.id.desc()).limit(limit)))


def _context() -> str:
    now = utcnow()
    since = now - dt.timedelta(hours=6)
    with session() as db:
        leads = db.execute(select(Lead, Item).join(Item, Item.id == Lead.item_id).where(Lead.created_at >= since)
                           .order_by(Lead.priority.desc()).limit(80)).all()
        odd = db.execute(select(Lead.theme, Item.title, Item.url).join(Item, Item.id == Lead.item_id).where(Lead.created_at >= now - dt.timedelta(hours=36), func.json_extract(Item.triage, "$.odd") == 1)
                         .order_by(Lead.id.desc()).limit(25)).all()
        heads = db.execute(select(Item.title, Item.url).where(Item.observed_at >= now - dt.timedelta(hours=14)).order_by(Item.id.desc()).limit(8000)).all()
        found = db.scalars(select(Card).where(Card.created_at >= now - dt.timedelta(days=3)).order_by(Card.surprise.desc(), Card.id.desc()).limit(40)).all()
    recent = _stories()
    parts = [f"NOW: {now:%d %b %Y %H:%M} UTC"]
    if odd:
        parts.append("\nSTRANGE THINGS (seen in the feed in the last day and a half; nobody knows yet what they mean):")
        parts += [f"- {theme} | {(title or '')[:150]} | {url or ''}" for theme, title, url in odd]
    try:                                        # a slip in here must not stop the director
        hangs = depends.alarms([(t, u) for t, u in heads])
    except Exception:
        log.exception("headlines about customers")
        hangs = []
    if hangs:
        parts.append("\nHEADLINES ABOUT SOMEBODY ON WHOM A LISTED COMPANY HANGS (code found the name; most of them mean nothing for that company. Where the event could change what the customer buys from it, that is a good 'link' mission: read the "
                     "original in its own language first, a headline often says the opposite. That the customer's share jumped or fell is no reason: in 445 cases the supplier had moved with it by the evening and did nothing more):")
        parts += hangs
    if late := lookback.lines():
        parts.append("\nWHAT WE SAW TOO LATE (shares that jumped or fell, and where it could have been read before. The share itself is over: send a scout to the same KIND of place, for the next one of its kind):")
        parts += late
    if found:
        parts.append("\nWHAT THE SCOUTS FOUND LATELY (surprise 1 to 5; on their way to the readers, so do not research them again: use them for links):")
        parts += [f"- [{c.surprise}] {c.ticker or 'nothing listed yet'}: {c.boxes.get('what', '')[:220]}" for c in found]
    parts.append("\nLEADS FLAGGED BY TRIAGE (last 6h, best first):")
    parts += [f"- [{l.urgency} p={l.priority:.2f}] {l.theme} | tickers {','.join(l.tickers) or '-'} | {(i.title or '')[:150]} | {i.url or ''}"
              + (f" | published {i.published_at:%d %b %Y}" if i.published_at else "")
              for l, i in leads]
    parts.append("\nSTORIES OF THE LAST THREE DAYS (looked into already; the follow-ups are what their explorers suggested: worth a mission only where they lead to another story):")
    for n, m in enumerate(recent[:160]):
        follow = "; ".join((m.dossier or {}).get("follow_up_angles", [])[:3]) if n < 30 else ""
        parts.append(f"- {m.angle[:120]}" + (f" -> follow-ups: {follow}" if follow else ""))
    watch = Path(get_settings().knowledge_dir) / "watch.md"
    if watch.exists():
        parts.append("\nDESK WATCH LIST (latest entries):\n" + watch.read_text()[-6000:])
    from .ledger import movers_digest
    md = movers_digest()
    if md:
        parts.append("\nEARLY SIGNS THAT PRECEDED REAL MOVES BEFORE (each from one single case unless it gives a number of cases: places to hunt, not rules):\n" + md)
    return "\n".join(parts)


# Two missions share these because they are about the same kind of thing, not because they are about the same thing.
_KIND = {cards.words(w).pop() for w in """strike mine plant fire claim insurance ship shipping data center centre factory power energy port bank drug court ruling trial recall shortage outbreak bankruptcy
closure supply chain rate cost global world european american chinese china europe states united national small large first local public government ministry regulator industry sector customer supplier demand
production delay tender merger deal contract order notice filing exposure impact effect read-through winners losers""".split() if cards.words(w)}


def fresh(missions: list[MissionSpec], earlier: list[str], n: int, links: list[str] = ()) -> tuple[list[MissionSpec], int]:
    """Strikes out what goes back to a story without a new dated fact. Two that do have one may go back in each round. A link is made of two stories that are known: it repeats only an earlier link."""
    key = lambda x: cards.words(x) - _KIND
    told, joined, out, back, struck = [key(x) for x in earlier], [key(x) for x in links], [], 0, 0
    for m in missions:
        w = key(m.angle)
        again = any(len(w & t) >= (max(n, len(w) * .6) if m.kind == "link" else n) for t in (joined if m.kind == "link" else told))
        if again and (back >= 2 or not re.search(r"\d", m.whats_new)):
            struck += 1
            continue
        back += again
        out.append(m)
        (joined if m.kind == "link" else told).append(w)          # nor twice in the same round
    return out, struck


def _free(n: int) -> list[Mission]:
    """Explorers with no assignment. Code draws where each begins, so that they do not all start with the same story of the day."""
    starts = _flow()["starts"]
    places, lenses = starts.get("places") or [], starts.get("lenses") or []
    if n <= 0 or not places or not lenses:
        return []
    draw = lambda pool: random.sample(pool, min(n, len(pool)))
    return [Mission(angle=f"Free: {p[:150]}", kind="free", brief=f"No assignment. A place to begin: {p}. A way of looking: {q}.", seeds=[]) for p, q in zip(draw(places), draw(lenses) * n)]


def direct() -> int:
    s, f = get_settings(), _flow()
    if allowance_left() <= 0:
        return 0
    with session() as db:
        queued = db.scalar(select(func.count()).select_from(Mission).where(Mission.status == "queued", Mission.kind.not_in(("lookup", lookback.KIND)))) or 0
    if queued >= s.missions_per_direction * 2:
        return 0   # explorers are behind; don't pile up
    total = s.missions_per_direction
    want = total - round(total * f["free_share"])
    sent: list[Mission] = []
    try:
        d = claude().parse("direct", s.director_model, DIRECTOR_SYSTEM, _context() + f"\n\nIssue {want} missions now.", Direction, effort="medium", max_tokens=12000)
        was = _stories()
        good, struck = fresh(d.missions[:want], [m.angle for m in was if m.kind != "link"], f["repeat_words"], [m.angle for m in was if m.kind == "link"])
        sent = [Mission(angle=m.angle, kind=m.kind, brief=m.brief + (f"\nNEW SINCE THE LAST LOOK: {m.whats_new}" if m.whats_new else ""), seeds=m.seeds) for m in good]
        if struck:
            log.info("%s missions struck out: stories of the last three days with nothing new", struck)
    except Exception:
        if not f["free_share"]:
            raise
        log.exception("the director failed: only free missions this time")      # those need nobody
    free = _free(total - len(sent) if f["free_share"] else 0)
    # Spread evenly: the queue is worked off from the end and the money is often gone before its beginning, so neither kind may stand all at one end.
    place = lambda v: [((i + .5) / len(v), m) for i, m in enumerate(v)]
    both = [m for _, m in sorted(place(sent) + place(free), key=lambda x: x[0])]
    with session() as db:
        for m in both:
            db.add(m)
            db.flush()
    return len(both)


# ---------- explorers (Haiku) ----------

class Finding(BaseModel):
    fact: str
    source: str
    date: str = ""
    verified: bool = True


class Dossier(BaseModel):
    summary: str
    findings: list[Finding]
    affected: list[str] = Field(description="listed companies touched and how, e.g. 'MYR.AX: competitor gains share'; if as supplier, customer, lender, landlord or owner of another company, with the share of its own sales, loans or profit, or 'size not found'")
    surprises: list[str]
    unverified: list[str]
    follow_up_angles: list[str]
    interest: int = Field(ge=1, le=5, description="how likely this contains something the market has not priced")
    finds: list[Any] = Field(default_factory=list)


def dossier_form() -> type[BaseModel]:
    """The dossier with one entry for each find, which has a field for every box in flow.yaml."""
    return create_model("Dossier", __base__=Dossier, finds=(list[cards.find_form()], Field(description="the finds worth a closer look by the desk, best first, three at most, each with the listed "
                                                                                         "company or fund it touches most or with none; an empty list if there is nothing but what everybody knows")))


def _parse(notes: str, system: str, form: type[BaseModel]) -> Any:
    ask = lambda room: claude().parse("dossier", get_settings().explorer_model, system, notes[:60000] or "no notes", form, max_tokens=room)
    try:
        return ask(8000)
    except (ValueError, CutShort):             # now and then the answer breaks off half way; the notes cost ten times as much as asking again
        return ask(16000)


def run_mission(mid: int) -> None:
    s = get_settings()
    with session() as db:
        m = db.get(Mission, mid)
        m.status, m.started_at = "running", utcnow()
        kind, angle, keys = m.kind, m.angle, list(m.seeds)
        task = (f"{m.brief}\n\nToday is {utcnow():%Y-%m-%d}." if kind in ("lookup", "free", lookback.KIND) else
                f"MISSION ({m.kind}): {m.angle}\n\nBRIEF: {m.brief}\n\nSEEDS: {json.dumps(m.seeds)}\n\nToday is {utcnow():%Y-%m-%d}.")
    try:
        if kind == "lookup":
            notes = claude().agent("explore_lookup", s.explorer_model, cards.LOOKUP_SYSTEM, task, EXPLORER_TOOLS, run_tool, effort="medium", max_turns=min(s.explorer_max_turns, 14),
                                   max_searches=min(s.explorer_web_searches, 3), max_fetches=0)
            got = _parse(notes, "Fill in the form from these notes. Take over only what they say, with the web address and the date.", cards.lookup_form(keys))
            dossier = {"summary": angle, "boxes": got.model_dump()}
        elif kind == lookback.KIND:
            notes = claude().agent("explore", s.explorer_model, lookback.SYSTEM, task, EXPLORER_TOOLS, run_tool, effort="medium", max_turns=s.explorer_max_turns, max_searches=s.explorer_web_searches, max_fetches=0)
            got = _parse(notes, "Fill in the form from these notes, one entry for each share. Take over only what they say, with the web address and the date.", lookback.LookBack)
            dossier = {"summary": angle, **got.model_dump()}
        else:
            if kind == "free":
                known = "\n".join(f"- {x.angle[:110]}" for x in _stories()[:120] if x.id != mid and x.status != "queued")
                task += f"\n\nTHE DESK KNOWS THESE ALREADY. Do not bring them back, unless something new has happened to one of them; then that is the find, with its date:\n{known or '- nothing yet'}"
            notes = claude().agent("explore", s.explorer_model, explorer_system(kind), task, EXPLORER_TOOLS, run_tool,
                                   effort="medium", max_turns=s.explorer_max_turns,
                                   max_searches=s.explorer_web_searches, max_fetches=0)
            d = _parse(notes, "Turn these research notes into a dossier. Keep every source URL exactly as written. Take over only what the notes say: where they do not give what a field asks for, "
                              "write 'not found'." + (" Begin the summary with whether our rule is met. Unless the notes say that every condition is met, there is no find about it." if kind == "diary" else ""),
                       dossier_form())
            dossier = d.model_dump()
            if kind == "free":                  # so that the next ones know what it was about
                angle = " ".join(str((dossier["finds"] or [{}])[0].get("what") or dossier["summary"]).split())[:240]
        with session() as db:
            m = db.get(Mission, mid)
            m.status, m.finished_at, m.dossier, m.notes, m.angle = "done", utcnow(), dossier, notes[:20000], angle
    except Exception as e:
        log.exception("mission %s failed", mid)
        with session() as db:
            m = db.get(Mission, mid)
            m.status, m.finished_at, m.notes = "failed", utcnow(), str(e)[:2000]
        return
    if kind == lookback.KIND:
        lookback.take(mid)
    elif kind != "lookup":
        cards.take(mid)


_pool: ThreadPoolExecutor | None = None


def dispatch() -> int:
    """Start queued missions up to the concurrency limit while today's allowance lasts."""
    global _pool
    s = get_settings()
    if allowance_left() <= 0:
        return 0
    if _pool is None:
        _pool = ThreadPoolExecutor(max_workers=max(s.explorer_concurrency, 1), thread_name_prefix="explorer")
    with session() as db:
        for m in db.scalars(select(Mission).where(Mission.status == "queued", Mission.created_at < utcnow() - dt.timedelta(hours=24))):
            m.status, m.finished_at, m.notes = "expired", utcnow(), "waited a day"
        running = db.scalar(select(func.count()).select_from(Mission).where(Mission.status == "running")) or 0
        room = s.explorer_concurrency - running
        # First what is due today, then the empty boxes of a card that waits, then the look back (made in the evening, when the day's money is gone: behind the newest it was never
        # sent and expired after a day), then the newest missions
        ids = db.scalars(select(Mission.id).where(Mission.status == "queued").order_by((Mission.kind == "diary").desc(), (Mission.kind == "lookup").desc(), (Mission.kind == lookback.KIND).desc(), Mission.id.desc()).limit(max(room, 0))).all()
        for i in ids:
            db.get(Mission, i).status = "running"
    for i in ids:
        _pool.submit(run_mission, i)
    return len(ids)


def recover() -> None:
    """Missions left 'running' by a restart go back in the queue."""
    with session() as db:
        for m in db.scalars(select(Mission).where(Mission.status == "running")).all():
            m.status = "queued"


def recent_dossiers(since: dt.datetime, limit: int = 40) -> str:
    with session() as db:
        ms = db.scalars(select(Mission).where(Mission.status == "done", Mission.finished_at >= since, Mission.kind.not_in(("lookup", lookback.KIND)))
                        .order_by(Mission.id.desc()).limit(limit)).all()
    out = []
    for m in ms:
        d = m.dossier or {}
        out.append(f"- DOSSIER [{m.kind}, interest {d.get('interest', '?')}/5] {m.angle}\n  {d.get('summary', '')[:600]}\n"
                   f"  affected: {'; '.join(d.get('affected', [])[:8])}\n  surprises: {'; '.join(d.get('surprises', [])[:5])}\n"
                   f"  sources: {' '.join(f.get('source', '') for f in d.get('findings', [])[:6])}")
    return "\n".join(out)
