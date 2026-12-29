"""Source registry. The eyes can watch anything: the bot adds sources as research finds them, the owner adds them
from Telegram, and config/sources.yaml seeds the first set. Sources that need an account are requested from the
owner via Telegram instead of being skipped."""
from __future__ import annotations

import hashlib
import ipaddress
import logging
import posixpath
import re
import socket
import string
import threading
import time
import urllib.parse
import urllib.request
from typing import Any

import httpx

from .config import load_yaml
from .db import Source, log_decision, select, session

log = logging.getLogger(__name__)
KINDS = ("rss", "news_query", "subreddit", "youtube_channel", "web_page", "sec_ticker", "steam_app", "roblox_game")
NEEDS_KEY = {"subreddit": "reddit_client_id", "youtube_channel": "youtube_api_key"}


def _addresses(host: str, port: int) -> list[str]:
    return [str(x[4][0]) for x in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]


def _public(host: str, addresses: list[str]) -> None:
    for a in addresses:
        ip = ipaddress.ip_address(a.split("%")[0])
        if not ip.is_global or ip.is_multicast:
            raise ValueError(f"{host} is not a public address")


def public_url(url: str) -> str:
    """An address without its password or token: what an item carries is published every night."""
    u = urllib.parse.urlsplit(url)
    pairs = urllib.parse.parse_qsl(u.query, keep_blank_values=True)
    kept = [(k, v) for k, v in pairs if not re.search("key|token|auth|sig|secret|pass", k, re.I)]
    if len(kept) == len(pairs) and "@" not in u.netloc:
        return url
    return urllib.parse.urlunsplit(u._replace(netloc=u.netloc.rpartition("@")[2], query=urllib.parse.urlencode(kept)))


class Closed(ValueError):
    """The owner of the site does not want programs there."""


def _lines(name: str) -> tuple[list[tuple[str, str, str]], list[str]]:
    """A list of addresses in config/sources.yaml as (host, beginning of the path, why), and what cannot be understood in it. One slip of the pen must neither stop every fetch nor open a door
    without anybody hearing of it: health.py says it."""
    try:
        cfg = load_yaml("sources.yaml")
    except Exception as e:                      # health.py says this one too
        return [], [f"the file cannot be read ({type(e).__name__})"]
    if name not in cfg:
        return [], ["the whole list is missing"]
    good, bad, lines = [], [], cfg[name] or []
    for x in lines if isinstance(lines, list) else [lines]:
        at, why = (x.get("at"), x.get("why")) if isinstance(x, dict) else (x, "")
        m = re.fullmatch(r"(?:https?://)?(?:\*\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)(?::\d+)?(/[^?#\s]*)?", str(at or "").strip().lower())
        if m:
            good.append((m[1], m[2] or "/", str(why or "its owner does not want programs there")))
        else:
            bad.append(f"line not understood: {str(x)[:100]}")
    return good, bad


def _is_at(url: str, lines: list[tuple[str, str, str]]) -> str:
    """The reason of the first line that this address falls under, or "". Read as httpx reads it: //report/, %72eport/ and /x/../report/ are all /report/."""
    try:
        u = httpx.URL(str(url or "").strip())
        host, path = f".{u.raw_host.decode().lower().rstrip('.')}", posixpath.normpath(re.sub("/{2,}", "/", u.path or "/")).lower()
    except Exception:                           # no address at all: whoever opens it finds out
        return ""
    return next((why for at, begins, why in lines if host.endswith(f".{at}") and f"{path}/".startswith(begins)), "")


def closed(url: str) -> str:
    """Why no program may ask this address (config/sources.yaml, `closed`), or "" if it may. A copy in an archive (web.archive.org/web/2026/https://...) is as closed as the page."""
    lines = _lines("closed")[0]
    copy = re.match(r"\s*\w+://[^/?#]+/(?:[^?#]*/)?(https?):/{1,2}([^/].*)", str(url or ""), re.I)
    return _is_at(url, lines) or (copy and _is_at(f"{copy[1]}://{copy[2]}", lines)) or ""


def not_for_web_fetch() -> dict[str, list[str]]:
    """For Anthropic's own web_fetch, which opens pages for us from their machines: the sites that are closed as a whole. Nothing else, because a list it does not accept would refuse the whole question."""
    hosts = sorted({at for at, begins, _ in _lines("closed")[0] if begins == "/"})
    return {"blocked_domains": hosts} if hosts else {}


def closed_faults() -> list[str]:
    """What health.py has to say about the two lists of addresses."""
    return [f"`{name}`: {x}" for name in ("closed", "robots_not_asked") for x in _lines(name)[1]]


_robots: dict[str, tuple[float, list[tuple[str, bool]]]] = {}


def _robot_rules(text: str) -> list[tuple[str, bool]]:
    """What a robots.txt tells every program, or us by name: (path, allowed). Lines for other programs are none of ours. Python's own reader takes the first line that fits and knows no *,
    and so shut a paper that is open (cnbctv18.com)."""
    groups: list[tuple[list[str], list[tuple[str, bool]]]] = []
    for line in text.lstrip("\ufeff").splitlines()[:20_000]:
        what, _, value = (x.strip() for x in line.split("#")[0].partition(":"))
        if (what := what.lower()) == "user-agent":
            if not groups or groups[-1][1]:
                groups.append(([], []))
            groups[-1][0].append(value.lower())
        elif what in ("allow", "disallow", "crawl-delay") and groups:           # a pause ends the names above it too: "*: ten seconds; GPTBot: nothing" is no ban for all
            groups[-1][1].append((value if what != "crawl-delay" else "", what == "allow"))
    ours = [r for names, r in groups if "tradebot" in names] or [r for names, r in groups if "*" in names]
    return [(urllib.parse.quote(path, safe=string.punctuation), ok) for r in ours for path, ok in r if path]       # /médias as httpx asks for it; what is written as %2F stays that


def _fits(rule: str, path: str) -> bool:
    """* stands for anything, $ for the end. No regular expression: anybody can have written this file."""
    first, *rest = rule.removesuffix("$").split("*")
    if not path.startswith(first):
        return False
    at = len(first)
    for i, piece in enumerate(rest):
        if rule.endswith("$") and i == len(rest) - 1:
            return path.endswith(piece) and len(path) - len(piece) >= at
        if (found := path.find(piece, at)) < 0:
            return False
        at = found + len(piece)
    return not rule.endswith("$") or at == len(path)


def robots_say_no(url: str) -> bool:
    """The site's robots.txt asks every program to stay away from this page. Read once a day for each host, in five seconds at most; where there is none, or none can be read, nothing is forbidden.
    It never raises: a scout's mission must not be lost over it."""
    try:
        u = httpx.URL(url)
        site, now = f"{u.scheme}://{u.netloc.decode()}", time.time()
        if _is_at(url, _lines("robots_not_asked")[0]):
            return False
        at, rules = _robots.get(site, (0.0, []))
        if now - at > 86400:
            got: list[list[tuple[str, bool]]] = []

            def ask() -> None:
                try:
                    r = safe_get(f"{site}/robots.txt", {"User-Agent": "tradebot research"}, cap=600_000, seconds=5)
                    if r.status_code == 200:
                        got.append(_robot_rules(r.text))
                except Exception as e:
                    log.info("no robots.txt from %s: %s", u.host, type(e).__name__)
            asking = threading.Thread(target=ask, daemon=True)      # a name that is not found, or a server that drips, takes longer than any limit of httpx
            asking.start()
            asking.join(5)
            rules = got[0] if got else []
            if len(_robots) > 2000:
                _robots.clear()
            _robots[site] = (now, rules)
        path = u.raw_path.decode()
        return not max(((len(rule), ok) for rule, ok in rules if _fits(rule, path)), default=(0, True))[1]      # the longest line counts
    except Exception as e:
        log.warning("robots.txt for %.100s: %s", url, type(e).__name__)
        return False


def safe_get(url: str, headers: dict[str, str] | None = None, cap: int = 5_000_000, seconds: float = 40, robots: bool = False) -> httpx.Response:
    """For every address that a page, a model or a person names. Pages can say anything, so no redirect may lead into this machine or its
    network (169.254.169.254 hands a server's settings to whoever asks), and nothing endless may fill the memory or hold the thread."""
    end = time.monotonic() + seconds
    jar = httpx.Cookies()               # some sites set one and send the visitor to the same page again
    for _ in range(8):
        u = httpx.URL(url)
        if u.scheme not in ("http", "https") or not u.host:
            raise ValueError("only http and https addresses")
        if why := closed(url):          # asked at every step: a redirect can lead there too
            raise Closed(f"this page of {u.host} is closed to programs: {why}")
        if robots and robots_say_no(url):
            raise Closed(f"this page of {u.host} is closed to programs: its robots.txt asks them all to stay away")
        _public(u.host, _addresses(u.host, u.port or (443 if u.scheme == "https" else 80)))
        with httpx.stream("GET", url, headers=headers, cookies=jar, timeout=max(1.0, min(20.0, end - time.monotonic())), follow_redirects=False) as r:
            wire = r.extensions.get("network_stream")
            peer = wire.get_extra_info("server_addr") if wire is not None and not {"http", "https", "all"} & urllib.request.getproxies().keys() else None
            if peer:                            # a name can lead to another address the second time it is asked; through a proxy this cannot be seen
                _public(u.host, [peer[0]])
            if r.next_request is not None:
                jar.update(r.cookies)
                url = str(r.next_request.url)
                continue
            body = bytearray()
            for part in r.iter_bytes():
                body += part
                if len(body) > cap or time.monotonic() > end:
                    raise ValueError(f"{u.host}: more than {cap / 1e6:.0f} MB or {seconds:.0f} seconds")
            kept = [(k, v) for k, v in r.headers.multi_items() if k.lower() not in ("content-encoding", "content-length", "transfer-encoding")]
            return httpx.Response(r.status_code, headers=kept, content=bytes(body), request=r.request)
    raise ValueError("too many redirects")


def add(kind: str, key: str, name: str = "", tier: int = 3, ticker: str | None = None, reason: str = "",
        added_by: str = "bot", again: bool = True) -> str:
    if kind not in KINDS:
        return f"Unknown kind {kind}. Use one of: {', '.join(KINDS)}"
    key = key.strip()
    if kind in ("rss", "web_page") and (why := closed(key)):
        return f"Not watched, its owner does not want programs there: {key} ({why})"
    name = name or urllib.parse.urlparse(key).hostname or key[:120]         # not the whole address: it can hold a password, and names are published
    with session() as db:
        row = db.scalars(select(Source).where(Source.kind == kind, Source.key == key)).first()
        if row and not row.active and not again:
            return f"Stays switched off: {kind}: {key}"        # the owner removed it; it is still listed in config/sources.yaml
        if row:
            row.active = True
            return f"Already watching {kind}: {key} (re-activated)"
        db.add(Source(kind=kind, key=key, name=name, tier=tier, ticker=(ticker or None),
                      reason=reason, added_by=added_by))
        log_decision(db, "source_added", kind, key=key, by=added_by, reason=reason)
    need = NEEDS_KEY.get(kind)
    from .config import get_settings
    if need and not getattr(get_settings(), need):
        request_signup(kind, f"I added a {kind} source ({key}) but need an API key ({need.upper()}) to read it.")
    return f"Now watching {kind}: {key}"


def remove(source_id: int) -> str:
    with session() as db:
        row = db.get(Source, source_id)
        if not row:
            return "No such source"
        row.active = False
        log_decision(db, "source_removed", row.kind, key=row.key)
        return f"Stopped watching {row.kind}: {row.key}"


def list_active(kind: str | None = None) -> list[Source]:
    with session() as db:
        q = select(Source).where(Source.active.is_(True))
        if kind:
            q = q.where(Source.kind == kind)
        return list(db.scalars(q).all())


def request_signup(what: str, why: str) -> None:
    """Anything needing a human (signup, login, payment, API key) goes to the owner's phone."""
    try:
        from .telegram import send
        send(f"ACTION NEEDED: {what}\n{why}\nSign up, then send the key as /setkey NAME value (never as a normal chat message).", topic="Alerts")
    except Exception:
        log.exception("could not send signup request")


def seed_from_config() -> int:
    """Load config/sources.yaml into the registry once. Safe to call on every start."""
    cfg = load_yaml("sources.yaml")
    n = 0
    for f in cfg.get("rss", []):
        n += add("rss", f["url"], f.get("name", ""), f.get("tier", 2), added_by="config", again=False).startswith("Now")
    for q in cfg.get("news_queries", []):
        n += add("news_query", q["q"], q.get("name", ""), q.get("tier", 2), q.get("ticker"), added_by="config", again=False).startswith("Now")
    for s in cfg.get("reddit", []):
        n += add("subreddit", s["name"], s["name"], s.get("tier", 4), added_by="config", again=False).startswith("Now")
    for c in cfg.get("youtube", []):
        n += add("youtube_channel", c["id"], c.get("name", ""), c.get("tier", 3), added_by="config", again=False).startswith("Now")
    for a in cfg.get("steam_apps", []):
        n += add("steam_app", str(a["appid"]), a.get("name", ""), 1, a.get("ticker"), added_by="config", again=False).startswith("Now")
    for u in cfg.get("roblox_universes", []):
        n += add("roblox_game", str(u), "", 1, "RBLX", added_by="config", again=False).startswith("Now")
    for t in cfg.get("sec_tickers", []):
        n += add("sec_ticker", t, t, 1, t, added_by="config", again=False).startswith("Now")
    for w in cfg.get("web_pages", []):
        n += add("web_page", w["url"], w.get("name", ""), w.get("tier", 2), w.get("ticker"), added_by="config", again=False).startswith("Now")
    return n


def news_query_url(q: str) -> str:
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q if "when:" in q else f"{q} when:3d", "hl": "en-US", "gl": "US", "ceid": "US:en"})


def fetch_web_page(src: Source) -> dict[str, Any] | None:
    """Return an item only when the page's main text changed since the last check."""
    import trafilatura
    from .config import get_settings
    # The SEC refuses tools that do not say who they are, and its refusal page carries a new number each time: 1,100 "changes" a day.
    sec = (urllib.parse.urlparse(src.key).hostname or "").endswith("sec.gov")
    r = safe_get(src.key, {"User-Agent": get_settings().sec_user_agent if sec else "Mozilla/5.0"})
    r.raise_for_status()    # an error page is not news
    text = trafilatura.extract(r.text) or ""
    if not text:
        return None
    h = hashlib.sha256(text.encode()).hexdigest()
    if (src.state or {}).get("hash") == h:
        return None
    prev = (src.state or {}).get("text", "")
    with session() as db:
        row = db.get(Source, src.id)
        row.state = {"hash": h, "text": text[:20000]}
    if not prev:
        return None  # first snapshot is the baseline, not news
    import difflib
    added = [l[2:] for l in difflib.ndiff(prev.splitlines(), text.splitlines()) if l.startswith("+ ")]
    return dict(source=f"web/{src.name[:50]}", source_tier=src.tier, external_id=f"{src.id}:{h[:16]}", url=public_url(src.key),
                title=f"Page changed: {src.name}", text="\n".join(added)[:8000],
                meta={"source_id": src.id, "ticker": src.ticker, "kind": "page_change"})
