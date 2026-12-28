"""Structured data tools the research agents call. Primary sources only, returned as compact JSON text."""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import time
import urllib.parse
from functools import lru_cache
from typing import Any

import httpx

from .config import get_settings
from .db import utcnow
from . import filings, market, papers

UA_BROWSER = {"User-Agent": "Mozilla/5.0"}


def _sec_headers() -> dict[str, str]:
    return {"User-Agent": get_settings().sec_user_agent}


@lru_cache(maxsize=1)
def _ticker_map(day: dt.date | None = None) -> dict[str, int]:
    """SEC's table, read again each day: a stock listed or renamed since the bot started must not count as unknown."""
    r = httpx.get("https://www.sec.gov/files/company_tickers.json", headers=_sec_headers(), timeout=30)
    out = {v["ticker"].upper(): int(v["cik_str"]) for v in r.json().values()}
    from .filings import FEWEST_COMPANIES
    if len(out) < FEWEST_COMPANIES:         # else every company would count as one that files nothing with the SEC
        raise LookupError(f"the SEC's list of companies has only {len(out)} rows")
    return out


def cik_for(ticker: str) -> int:
    known, t = _ticker_map(dt.date.today()), ticker.upper().strip()
    cik = known.get(t) or known.get(re.sub(r"[./](?=[A-Z]$)", "-", t))                  # BRK.B is BRK-B in the SEC's list
    if not cik:
        raise ValueError(f"No SEC CIK for {ticker} (not an SEC filer?)")
    return cik


def sec_filings(ticker: str, since: str | None = None, forms: list[str] | None = None) -> str:
    """Every filing since a date (default: 150 days), with links."""
    cik = cik_for(ticker)
    r = httpx.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers=_sec_headers(), timeout=30).json()
    rec = r["filings"]["recent"]
    since = since or (dt.date.today() - dt.timedelta(days=150)).isoformat()
    out = []
    for i, form in enumerate(rec["form"]):
        if rec["filingDate"][i] < since or (forms and form not in forms):
            continue
        acc = rec["accessionNumber"][i].replace("-", "")
        out.append({"date": rec["filingDate"][i], "form": form, "items": rec.get("items", [""] * len(rec["form"]))[i],
                    "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{rec['primaryDocument'][i]}"})
    return json.dumps({"company": r.get("name"), "cik": cik, "filings": out})


@lru_cache(maxsize=8)
def _sec_text(url: str, hour: int) -> str:
    """The words of one SEC paper, kept for an hour: whoever looks for a word in it looks for a second one."""
    from .sources import safe_get
    url = re.sub(r"/ix(?:viewer)?\?doc=/", "/", url)                     # the SEC's own viewer is an empty page around the paper
    r = safe_get(url, _sec_headers(), cap=60_000_000, seconds=60)
    r.raise_for_status()
    if r.content[:1024].lstrip()[:5] == b"%PDF-":
        return papers.clean(papers.pdf_text(r.content, seconds=60, pages=papers.ALL_PAGES))
    return papers.clean(papers._bare(re.sub(r"(?is)<ix:header\b.*?</ix:header\s*>", " ", r.text)))[:6_000_000]          # its head is a list of labels for machines, 40 pages of it in a yearly report


def sec_document(url: str, start: int = 0, find: str = "", length: int = 15000) -> str:
    """Plain text of an SEC document (8-K, 10-Q, 13D...). Page through with start, or have only the places with certain words."""
    if not url.startswith("https://www.sec.gov/"):
        return "Only sec.gov URLs are allowed here; use web_fetch for others."
    t = _sec_text(url, int(time.time() // 3600))
    if find:
        return papers.passages(t, find, start)
    end = start + length
    return json.dumps({"total_chars": len(t), "start": start} | ({"more": f"call again with start={end}, or use find"} if end < len(t) else {}) | {"text": t[start:end]}, ensure_ascii=False)


def sec_financials(ticker: str, concepts: list[str] | None = None, periods: int = 6) -> str:
    """Reported XBRL values (10-Q/10-K) for key concepts, most recent periods."""
    cik = cik_for(ticker)
    facts = httpx.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json",
                      headers=_sec_headers(), timeout=60).json()["facts"]
    g = facts.get("us-gaap", {})
    concepts = concepts or [
        "RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "GrossProfit", "OperatingIncomeLoss",
        "NetIncomeLoss", "CashAndCashEquivalentsAtCarryingValue", "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
        "MarketableSecuritiesCurrent", "LongTermDebt", "Liabilities", "NetCashProvidedByUsedInOperatingActivities",
        "ShareBasedCompensation"]
    out: dict[str, Any] = {}
    for c in concepts:
        units = g.get(c, {}).get("units", {})
        vals = units.get("USD") or next(iter(units.values()), [])
        vals = [v for v in vals if v.get("form") in ("10-Q", "10-K")]
        seen, rows = set(), []
        for v in reversed(vals):
            key = (v.get("start"), v["end"])
            if key in seen:
                continue
            seen.add(key)
            rows.append({"start": v.get("start"), "end": v["end"], "val": v["val"], "form": v["form"], "filed": v["filed"]})
            if len(rows) >= periods:
                break
        if rows:
            out[c] = rows
    so = facts.get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
    if so:
        out["SharesOutstanding"] = so[-1]
    return json.dumps(out)


def federal_awards(recipient: str, keyword: str | None = None, since: str = "2022-01-01") -> str:
    """US federal contract awards and their recent transactions (USAspending.gov)."""
    f: dict[str, Any] = {"recipient_search_text": [recipient], "award_type_codes": ["A", "B", "C", "D"],
                         "time_period": [{"start_date": since, "end_date": dt.date.today().isoformat()}]}
    if keyword:
        f["keywords"] = [keyword]
    a = httpx.post("https://api.usaspending.gov/api/v2/search/spending_by_award/", timeout=60, json={
        "filters": f, "limit": 15, "sort": "Last Modified Date", "order": "desc",
        "fields": ["Award ID", "Award Amount", "Description", "Start Date", "End Date", "Awarding Sub Agency",
                   "Last Modified Date", "generated_internal_id"]})
    r, awards = a.json() if a.status_code == 200 else {}, []
    if not r.get("results"):                    # "[]" was read as "it has no contracts"
        return (f"USAspending did not answer the question (error {a.status_code}). That says nothing about {recipient}." if a.status_code != 200 else
                f"No contract of '{recipient}'{f' with {keyword}' if keyword else ''} dated {since} or later is listed. The list runs behind (the military's contracts by three months) and knows a company only by its registered name: "
                "take an earlier day, or the name of the subsidiary that signs.")
    for a in r.get("results", [])[:8]:
        tx = httpx.post("https://api.usaspending.gov/api/v2/transactions/", timeout=60, json={
            "award_id": a["generated_internal_id"], "limit": 8, "sort": "action_date", "order": "desc"}).json()
        a["recent_transactions"] = [{"date": t["action_date"], "obligation": t["federal_action_obligation"]}
                                    for t in tx.get("results", [])]
        awards.append(a)
    return json.dumps(awards)


def price_action(symbol: str) -> str:
    snap = market.snapshot(symbol)
    b = market.bars(symbol, "6mo")
    monthly = [{"date": x["t"].date().isoformat(), "close": round(x["c"], 4), "volume": x["v"]} for x in b[::10]]
    return json.dumps({"snapshot": snap, "every_10_sessions": monthly}, default=str)


def options_implied_move(symbol: str, event_date: str) -> str:
    from .earnings import implied_move
    return json.dumps(implied_move(symbol, dt.date.fromisoformat(event_date)) or {"error": "no usable option quotes could be fetched. That says nothing about the stock"}, default=str)


def sec_search(q: str, days: int = 14, forms: list[str] | None = None, start: int = 0) -> str:
    """Every paper filed with the SEC that holds these exact words, newest first, one line a company."""
    today, forms = utcnow().date(), re.split(r"[,;]\s*", forms) if isinstance(forms, str) else forms
    ask = {"q": q, "dateRange": "custom", "startdt": (today - dt.timedelta(days=max(1, min(int(days), 3650)))).isoformat(), "enddt": today.isoformat(), "from": max(0, int(start))} | ({"forms": ",".join(forms)} if forms else {})
    d = _efts(ask)
    if d is None:
        return "The SEC's word search did not answer. That is no sign that there is nothing: ask again later or in other words."
    hits, total, some = d["hits"], d["total"]["value"], " or more" if d["total"].get("relation") == "gte" else ""
    if not hits and 0 < int(days) < 300 and not ask["from"]:            # "nothing in 30 days" was taken for "nothing": the yearly report with the contract stood ten months back
        old = _efts(ask | {"startdt": (today - dt.timedelta(days=400)).isoformat()}, turns=2)
        if old and old["hits"]:
            n = f"{old['total']['value']}{' or more' if old['total'].get('relation') == 'gte' else ''}"
            return "\n".join([f"Nothing in the last {days} days. OLDER ones, {n} in the last 400 days:"] + _by_company(old["hits"], _sentences(old["hits"], q)))[:11500]
    if not hits:
        alone = []
        for x in (re.findall(r'"[^"]+"|\S+', q) if q.count('"') > 1 else [])[:4]:        # which of them is the one that nobody wrote?
            n = _efts(ask | {"q": x}, turns=2)
            alone.append(f"{x}: " + ("no answer" if n is None else f"{n['total']['value']}{' or more' if n['total'].get('relation') == 'gte' else ''}"))
        return (f"No paper of the last {days} days{' of the kinds ' + ', '.join(forms) if forms else ''} holds {'all of these words together' if len(alone) > 1 else 'these words'}. "
                + (f"Papers with each of them alone: {'; '.join(alone)}. " if len(alone) > 1 else "") + "Every group in quotation marks must stand in the paper exactly so: fewer or other words, or more days, may help.")
    said = _sentences(hits, q) if not ask["from"] else {}
    while True:
        out = _by_company(hits, said)
        upto = ask["from"] + len(hits)
        text = "\n".join([f"{total}{some} papers in {days} days, {len(out)} companies on this page"] + ([f"[more: call again with start={upto}]"] if total > upto else []) + out)
        if len(text) <= 11500 or len(hits) < 2:              # an explorer gets 12,000 characters: what does not fit is the next page, not lost
            return text
        hits = hits[:len(hits) * 4 // 5]


def _efts(ask: dict[str, Any], turns: int = 3) -> dict[str, Any] | None:
    for turn in range(turns):                                # it answers every fifth question or so with an error page
        try:
            return json.loads(filings._get("https://efts.sec.gov/LATEST/search-index?" + urllib.parse.urlencode(ask)))["hits"]
        except Exception:
            if turn < turns - 1:
                time.sleep(2 + 3 * turn)
    return None


def _sentences(hits: list[dict[str, Any]], q: str, papers_read: int = 5, seconds: float = 20) -> dict[str, str]:
    """What stands around the words in the first papers of the list: the search gives addresses only, and a scout opened one after the other to see which of 121 meant what it looked for."""
    words = [w for w in re.findall(r'"([^"]{3,120})"', q)] or [q[:120]]
    out: dict[str, str] = {}
    end, seen = time.monotonic() + seconds, set()
    for h in hits:
        who = tuple(h["_source"].get("ciks") or [])
        if who in seen or not h["_id"].lower().endswith((".htm", ".html", ".txt")):
            continue
        if len(seen) >= papers_read or time.monotonic() > end:
            break
        seen.add(who)
        url = _address(h)
        try:
            t = _sec_text(url, int(time.time() // 3600))
            plain = t.translate(papers._CURLY)
            at = next((x for w in words if (x := papers._places(plain, w)[0])), [])
            if at:
                out[url] = "   ..." + t[max(at[0] - 160, 0):at[0] + 240].strip() + "..."
        except Exception:
            continue
    return out


def _address(hit: dict[str, Any]) -> str:
    acc, _, doc = hit["_id"].partition(":")
    return f"https://www.sec.gov/Archives/edgar/data/{int(hit['_source']['ciks'][-1])}/{acc.replace('-', '')}/{doc}"


def _by_company(hits: list[dict[str, Any]], said: dict[str, str] | None = None) -> list[str]:
    by: dict[str, list[dict[str, Any]]] = {}
    for h in hits:
        s = h["_source"]
        who = " / ".join(re.sub(r"\s*\(CIK \d+\)", "", n) for n in s.get("display_names", [])[:2])
        by.setdefault(who, []).append({"day": s.get("file_date", ""), "what": s.get("form", "") + (f" {s['file_type']}" if s.get("file_type") not in (None, s.get("form")) else ""),
                                       "url": _address(h)})
    rows = sorted(by.items(), key=lambda x: max(r["day"] for r in x[1]), reverse=True)
    out = []
    for who, v in sorted(rows, key=lambda x: not any(r["url"] in (said or {}) for r in x[1])):         # those whose sentence was looked up come first
        r = max(v, key=lambda r: (r["url"] in (said or {}), r["day"]))         # the address of the paper that the sentence is from
        out.append(f"- {r['day']} | {who} | {r['what']} | {r['url']}" + (f" (and {len(v) - 1} more of its papers)" if len(v) > 1 else "") + next(("\n" + said[x["url"]] for x in v if said and x["url"] in said), ""))
    return out


FIND = ("find: words that must stand in the passage you need, several separated by | (e.g. 'Customer A|10% or more of revenue'); you get only those passages, from the whole paper however long it is. "
        "The quickest way to a customer, a loan, a date or a number in a long report.")
TOOL_DEFS: list[dict[str, Any]] = [
    {"name": "sec_filings", "description": "List every SEC filing for a US ticker since a date (YYYY-MM-DD), optionally filtered by form types, with document URLs.",
     "input_schema": {"type": "object", "properties": {"ticker": {"type": "string"}, "since": {"type": "string"},
                                                       "forms": {"type": "array", "items": {"type": "string"}}}, "required": ["ticker"]}},
    {"name": "sec_search", "description": "Word search through the full text of every paper American-listed companies filed with the SEC, contracts and annexes included. q: exact phrases in quotation marks, "
     "all of them must be in the paper: one or two short ones find more than three. days: how far back (default 14; a yearly or quarterly report: 100). forms, e.g. [\"8-K\", \"6-K\", \"10-Q\", \"424B3\"]. The best five hits come first, with the sentence. Open a hit with sec_document.",
     "input_schema": {"type": "object", "properties": {"q": {"type": "string"}, "days": {"type": "integer"}, "forms": {"type": "array", "items": {"type": "string"}}, "start": {"type": "integer"}}, "required": ["q"]}},
    {"name": "sec_document", "description": "Read the plain text of an SEC document by URL. " + FIND + " Without find: page by page with start.",
     "input_schema": {"type": "object", "properties": {"url": {"type": "string"}, "find": {"type": "string"}, "start": {"type": "integer"}}, "required": ["url"]}},
    {"name": "sec_financials", "description": "Reported XBRL financials (revenue, profit, cash, debt, cash flow, shares) by period.",
     "input_schema": {"type": "object", "properties": {"ticker": {"type": "string"},
                                                       "concepts": {"type": "array", "items": {"type": "string"}}}, "required": ["ticker"]}},
    {"name": "federal_awards", "description": "US federal contracts to a company (USAspending.gov), with recent obligation transactions.",
     "input_schema": {"type": "object", "properties": {"recipient": {"type": "string"}, "keyword": {"type": "string"},
                                                       "since": {"type": "string"}}, "required": ["recipient"]}},
    {"name": "price_action", "description": "Price and volume history and returns for any Yahoo symbol.",
     "input_schema": {"type": "object", "properties": {"symbol": {"type": "string"}}, "required": ["symbol"]}},
    {"name": "options_implied_move", "description": "ATM straddle implied move (%) through a date, US optionable tickers.",
     "input_schema": {"type": "object", "properties": {"symbol": {"type": "string"}, "event_date": {"type": "string"}},
                      "required": ["symbol", "event_date"]}},
]
FUNCS = {"sec_filings": sec_filings, "sec_search": sec_search, "sec_document": sec_document, "sec_financials": sec_financials,
         "federal_awards": federal_awards, "price_action": price_action, "options_implied_move": options_implied_move}


def run(name: str, inp: dict[str, Any]) -> str:
    out = FUNCS[name](**inp)
    return out[:40000]
