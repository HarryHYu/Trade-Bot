"""SEC filings with their contents. EDGAR's "latest filings" feed only carries a cover line ("Item 2.02, Item 9.01"), so
reading the feed alone tells triage nothing (it said so on thousands of items). This module keeps the filings of
companies we could trade, opens them, and stores the part that matters: the press release and its guidance, the deal or
restatement text, or who bought shares and for how much. It also asks for exact form types: EDGAR matches by prefix, so
"4" returns every 424B2 bank note."""
from __future__ import annotations

import datetime as dt
import html
import json
import logging
import re
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import feedparser
import httpx

from .config import get_settings, load_yaml
from .db import Item, select, session

log = logging.getLogger(__name__)
_lock, _next, _table_lock = threading.Lock(), [0.0], threading.Lock()
_tickers: dict[str, Any] = {}
_liquid: dict[tuple[str, str], float] = {}
MATERIAL_ITEMS = {"1.01", "1.02", "1.03", "1.05", "2.01", "2.02", "2.03", "2.04", "2.05", "2.06", "3.01", "3.02", "4.01", "4.02",
                  "5.01", "5.02", "7.01", "8.01"}


def _get(url: str) -> str:
    """SEC allows 10 requests a second; stay at about 6."""
    with _lock:
        wait = max(0.0, _next[0] - time.monotonic())
        _next[0] = max(_next[0], time.monotonic()) + 0.16
    time.sleep(wait)
    r = httpx.get(url, headers={"User-Agent": get_settings().sec_user_agent}, timeout=30, follow_redirects=True)
    r.raise_for_status()
    return r.text


def ticker_for(cik: str) -> str | None:
    """CIK -> main ticker, from SEC's own table (refreshed daily)."""
    with _table_lock:
        if _tickers.get("day") != dt.date.today():
            table: dict[str, str] = {}
            for r in json.loads(_get("https://www.sec.gov/files/company_tickers.json")).values():
                table.setdefault(str(int(r["cik_str"])), r["ticker"])
            _tickers.update(day=dt.date.today(), map=table)
    return _tickers["map"].get(str(int(cik)))


def traded_value(ticker: str) -> float:
    """Average dollar value traded a day, cached for the day; 0 when unknown or under the price floor."""
    key = (ticker, dt.date.today().isoformat())
    if key not in _liquid:
        from . import market
        try:
            b = market.bars(ticker, "1mo")
            floor = load_yaml("strategy.yaml").get("research_filter", {}).get("min_price", 1.0)
            _liquid[key] = sum(x["c"] * x["v"] for x in b) / len(b) if b and b[-1]["c"] >= floor else 0.0
        except Exception:
            _liquid[key] = 0.0
    return _liquid[key]


def _plain(doc: str) -> str:
    doc = re.sub(r"<(style|script|ix:header).*?</\1>", " ", doc, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", doc))).strip()


def _guidance(text: str, start: int = 2600, size: int = 1500) -> str:
    """The outlook section of a release, when it comes after the part already quoted."""
    m = re.search(r"(outlook|guidance|expects? (?:fiscal|full|the)|for the (?:full|fiscal) (?:year|quarter))", text[start:], re.I)
    return text[start + max(0, m.start() - 150): start + m.start() + size] if m else ""


def documents(index_url: str) -> list[tuple[str, str]]:
    """(type, url) for each document listed on a filing's index page."""
    page = _get(index_url)
    rows = re.findall(r'<td scope="row">[^<]*</td>\s*<td scope="row"><a href="([^"]+)">[^<]*</a>.*?</td>\s*<td scope="row">([^<]*)</td>', page, re.S)
    return [(t.strip(), "https://www.sec.gov" + u.replace("/ix?doc=", "")) for u, t in rows if u.lower().endswith((".htm", ".html", ".txt", ".xml"))]


def body(form: str, docs: list[tuple[str, str]]) -> str:
    main = next((u for t, u in docs if t.upper().startswith(form.upper())), None)
    exhibits = [u for t, u in docs if t.upper().startswith("EX-99")][:2]
    parts = []
    for u in exhibits:
        t = re.sub(r"^EX-99\S*\s+\d+\s+\S+\s+(EX-99\S*\s+)?", "", _plain(_get(u)))
        g = _guidance(t)
        parts.append(f"RELEASE: {t[:2600]}" + (f"\nGUIDANCE PART: {g}" if g else ""))
    if main and (not parts or form != "8-K"):
        t = _plain(_get(main))
        i = re.search(r"Item\s+\d\.\d\d", t)
        cover = t[:3000].rfind("40-F")        # a 6-K opens with a page of boilerplate that ends at "Form 40-F"
        parts.append(t[i.start() if i else cover + 4 if cover > 0 else 0:][:3000])
    return "\n\n".join(parts)[:6000]


def insider_buys(xml: str, min_usd: float) -> str | None:
    """Open-market purchases only (code P). Grants, option exercises and sales say little."""
    val = lambda s, tag: (re.search(rf"<{tag}>\s*(?:<value>)?\s*([^<]+)", s) or [None, ""])[1].strip()
    total = shares = 0.0
    for tx in re.findall(r"<nonDerivativeTransaction>.*?</nonDerivativeTransaction>", xml, re.S):
        if val(tx, "transactionCode") != "P":
            continue
        try:
            n, p = float(val(tx, "transactionShares")), float(val(tx, "transactionPricePerShare"))
        except ValueError:
            continue
        shares, total = shares + n, total + n * p
    if total < min_usd:
        return None
    role = val(xml, "officerTitle") or ("director" if val(xml, "isDirector") in ("1", "true") else "10% owner" if val(xml, "isTenPercentOwner") in ("1", "true") else "insider")
    return f"Insider open-market purchase: {role} bought {shares:,.0f} shares at about ${total / shares:,.2f}, ${total:,.0f} in total."


def _one(form: str, e: Any, name: str, cik: str, cfg: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    """Open one filing. Returns ("stored" candidate | reason it was skipped, item)."""
    from .collectors import _ts
    tk, floor = ticker_for(cik), cfg.get("min_dollar_volume_usd", 5_000_000)
    small = bool(tk) and tk not in cfg.get("watch", ()) and traded_value(tk) < floor
    if not tk or small and (form != "4" or traded_value(tk) < min(floor, 2_000_000)):      # insiders.py was tested from $2M a day
        return "untradable", None
    items = re.findall(r"Item (\d\.\d\d)", e.get("summary", ""))
    if form == "8-K" and items and not MATERIAL_ITEMS & set(items):
        return "routine", None
    from .newshares import FORMS
    if form in FORMS and form != "424B5":      # the form type is the news: a prospectus is hundreds of pages, and newshares.py needs none of them
        return "read", dict(source=f"sec/{form}", source_tier=1, external_id=e["id"], url=e["link"], title=f"{form} - {name} ({tk})",
                            text=f"{FORMS[form]}. Not opened.", published_at=_ts(e.get("updated_parsed")), triaged=True,
                            triage={"reason": "handled by the new-shares rule, not by a model"}, meta={"ticker": tk, "form": form, "items": []})
    docs = documents(e["link"])
    if form == "4":
        x = next((u for _, u in docs if u.endswith(".xml") and "/xsl" not in u), None)
        xml = _get(x) if x else ""
        from .insiders import parse
        text, trade = insider_buys(xml, cfg.get("min_insider_buy_usd", 100_000)), parse(xml)
        if trade and (small or not text) and trade["inside"] and trade["usd"] >= 5000:     # several small ones on one day count together, but no model reads them
            return "read", dict(source="sec/4", source_tier=1, external_id=e["id"], url=e["link"], title=f"4 - {name} ({tk})", text=f"Insider bought ${trade['usd']:,}. For insiders.py.",
                                published_at=_ts(e.get("updated_parsed")), triaged=True, triage={"reason": "handled by the insiders rule, not by a model"},
                                meta={"ticker": tk, "form": "4", "items": [], "trade": trade, "rule_only": True})
        if small:
            return "untradable", None
        if text:
            return "read", dict(source="sec/4", source_tier=1, external_id=e["id"], url=e["link"], title=f"4 - {name} ({tk})", text=text, published_at=_ts(e.get("updated_parsed")),
                                meta={"ticker": tk, "form": "4", "items": items, "trade": trade})
    else:
        text = body(form, docs)
    if not text:
        return "nothing to read", None
    return "read", dict(source=f"sec/{form}", source_tier=1, external_id=e["id"], url=e["link"],
                        title=f"{form} - {name} ({tk})" + (f" items {', '.join(items)}" if items else ""),
                        text=text, published_at=_ts(e.get("updated_parsed")), meta={"ticker": tk, "form": form, "items": items})


_done: dict[str, None] = {}      # filings already looked at and skipped, so the next pass does not reopen them


def collect(seconds: float = 170) -> int:
    """One pass over the latest filings. Whatever does not fit in the time is still in the feed for the next pass."""
    from .collectors import store
    from .newshares import FORMS
    from .sources import list_active
    cfg = load_yaml("sources.yaml").get("filings", {}) | {"watch": {x.key.upper() for x in list_active("sec_ticker")}}   # watched names have no size floor
    end, why = time.monotonic() + seconds, Counter()
    todo: dict[str, tuple] = {}
    for form in cfg.get("forms", ["8-K"]):
        for page in range(cfg.get("pages", 3)):
            owner = "only" if form == "4" else "exclude"
            try:
                feed = feedparser.parse(_get(f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type={form.replace(' ', '+')}"
                                             f"&owner={owner}&count=100&start={page * 100}&output=atom"))
            except httpx.HTTPError as ex:      # one busy moment at the SEC must not cost the other forms their pass
                why[f"list of {form} unavailable ({type(ex).__name__})"] += 1
                break
            ids = [e["id"] for e in feed.entries]
            with session() as db:
                have = set(db.scalars(select(Item.external_id).where(Item.source.startswith("sec/"), Item.external_id.in_(ids))))
            fresh = [e for e in feed.entries if e["id"] not in have and e["id"] not in _done]
            for e in fresh:
                m = re.match(r"(.+?) - (.+) \((\d{10})\) \((\w[\w ]*)\)$", e.get("title", ""))
                if m and (m[1] == form or form in FORMS and m[1] in FORMS) and m[4] in ("Filer", "Issuer", "Subject"):   # S-1 also lists S-1/A
                    todo[e["id"]] = (m[1], e, m[2], m[3])
            if len(ids) < 100 or len(fresh) < 0.9 * len(ids):      # the last page, or one that overlaps what we already have
                break

    def work(a: tuple) -> tuple[str, str, dict[str, Any] | None]:
        if time.monotonic() > end:
            return a[1]["id"], "left for the next pass", None
        try:
            return a[1]["id"], *_one(*a, cfg)
        except Exception as ex:
            log.warning("filing %s failed: %s", a[1].get("link"), type(ex).__name__)
            return a[1]["id"], "failed, will retry", None

    made = 0
    with ThreadPoolExecutor(6) as ex:
        for eid, reason, item in ex.map(work, todo.values()):   # stored from this thread only
            why[reason] += 1
            if item:
                made += store([item])
            elif reason in ("untradable", "routine", "nothing to read"):
                _done[eid] = None
    while len(_done) > 20000:
        _done.pop(next(iter(_done)))
    log.info("filings: %s stored; %s", made, dict(why))
    return made
