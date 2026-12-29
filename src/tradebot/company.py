"""The ruler: how big is this company, what is one percent of it, and what has the price done. For any stock in the world, by name or symbol.

Scouts had nothing of the kind until 28 December 2026. Of their first 313 finds 118 named no stock and 63 of 141 in one day had no size, and 43 of the 96 answers the
readers gave said "too small for this company": true, odd facts, handed over for the first big name on the way, where they come to a tenth of a percent of a year's sales."""
from __future__ import annotations

import datetime as dt
import json
import re
import time
import unicodedata
from typing import Any

import httpx

from . import market

UA = {"User-Agent": "Mozilla/5.0"}
FACTS = {"trailingOperatingRevenue": "sales of twelve months", "annualOperatingRevenue": "sales of the year", "trailingNetIncome": "net profit of twelve months", "annualNetIncome": "net profit of the year",
         "quarterlyCashCashEquivalentsAndShortTermInvestments": "cash", "quarterlyTotalDebt": "debt", "quarterlyOrdinarySharesNumber": "shares", "annualOrdinarySharesNumber": "shares"}
# Second listings of the same share, where hardly anything trades.
_SIDE = re.compile(r"\.(?:F|SG|DU|HM|MU|BE|HA|VI|XC|XD|XA|IL|NE|BA|MX|SA|TI|PR)$")
_SYMBOL = re.compile(r"\^?[A-Z0-9]{1,10}(?:[.\-][A-Z0-9]{1,4})?")


# What says nothing about which company it is.
_FORM = set("""inc incorporated ltd limited plc corp corporation co company group groupe holding holdings the sa ag nv se spa ab asa oyj as kgaa gmbh llc lp trust and of public bhd tbk pt pjsc qpsc
kk class ordinary shares adr ads stock listed aktiengesellschaft aktiebolag koninklijke publ international de del di da do des du la le el""".split())
_kept: dict[str, tuple[float, Any]] = {}


def _get(path: str, **params: Any) -> Any:
    """Remembered for half a day: a dozen scouts measure the same companies, and Yahoo refuses whoever asks too fast."""
    key = path + json.dumps(params if "period1" not in params else {"type": params["type"]}, sort_keys=True)
    hit = _kept.get(key)
    if hit and time.time() - hit[0] < 43200:
        return hit[1]
    why = ""
    for n in range(4):
        if n:
            time.sleep(1.5 * n)
        try:
            r = httpx.get(f"https://{market.HOSTS[n % 2]}.finance.yahoo.com{path}", params=params, headers=UA, timeout=15)
            if r.status_code == 200:
                if len(_kept) > 3000:
                    _kept.clear()
                _kept[key] = (time.time(), r.json())
                return _kept[key][1]
            why = f"answer {r.status_code}"
            if r.status_code == 404:
                break
        except Exception as e:
            why = type(e).__name__
    raise LookupError(f"Yahoo gave no answer ({why})")


def find(name: str) -> list[dict[str, str]]:
    """Listed companies and funds of that name, the main listing first."""
    q = _get("/v1/finance/search", q=" ".join(name.split())[:80], quotesCount=8, newsCount=0).get("quotes") or []
    out = [{"symbol": x["symbol"], "name": x.get("longname") or x.get("shortname") or "", "where": x.get("exchDisp") or x.get("exchange") or ""}
           for x in q if x.get("symbol") and x.get("quoteType") in ("EQUITY", "ETF")]
    funds = {x["symbol"] for x in q if x.get("quoteType") == "ETF"} if not re.search(r"(?i)\b(etf|fund|trust|index)\b", name) else set()
    want = _key(name)
    # A share before a fund, then the name with the fewest words that nobody said ("BASE" is BASE, Inc., not the Invesco DB Base Metals Fund), then the main listing.
    odd = lambda x: 0 if x["symbol"].split(".")[0] == name.strip() else min(len(_key(x["name"]) - want), 3) if want and want <= _key(x["name"]) else 1 if x is out[0] else 4
    return sorted(out, key=lambda x: (x["symbol"] in funds, bool(_SIDE.search(x["symbol"])) + ("OTC" in x["where"].upper()), odd(x)))


def _key(name: str) -> set[str]:
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))        # "Nestle" is Nestlé
    return {w for w in re.findall(r"[^\W_]+", plain.lower().replace("'s", "")) if w not in _FORM and (len(w) > 1 or w.isdigit())}


def symbol_for(text: str) -> str:
    """The Yahoo symbol of a company that somebody named in words, or of a bare foreign code. Rather none than another company's: every word of the name has to be in the name Yahoo has for it."""
    said = " ".join(re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", text or "").split())[:80]
    said = {"aramco": "Saudi Arabian Oil", "saudi aramco": "Saudi Arabian Oil"}.get(said.lower(), said)
    said = re.sub(r"^(\d{4,6})\.[A-Z]{1,3}$", r"\1", said)                 # 243070.KS is in the other half of Seoul, 243070.KQ
    key, want = _key, _key(said)
    if not want:
        return ""
    try:
        rows = find(said)
    except LookupError:
        return ""
    if re.fullmatch(r"\d{4,6}", said):
        same = {x["symbol"] for x in rows if x["symbol"].split(".")[0] == said}
        return same.pop() if len(same) == 1 else ""
    if len(max(want, key=len)) < 4:
        return ""
    brand = lambda x: any(want == key(b) for b in re.findall(r"\(([^)]+)\)", x["name"]))                 # "Nakilat" is Qatar Gas Transport Company Limited (Nakilat)
    more = [(0 if brand(x) else len(key(x["name"]) - want), x["symbol"]) for x in rows if want <= key(x["name"])]        # "Vopak" is Koninklijke Vopak, not Aegis Vopak Terminals
    more = [x for x in more if x[0] <= 1]
    return min(more, key=lambda x: x[0] + 2 * bool(_SIDE.search(x[1])))[1] if more else ""             # Société Générale in Paris, not in Hanover


def reported(symbol: str) -> dict[str, dict[str, Any]]:
    """The latest reported figure of each kind, with its day and its currency. Empty for a fund, and for what Yahoo does not have."""
    now = int(time.time())
    out: dict[str, dict[str, Any]] = {}
    for x in (_get(f"/ws/fundamentals-timeseries/v1/finance/timeseries/{symbol}", type=",".join(FACTS), period1=now - 3 * 365 * 86400, period2=now)
              .get("timeseries") or {}).get("result") or []:
        kind = (x.get("meta") or {}).get("type", [""])[0]
        rows = [y for y in x.get(kind) or [] if y and (y.get("reportedValue") or {}).get("raw") is not None]
        if kind in FACTS and rows:
            y = max(rows, key=lambda y: y["asOfDate"])
            out[kind] = {"value": float(y["reportedValue"]["raw"]), "day": y["asOfDate"], "cur": y.get("currencyCode") or ""}
    for new, old in (("trailingOperatingRevenue", "annualOperatingRevenue"), ("trailingNetIncome", "annualNetIncome"), ("quarterlyOrdinarySharesNumber", "annualOrdinarySharesNumber")):
        if new in out and old in out:
            out.pop(old if out[new]["day"] >= out[old]["day"] else new)
    return out


_rates: dict[str, tuple[float, float]] = {}
_MINOR = {"GBp": ("GBP", .01), "GBX": ("GBP", .01), "pence": ("GBP", .01), "ZAc": ("ZAR", .01), "ILA": ("ILS", .01)}
_MONEY = {"$": "USD", "us$": "USD", "dollar": "USD", "dollars": "USD", "€": "EUR", "euro": "EUR", "euros": "EUR", "£": "GBP", "pound": "GBP", "pounds": "GBP", "yen": "JPY", "rmb": "CNY", "yuan": "CNY",
          "renminbi": "CNY", "won": "KRW", "₩": "KRW", "hk$": "HKD", "nt$": "TWD", "a$": "AUD", "c$": "CAD", "s$": "SGD", "r$": "BRL", "₹": "INR", "rupee": "INR", "rupees": "INR", "rupiah": "IDR", "zloty": "PLN"}


def rate(cur: str) -> float:
    """Dollars for one unit of a currency."""
    if cur == "USD":
        return 1.0
    hit = _rates.get(cur)
    if not hit or time.time() - hit[0] > 3600:
        hit = _rates[cur] = (time.time(), market.dollars_for(cur, lambda s: market.chart(s, range="1d")))
    return hit[1]


def money(x: float) -> str:
    for n, unit in ((1e9, "billion"), (1e6, "million")):
        if abs(x) >= n:
            return f"${x / n:,.{2 if abs(x) < 10 * n else 1 if abs(x) < 100 * n else 0}f} {unit}"
    return f"${x:,.0f}"


def _days(symbol: str, back: str) -> list[dict[str, Any]]:
    """Daily prices under the day of their own exchange: Sydney opens at 23:00 UTC of the day before."""
    from zoneinfo import ZoneInfo

    from .simbroker import _exchange
    tz = ZoneInfo((_exchange(symbol) or ("UTC",))[0])
    return [x | {"t": max(x["t"], x["t"].replace(tzinfo=dt.UTC).astimezone(tz).replace(tzinfo=None))} for x in market.bars(symbol, back)]


def size(symbol: str) -> dict[str, Any]:
    """In dollars: value, sales, profit, cash, debt, with their days. `value` is left out where the count of shares and the price do not belong together."""
    from .simbroker import fx_to_usd
    b = _days(symbol, "3mo")
    try:
        got = reported(symbol)
    except LookupError:                       # the price alone is still worth having
        got = {}
    out: dict[str, Any] = {"price": b[-1]["c"] * fx_to_usd(symbol), "bars": b}
    for kind, x in got.items():
        if "Shares" in kind:
            abroad = "." not in symbol and x["cur"] not in ("", "USD")         # one US share of a foreign company often stands for several of its own, or for a part of one
            out["shares" if not abroad else "home_shares"] = x["value"]
            if not abroad:
                out["value"] = x["value"] * out["price"]
        else:
            key = "sales" if "Revenue" in kind else "profit" if "Income" in kind else "debt" if "Debt" in kind else "cash"
            out[key], out[key + "_day"], out[key + "_kind"] = x["value"] * rate(x["cur"] or "USD"), x["day"], FACTS[kind]
    if out.get("sales", 0) > 100 * out.get("value", 1e18):        # Berkshire's count of shares is in shares of the dear kind: worth "$838 million" with sales of 370 billion
        out.pop("value")
    return out


def short(symbol: str, since: dt.date | None = None) -> str:
    """The same in one line, for whoever compares many."""
    s = size(symbol)
    c, L = [x["c"] for x in s["bars"]], [f"worth {money(s['value'])}" if s.get("value") else "value not known"]
    L += [f"yearly sales {money(s['sales'])}"] if s.get("sales") else []
    L += [f"net profit {money(s['profit'])}"] if "profit" in s else []
    L += [f"price {(c[-1] / c[-6] - 1) * 100:+.0f}% in 5 sessions"] if len(c) > 5 else []
    before = [x["c"] for x in s["bars"] if since and x["t"].date() < since]
    L += [f"{(c[-1] / before[-1] - 1) * 100:+.1f}% since the news"] if before else []
    return ", ".join(L)


def company(name_or_symbol: str, since: str = "", amount_usd: float | None = None, currency: str = "") -> str:
    """What the tool answers. `amount_usd`: the money at stake, set against sales, value and a day's trading; in another `currency` if one is named."""
    from .readers import quote
    asked, found = " ".join((name_or_symbol or "").split()), []
    if " " in asked and len(m := re.findall(r"(?<![\w.])[A-Z0-9]{2,10}\.[A-Z]{1,3}(?![\w.])", asked)) == 1:        # "TYM 002900.KS"
        asked = m[0]
    symbol = asked.upper() if _SYMBOL.fullmatch(asked.upper()) and (asked.isupper() or "." in asked or any(ch.isdigit() for ch in asked)) else ""
    if symbol:
        for symbol in dict.fromkeys((symbol, re.sub(r"\.([A-Z])$", r"-\1", symbol))):      # BRK.B is BRK-B at Yahoo
            try:
                market.bars(symbol, "5d")
                break
            except LookupError:                  # no such symbol, or nothing trades under it ("BMW" is BMW.DE): then it is a name
                pass
        else:
            symbol = ""
    if not symbol:
        try:
            found = find(asked)
        except LookupError as e:
            return f"{e}. That says nothing about {asked}: ask again later, or give its Yahoo symbol"
        if not found and _SYMBOL.fullmatch(asked):
            return json.dumps({"asked": asked, "answer": "no prices under this symbol now and no company of that name. That may be a fault of the source: ask again later, or give the full name"})
        if not found:
            return json.dumps({"asked": asked, "answer": "no listed company or fund of that name. It may be private, or listed under its parent's name: look up who owns it"})
        symbol = found[0]["symbol"]
    s = size(symbol)
    b, L = s["bars"], [f"{symbol}: {market.name(symbol)}"]
    say = [f"market value {money(s['value'])}" if s.get("value") else "market value not known" + (": a US share of a foreign company, ask for the listing at home" if s.get("home_shares") else "")]
    say += [f"{s[k + '_kind']} {money(s[k])} (to {s[k + '_day']})" for k in ("sales", "profit", "cash", "debt") if k in s]
    L.append("; ".join(say))
    one = [f"1% of its {w} is {money(s[k] / 100)}" for k, w in (("sales", "yearly sales"), ("value", "market value")) if s.get(k, 0) > 0]
    if one:
        L.append("; ".join(one))
    try:
        q = quote(symbol)
    except Exception:
        q = False                                # not asked, which is not the same as "too little trading"
    if amount_usd:
        cur, usd = (currency or "USD").strip(), abs(float(amount_usd))
        cur, per = _MINOR.get(cur) or (_MONEY.get(cur.lower().rstrip("."), cur.upper()), 1.0)
        try:
            usd *= per * (rate(cur) if re.fullmatch(r"[A-Z]{3}", cur) else 1 / 0)
        except Exception:
            L.append(f"no exchange rate for {cur}: give the amount in dollars, or the currency as three letters (EUR, JPY, GBP)")
        else:
            part = [f"{x:.0f}% of its {w}" if (x := 100 * usd / s[k]) >= 10 else f"{x:.2g}% of its {w}" for k, w in (("sales", "yearly sales"), ("value", "market value")) if s.get(k, 0) > 0]
            part += [f"{d:.0f} days of its ordinary trading" if (d := usd / q[1]["dv"]) >= 10 else f"{d:.2g} days of its ordinary trading"] if q else []
            if part:
                L.append((f"{abs(float(amount_usd)) * per:,.0f} {cur} = " if cur != "USD" else "") + f"{money(usd)} is " + ", ".join(part))
    c = [x["c"] for x in b]
    back = lambda n: f"{(c[-1] / c[-1 - n] - 1) * 100:+.1f}% in {n} session{'s' if n > 1 else ''}" if len(c) > n else ""
    L.append(f"price {c[-1]:.4g} on {b[-1]['t']:%Y-%m-%d}: " + ", ".join(x for x in map(back, (1, 5, 20, 60)) if x))
    if since:
        try:
            day = dt.date.fromisoformat(since[:10])
            old = b if b[0]["t"].date() < day else _days(symbol, "2y")
            before = [x for x in old if x["t"].date() < day]
            L.append(f"{since[:10]} is further back than the prices looked at" if not before else f"no price yet from {since[:10]} or later: the last one is of {b[-1]['t']:%Y-%m-%d}" if before[-1] is b[-1] else
                     f"since the last close before {since[:10]}: {(c[-1] / before[-1]['c'] - 1) * 100:+.1f}% (close of {before[-1]['t']:{'%d %b' if old is b else '%d %b %Y'}} to {b[-1]['t']:%d %b})")
        except LookupError:
            L.append(f"no older prices came: nothing is known about the move since {since[:10]}")
        except ValueError:
            L.append("since: give a day as YYYY-MM-DD")
    if q is not False:
        L.append(f"trades {money(q[1]['dv'])} a day, an ordinary day moves it {q[1]['swing']:.1f}%" if q else "too little trading, too low a price or too short a history for the desk to buy it: name it all the same, and walk one step further, to who pays it, supplies it or competes with it and can be traded")
    if len(found) > 1:
        L.append("others of that name: " + "; ".join(f"{x['symbol']} {x['name']} ({x['where']})" for x in found[1:5]))
    return "\n".join(L)


TOOL = {"name": "company", "description": "The ruler. For any listed company in the world, by name or Yahoo symbol: its symbol, market value, yearly sales, profit, cash and debt in dollars, what 1% of it is, what the "
        "price has done, and whether the desk can trade it. Give amount_usd (the money of ONE year: divide a contract over ten years by ten) to have it set against its sales, its value and a day of its trading (an amount in another money: add currency, e.g. EUR), and since (YYYY-MM-DD) for the move since the news. Costs nothing: use it "
        "for every company on the way, to find the one that is hit hardest for its size.",
        "input_schema": {"type": "object", "properties": {"name_or_symbol": {"type": "string"}, "since": {"type": "string"}, "amount_usd": {"type": "number"}, "currency": {"type": "string"}}, "required": ["name_or_symbol"]}}
