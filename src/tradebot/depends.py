"""Who hangs on whom. Listed companies must name in their reports every customer that brings a tenth of their sales, and they name their big suppliers, tenants and lenders too.
On 28 December 2026 sixteen scouts had found true things and named companies a hundred times too big for them: the trouble at a data centre firm was pinned on Dell and Caterpillar,
while a listed landlord had written that 90% of its sales came from that very firm. This asks the reports the question straight."""
from __future__ import annotations

import datetime as dt
import json
import re
import time
from pathlib import Path
from typing import Any

from . import datatools, papers
from .config import get_settings
from .db import utcnow

FORMS = "10-K,10-Q,20-F,40-F,S-1,F-1,S-4,424B4"
ASKED = ('"of our revenue"', '"accounted for"', '"our customers"')      # three ways a report speaks of whom it lives on; a company found by several of them comes first
MONEY = re.compile(r"revenue|sales|customer|purchas|supplier|suppl(?:y|ies)|\brent|tenant|lease|receivable|backlog|distribut|licen[cs]|lender|royalt|contract|agreement|depend|\brel(?:y|ies|iance)\b|exclusive|\bsole", re.I)
NOT_A_TIE = re.compile(r"compet|formerly|previously served|\bserved (?:as|on)|director of|board of|peer group|non-executive|chief (?:executive|financial)|years? of experience|comparator", re.I)
OPENED, PATIENCE, SIZED = 14, 60.0, 8


_PCT = re.compile(r"(\d{1,3}(?:\.\d+)?)\s?%")
_NOT_ITS = re.compile(r"(?:than|exceed\w*|over|under|least|increas\w*|decreas\w*|grew|declin\w*|rose|fell|up|down|interest|rate|discount|stake|own(?:s|ed)?|holds?)(?: (?:in|of|on|by|is|was|were|to|from|approximately|about|an?|the|our))*\s*$", re.I)
_NO_SHARE = re.compile(r"volatil|beneficial|stock outstanding|ownership interest|aggregate ownership|collectively|aggregate|combined|together|in total|(?:de|in)crease of", re.I)      # of a share price, of the stock, of several names at once
_NEXT = re.compile(r"(?:,\s*(?:and\s+)?|;\s*|\s(?:and|&)\s+)(?=[A-Z])")


def _share(before: str, after: str) -> float | None:
    """The per cent that belongs to the name between these two pieces, or none: "GM, Ford and Stellantis accounted for 27%, 21% and 16%, respectively" is 16 for Stellantis, and "Sales to GM were 44%" in the next sentence is not its own."""
    after = re.split(r"(?<!Inc)(?<!Corp)(?<!Co)(?<!Ltd)\.\s+(?=[A-Z])", after)[0]
    got = [m for m in _PCT.finditer(after) if float(m[1]) <= 100]
    if got:
        between, others = after[:got[0].start()], len(_NEXT.findall(after[:got[0].start()]))
        if others or "respectively" in after and re.search(r"[A-Z][A-Za-z.&'® -]+(?:,|\sand)\s+(?:and\s+)?$", before):                # a list of names, then a list of figures
            row = [float(m[1]) for m in got if "respectively" not in after or m.start() < after.index("respectively")]
            return row[-1 - others] if "respectively" in after and len(row) > others else None
        if not _NOT_ITS.search(between[-60:]) and not re.search(r"\binterest\b|per annum|matur", before[-100:] + between, re.I) and len(re.findall(r"\d[\d.,]*", between)) < 4:
            return float(got[0][1])
    near, row = before[-160:], []
    for m in _PCT.finditer(near):                           # "98% and 99%, respectively, of our revenue was from ...": the figures that stand together
        row = [*row, m] if row and m.start() - row[-1].end() < 12 else [m]
    tail = near[row[-1].end():] if row else ""
    if not row or not re.search(r"\b(?:from|to|by|with|through|on)\b[^.;%(*]*$", tail) or re.search(r"\([\d*]\)", tail) or _NOT_ITS.search(near[:row[0].start()][-60:]):
        return None
    n = len(_NEXT.findall(tail + "X"))                    # the name itself comes next
    n = n if "respectively" in tail + after[:120] and len(row) > n else -1 if not n else None
    return float(row[n][1]) if n is not None and float(row[n][1]) <= 100 else None


def _said(text: str, name: str) -> tuple[float | None, bool, str] | None:
    """The passage that says most about the tie: the share in per cent that stands with the name, whether it is about money at all, and the words."""
    best: tuple[tuple[bool, bool, bool, float], tuple[float | None, bool, str]] | None = None
    big = re.sub(r"\W", "", name)[:1].isupper()             # "E-Store" is a company, "e-store" is a shop on the net
    for m in list(m for m in re.finditer(r"(?<!\w)" + r"\W{1,3}".join(re.escape(x) for x in re.findall(r"\w+", name)) + r"(?!\w)", text, re.I) if not big or m[0][0].isupper())[:400]:        # "Thrombin-JMI" is also written "Thrombin JMI"
        a = max(m.start() - 260, 0)
        a = max(a, text.rfind(". ", a, m.start()) + 2 if ". " in text[a:m.start()] else a)
        z = text.find(". ", m.end() + 20, m.end() + 300)
        z = z + 1 if z > 0 else m.end() + 220
        words = " ".join(text[a:z].split())
        tie = bool(MONEY.search(words)) and not NOT_A_TIE.search(words)
        share = _share(text[a:m.start()], text[m.end():min(z, m.end() + 200)]) if tie else None
        if share is not None and _NO_SHARE.search(words):
            share = None
        rank = (share is not None and bool(re.search(r"revenue|sales", words, re.I)) and "receivable" not in words, share is not None, tie, share or 0.0)
        if best is None or rank > best[0]:
            best = (rank, (share, tie, words))
    return best[1] if best else None


def who_depends_on(name: str, days: int = 400) -> str:
    """Every American-listed company whose reports name this one, those that say how much of their business it is first."""
    from . import company
    name = " ".join(re.sub(r"[\"“”]", " ", name or "").split())
    if len(re.sub(r"\W", "", name)) < 3:
        return "name: the company, brand, plant or programme that something has happened to, as a report would write it (\"Nscale\", not \"Nscale Global Holdings Limited\")"
    today, by, failed, days = utcnow().date(), {}, 0, max(400, min(int(days or 400), 1500))         # a customer is named once a year: a scout who asked for 60 days found nobody
    for extra in ASKED:
        d = datatools._efts({"q": f'"{name}" {extra}', "dateRange": "custom", "startdt": str(today - dt.timedelta(days=days)), "enddt": str(today), "from": 0, "forms": FORMS}, turns=2)
        failed += d is None
        for place, h in enumerate((d or {}).get("hits", [])):
            s = h["_source"]
            who = re.sub(r"\s*\(CIK \d+\)", "", (s.get("display_names") or ["?"])[0])
            if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", who, re.I) or not h["_id"].lower().endswith((".htm", ".html", ".txt")):
                continue
            e: dict[str, Any] = by.setdefault((s.get("ciks") or [who])[0], {"who": who, "rank": 0.0, "papers": []})
            e["rank"] += 1 / (20 + place)
            e["papers"].append((s.get("file_type") in (None, "", s.get("form")), s.get("form") in ("10-K", "20-F", "40-F"), s.get("file_date", ""), s.get("form", ""), datatools._address(h)))
    if failed == len(ASKED):
        return "The SEC's word search did not answer. That is no sign that nobody depends on it: ask again later."
    if not by:
        return (f"No report of the last {days} days names \"{name}\" together with customers or sales" + (" (part of the search did not answer)" if failed else "") + ". Try the shorter or the everyday name, the parent, the brand or the place. "
                "Only companies listed in America stand in this search: for others ask news_search in their language.")
    order = sorted(by.values(), key=lambda e: ("(" not in e["who"], -e["rank"]))         # those with a ticker first
    end, told, only, shut = time.monotonic() + PATIENCE, [], [], []
    for n, e in enumerate(order):
        if n >= OPENED or time.monotonic() > end:
            shut += [x["who"] for x in order[n:]]
            break
        p = max(e["papers"])
        try:
            got = _said(datatools._sec_text(p[4], int(time.time() // 3600)).translate(papers._CURLY), name.translate(papers._CURLY))
        except Exception:
            shut.append(e["who"])
            continue
        if got and got[1]:
            told.append((got[0], e["who"], p, got[2]))
        else:
            only.append(e["who"] + (f" (\"{got[2][:160]}\")" if got and len(only) < 4 else "" if got else " (the words were not found again in its paper)"))
    told.sort(key=lambda x: -(x[0] if x[0] is not None else -1.0))
    L = [f"{len(by)} companies name \"{name}\" in reports of the last {days} days. The per cent stands beside the name: read the sentence, it may be of another year, of one product, or of what the company BUYS there."]
    for n, (share, who, p, words) in enumerate(told):
        ticker, size = re.search(r"\(([A-Z][A-Z0-9-]{0,6})", who), ""
        if ticker and n < SIZED and time.monotonic() < end + 20:
            try:
                size = " | " + company.short(ticker[1])
            except Exception:
                size = " | size not known: ask company"
        L.append(f"- {f'{share:g}%' if share is not None else 'no per cent'} | {who}{size} | {p[3]} of {p[2]} | {p[4]}\n   \"{words[:420]}\"")
    if only:
        L.append("Name it, but not in a sentence about business with it (a rival, a person's career, a list): " + "; ".join(only[:12]))
    if shut:
        L.append(f"Not opened, so nothing is known about them: {'; '.join(shut[:12])}" + (f" and {len(shut) - 12} more" if len(shut) > 12 else ""))
    if failed:
        L.append("Part of the search did not answer: the list may lack some.")
    return "\n".join(L)


# ---------- the other way round: a headline about somebody on whom a small listed company hangs ----------
# On 24 December the feed held "SK Hynix seeks Korean probe card suppliers". Triage tied it to a Korean toolmaker and called it unimportant; FormFactor has 24.5% of its sales from SK Hynix.

BUSINESS = re.compile(r"\b(?:suppliers?|vendors?|supply (?:deal|contract|chain)|sourc(?:e|es|ing)|in-?house|contracts?|orders?|tender|bankrupt\w*|chapter 11|insolven\w*|default\w*|cash crunch|cancel\w*|terminat\w*|scrap(?:s|ped)?|halt\w*|paus(?:e|es|ed)|suspend\w*|"
                      r"shut(?:s|ting|down)?|clos(?:es|ing|ure|ures)|strikes?|walkouts?|lay-?offs?|cuts? (?:production|output|orders|spending|capex|jobs)|production|plants?|destock\w*|inventor(?:y|ies)|delist\w*|drops?|dropped|switch\w*|replac\w*|renew\w*|exclusive\w*|partner\w*|"
                      r"recall\w*|clos(?:e|ed)|cuts?|stop(?:s|ped)?|ends?|ended|slash\w*|idl(?:es|ed|ing)|delay\w*|dump(?:s|ed)|ditch\w*|los(?:es|t|ing)|expan(?:d|ds|sion)|capex|builds?|stores?|ban(?:s|ned)?|tariffs?|outage|cyber\w*|fire|explosion|merger?|acquires?|takeover|buyout|spin-?off)\b", re.I)
PER_NAME, ALARMS = 5, 40


def table() -> dict[str, dict[str, list[Any]]]:
    """Customer -> {ticker: [per cent of its sales, last day of the period, company]}; made by scripts/customers_table.py."""
    f = Path(get_settings().knowledge_dir) / "who_hangs_on_whom.json"
    try:
        t = json.loads(f.read_text())
        return t if isinstance(t, dict) else {}
    except (OSError, ValueError):
        return {}


def alarms(titles: list[tuple[str, str]], least: float = 20.0) -> list[str]:
    """Out of (headline, address): those about the business of a customer that brings a listed company a fifth of its sales or more, rare names first."""
    small = {n: sorted(((t, v[0], v[2], v[1]) for t, v in who.items() if v[0] >= least), key=lambda x: -x[1]) for n, who in table().items()}
    small = {n: v for n, v in small.items() if v and len(n) > 1}
    if not small:
        return []
    find = re.compile(r"(?<![\w-])(?<!Portland )(?<!GeForce )(" + "|".join(sorted((r"[\s-]?".join(re.escape(w) for w in re.split(r"[\s-]+", n)) for n in small), key=len, reverse=True)) + r")(?![\w-])(?! \d{4}\b)(?! (?:sauce|pie|cider|eggs?|company|companies|national)\b)", re.I)          # Portland General Electric, apple sauce, shell eggs, a shell company
    same = lambda s: re.sub(r"[\s-]+", "", s).lower()
    names, got, seen = {same(n): n for n in small}, {}, {}
    for title, url in titles:
        said = re.sub(r"\s[-|\u2013]\s[^-|\u2013]{2,40}$", "", " ".join((title or "").split()))                 # without the name of the paper: "- Bloomberg"
        for m in find.finditer(said):
            n = names.get(same(m[1]))                       # none: "Hyn\u0131x" with a Turkish i is found, but is written otherwise
            if not n or not m[1][0].isupper() or not BUSINESS.search(said[:m.start()] + " " + said[m.end():]):
                continue
            key, told = frozenset(re.findall(r"\w{4,}", said.lower())), seen.setdefault(n, set())
            if key in told or len(told) < 200 and any(len(key & old) > 0.6 * min(len(key), len(old)) for old in told if min(len(key), len(old)) > 3):       # the same story in another paper
                continue
            told.add(key)
            got.setdefault(n, []).append((said[:150], url or ""))
            break
    rows = [(len(v), n, t, u) for n, v in got.items() for t, u in v[:PER_NAME]]
    return [f"- {t} | {n} brings " + ", ".join(f"{who} ({tick}) {p:g}% of its sales (to {day[:4]}-{day[4:6]})" for tick, p, who, day in small[n][:4]) + f" | {u}" for _, n, t, u in sorted(rows)[:ALARMS]]


TOOL = {"name": "who_depends_on", "description": "The shortest way from a thing that has happened to the small company it is BIG for. Give the name of the company, brand, plant, programme or agency that is in trouble, in a boom, on strike, "
        "banned or bankrupt: you get the American-listed companies that name it in their own reports as customer, supplier, tenant or lender, with the share of their business, the sentence and their size. "
        "Short names find more (\"Nscale\", \"Stellantis\", \"Yamal\"); a raw material is no name. Ask it as soon as you know whom the thing happened to, before you think of a company yourself.",
        "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}
