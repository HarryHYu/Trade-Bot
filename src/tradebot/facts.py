"""Fact sheet for one idea, filled in by code before any model judges it. The December 2026 look-back found the same few
mistakes behind most wrong rejections: "already priced in" with no price check, "no terms disclosed" when nobody opened the
filing, the desk's own earlier notes forgotten, and share issues never compared with the shares outstanding. These are
look-ups, not judgement, so they are done here and handed over as facts."""
from __future__ import annotations

import datetime as dt
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from zoneinfo import ZoneInfo


from . import market
from .db import Item, Lead, Thesis, select, session, utcnow

log = logging.getLogger(__name__)
ITEMS = {"1.01": "material agreement", "1.02": "agreement ended", "1.03": "bankruptcy", "2.01": "acquisition or sale closed",
         "2.02": "results", "2.03": "new debt", "2.04": "debt triggered", "2.05": "restructuring", "2.06": "impairment",
         "3.01": "listing notice", "3.02": "unregistered share sale", "4.01": "auditor change", "4.02": "restatement",
         "5.01": "control change", "5.02": "officer or director change", "5.07": "shareholder vote", "7.01": "investor update",
         "8.01": "other event"}


def dated(first: dt.datetime | None) -> str:
    """For every prompt that judges news: feeds serve old articles as if they were new, and a model without dates believes them."""
    now = utcnow()
    said = f"Now: {now:%d %B %Y, %H:%M} UTC. "
    if first is None:
        return said + "When the news was first published is not known: find out before calling it new."
    days = (now - first).days
    return said + f"The news was first published {first:%d %B %Y, %H:%M} UTC" + (f", {days} days ago." if days > 1 else ".")


def px(x: float) -> str:
    """A price in four figures, from 10,000 on in full: Seoul, Jakarta and Saigon came to the readers as "5.83e+04"."""
    return f"{x:.0f}" if abs(x) >= 9999.5 else f"{x:.4g}"


def day_of(ticker: str, at: dt.datetime) -> dt.date:
    """The day of a session on its own exchange. Sydney opens at 23:00 UTC of the day before, so its Monday was called a Sunday."""
    from . import ledger
    return max(at.date(), ledger.session_day(ticker, at))


def reaction(ticker: str, since: dt.datetime | None, b: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Last close before the news, price now, and how many full sessions have closed since on the stock's own exchange."""
    from .simbroker import _exchange, market_open
    b = b if b is not None else market.bars(ticker, "3mo")
    if len(b) < 7:
        return {}
    out: dict[str, Any] = {"now": b[-1]["c"], "d5": (b[-1]["c"] / b[-6]["c"] - 1) * 100}
    if since is None:
        return out
    ex = _exchange(ticker)

    def closed_at(x: dict[str, Any]) -> dt.datetime:
        if ex is None:
            return x["t"] + dt.timedelta(days=1)
        tz = ZoneInfo(ex[0])
        day = x["t"].replace(tzinfo=dt.UTC).astimezone(tz).date()
        return dt.datetime.combine(day, ex[2], tz).astimezone(dt.UTC).replace(tzinfo=None)
    done = [x for x in b if closed_at(x) <= utcnow() and not (x is b[-1] and market_open(ticker) and closed_at(x) > utcnow())]
    before = [x for x in done if closed_at(x) <= since]
    if not before:
        return out | {"older": since.date().isoformat()}
    # A session the news landed in the middle of does not count as a full one.
    full = [x for x in done if x["t"] >= since]
    return out | {"before": before[-1]["c"], "before_day": day_of(ticker, before[-1]["t"]).isoformat(), "full_sessions": len(full),
                  "move": (b[-1]["c"] / before[-1]["c"] - 1) * 100}


def after_hours(ticker: str) -> str | None:
    """Latest trade outside regular hours, when there is one: a move can be over before the next session opens."""
    if "." in ticker or "=" in ticker or "-" in ticker or ticker.startswith("^"):
        return None
    try:
        r = market.chart(ticker, range="1d", interval="5m", includePrePost="true")
        c = [(t, x) for t, x in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if x]
        reg, last = r["meta"]["regularMarketPrice"], c[-1]
        start, end = (r["meta"]["currentTradingPeriod"]["regular"][k] for k in ("start", "end"))
        if start <= last[0] < end:
            return None
        return f"latest trade outside regular hours {last[1]:.4g} ({(last[1] / reg - 1) * 100:+.1f}% on the regular price)"
    except Exception:
        return None


def reaction_line(r: dict[str, Any]) -> str:
    if not r:
        return "price: no data"
    if "before" not in r:
        return f"price {px(r['now'])}, 5d {r['d5']:+.1f}%" + (f"; the news of {r['older']} is older than the prices looked at (three months at most)" if "older" in r else "")
    n = r["full_sessions"]
    return (f"last close before the news {px(r['before'])} ({r['before_day']}), now {px(r['now'])} ({r['move']:+.1f}%), "
            + (f"{n} full session{'s' if n != 1 else ''} since" if n else "no full session has traded since, so it cannot be called priced in yet"))


def desk_notes(ticker: str, days: int = 30, n: int = 6) -> list[str]:
    """What the desk itself already said about this name, newest first."""
    from . import ledger
    cut = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    rows = [r for r in ledger.load("leads") if r["ticker"] == ticker and r["flagged"] >= cut]
    out = []
    for r in sorted(rows, key=lambda r: r["flagged"], reverse=True)[:n]:
        what = f"rejected by {r.get('stage')}: {r.get('reason', '')[:150]}" if r["stance"] == "rejected" else r["stance"].replace("_", " ")
        out.append(f"{r['flagged']} {what} | idea: {r['idea'][:140]}")
    return out


def filings(ticker: str, days: int = 45, n: int = 12) -> list[str]:
    """The company's own SEC filings, newest first, with what each item number means. Empty for non-US names."""
    from .datatools import cik_for
    from .filings import _get
    import json
    try:
        rec = json.loads(_get(f"https://data.sec.gov/submissions/CIK{cik_for(ticker):010d}.json"))["filings"]["recent"]
        if not rec["form"]:
            raise LookupError("an empty list")
    except Exception as e:
        return [] if str(e).startswith("No SEC CIK") else ["could not be looked up just now, so nothing is known about them"]
    cut, out = (dt.date.today() - dt.timedelta(days=days)).isoformat(), []
    items = rec.get("items") or [""] * len(rec["form"])
    for i, form in enumerate(rec["form"]):
        if rec["filingDate"][i] < cut or len(out) >= n:
            break
        if form in ("4", "3", "5", "144", "13F-HR", "424B2", "FWP"):
            continue
        what = ", ".join(ITEMS[x] for x in items[i].split(",") if x in ITEMS)
        out.append(f"{rec['filingDate'][i]} {form}{f' ({what})' if what else ''}")
    return out


def shares_outstanding(ticker: str) -> str | None:
    from .datatools import cik_for
    from .filings import _get
    import json
    try:
        d = json.loads(_get(f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik_for(ticker):010d}/dei/EntityCommonStockSharesOutstanding.json"))
        x = max(d["units"]["shares"], key=lambda v: (v["end"], v.get("filed", "")))
        if x["end"] < (dt.date.today() - dt.timedelta(days=400)).isoformat():
            return None   # companies with several share classes stopped filing this number years ago (Visa's is from 2010)
        return f"{x['val'] / 1e6:,.1f}M shares outstanding on {x['end']} (cover of the {x['form']})"
    except Exception:
        return None


def too_wild(ticker: str) -> str | None:
    """A share that swings by half its price in two days loses its buyers money, whatever the story (knowledge/replay/2026-12/too_wild.md). Counted in US shares only."""
    from .config import load_yaml
    c = load_yaml("strategy.yaml").get("no_long_too_wild") or {}
    if not c or "." in ticker:
        return None
    from .readers import _done
    from .risk import atr_pct
    b = _done(market.bars(ticker, "6mo"), ticker)
    if len(b) < 21:
        return None
    rng = 200 * atr_pct(b)
    large = b[-1]["c"] >= 5 and sum(x["c"] * x["v"] for x in b[-20:]) / 20 >= 2e7
    if rng < c["range_pct_large" if large else "range_pct"]:
        return None
    return f"its range over two normal days is {rng:.0f}% of its price: such stocks then lost their buyers {'5 to 9' if large else '7'}% against the market in ten sessions, two times in three (since 2018)"


def no_buy(ticker: str) -> list[str]:
    """Every tested reason why nobody here buys this stock now. One look-up that fails does not hide the others."""
    from . import cash, hkunlock, newshares, scan
    out = []
    for f in (newshares.flag, scan.flag, cash.flag, hkunlock.flag, too_wild):
        try:
            if why := f(ticker):
                out.append(why)
        except Exception as e:
            log.warning("%s check failed for %s: %s", f.__module__, ticker, type(e).__name__)
    return out


def sheet(ticker: str, since: dt.datetime | None) -> str:
    """The full sheet for the research model."""
    L = [f"FACT SHEET {ticker} (looked up by code, not by a model)"]
    try:
        L.append("- " + reaction_line(reaction(ticker, since)))
    except Exception:
        L.append("- price: no data")
    L += [f"- WARNING, this desk does not buy it now: {x}" for x in no_buy(ticker)]
    ah = after_hours(ticker)
    if ah:
        L.append(f"- {ah}")
    so = shares_outstanding(ticker)
    if so:
        L.append(f"- {so}")
    f = filings(ticker)
    L.append("- company filings in the last 45 days: " + ("; ".join(f) if f else "none found on EDGAR (or not a US filer)"))
    d = desk_notes(ticker)
    L.append("- what this desk said before:" + ("".join(f"\n    {x}" for x in d) if d else " nothing in 30 days"))
    return "\n".join(L)


def brief(rows: list[tuple[str, dt.datetime | None]], seconds: float = 60) -> dict[tuple[str, dt.datetime | None], str]:
    """One line per flag for the shortlist, keyed by (ticker, time of its news): reaction since then and the desk's last word."""
    import time
    end = time.monotonic() + seconds

    times: dict[str, set[dt.datetime | None]] = {}
    for tk, since in rows:
        times.setdefault(tk, set()).add(since)

    def one(tk: str) -> dict[tuple[str, dt.datetime | None], str]:
        if time.monotonic() > end:
            return {}
        try:
            b = market.bars(tk, "3mo")
        except Exception:
            b = []
        d, no = desk_notes(tk, 14, 1), no_buy(tk)
        out = {}
        for since in times[tk]:
            try:
                line = reaction_line(reaction(tk, since, b))
            except Exception:
                line = "price: no data"
            out[tk, since] = line + (f" | desk before: {d[0]}" if d else "") + (f" | WARNING, this desk does not buy it now: {no[0]}" if no else "")
        return out
    with ThreadPoolExecutor(6) as ex:
        return {k: v for part in ex.map(one, times) for k, v in part.items()}


def new_since(ticker: str, when: dt.datetime) -> str | None:
    """A company or regulator document on this ticker that arrived after `when`: reason enough to look at it again."""
    with session() as db:
        for it in db.scalars(select(Item).where(Item.source.like("sec/%"), Item.observed_at > when).order_by(Item.id.desc())):
            if (it.meta or {}).get("ticker") == ticker and it.text and not it.meta.get("rule_only"):
                return it.title or it.source
    return None


def last_look(ticker: str, since: dt.datetime) -> dt.datetime | None:
    """When a senior model last ruled on this ticker."""
    with session() as db:
        t = db.scalar(select(Thesis.opened_at).where(Thesis.ticker == ticker, Thesis.opened_at >= since).order_by(Thesis.opened_at.desc()))
        d = [x.resolved_at for x in db.scalars(select(Lead).where(Lead.status == "dismissed", Lead.resolved_at >= since))
             if ticker in [y.upper() for y in (x.tickers or [])]]
    return max([x for x in [t, *d] if x], default=None)
