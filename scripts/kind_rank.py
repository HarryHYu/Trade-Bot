"""Are our ideas better than other stocks of the same kind on the same day? For the review sessions; the bot does not use it.

    git show origin/desk-feed:feed/ledger/leads.json > /tmp/leads.json && uv run python scripts/kind_rank.py /tmp/leads.json

Every US idea with a direction whose ten sessions are over is ranked among all US common stocks with a daily swing within a quarter of its own
and a price within a factor of three: 50% is chance. "Right against the S&P 500" says little: in December 2026 it called 68% of our shorts right
when most stocks of that kind were falling (knowledge/replay/2026-12/control.md). Takes about three minutes, mostly slow requests to Yahoo."""
import datetime as dt
import json
import statistics as st
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import httpx
import numpy as np

from tradebot import scan

SESSIONS, SWING, PRICE, PEERS = 10, 1.25, 3, 10
SIDE = {"long": 1, "watch_long": 1, "short": -1, "watch_short": -1}


def closes(symbols: list[str], span: str = "6mo") -> dict[str, dict[str, float]]:
    def one(chunk: list[str]) -> dict[str, dict[str, float]]:
        for attempt in range(4):
            time.sleep(.25 + 3 * attempt)
            try:
                r = httpx.get("https://query1.finance.yahoo.com/v8/finance/spark", params={"symbols": ",".join(chunk), "range": span, "interval": "1d"}, headers=scan.UA, timeout=30)
                if r.status_code == 404:
                    return {}
                r.raise_for_status()
                return {s: {dt.datetime.fromtimestamp(t, scan.NY).date().isoformat(): c for t, c in zip(d.get("timestamp") or [], d.get("close") or []) if c} for s, d in r.json().items()}
            except Exception:
                continue
        print("no answer for", " ".join(chunk[:3]), "...", file=sys.stderr)
        return {}
    with ThreadPoolExecutor(2) as ex:
        return {k: v for d in ex.map(one, [symbols[i:i + 20] for i in range(0, len(symbols), 20)]) for k, v in d.items()}


def table(px: dict[str, dict[str, float]]) -> tuple[list[str], list[str], np.ndarray]:
    days = sorted(d for d, n in _count(px).items() if n > len(px) / 2)
    names = sorted(px)
    return names, days, np.array([[px[s].get(d, np.nan) for d in days] for s in names])


def _count(px):
    n = defaultdict(int)
    for v in px.values():
        for d in v:
            n[d] += 1
    return n


def rank(leads: list[dict], names: list[str], days: list[str], C: np.ndarray) -> list[dict]:
    at, R, out, seen = {s: i for i, s in enumerate(names)}, C[:, 1:] / C[:, :-1] - 1, [], {}
    for lead in sorted(leads, key=lambda x: x["flagged"]):
        kept = lead["stance"] != "rejected"
        side = SIDE.get(lead["stance"], 0) if kept else SIDE.get(lead.get("implied") or "", 0)
        i, j = at.get(lead["ticker"]), max((k for k, d in enumerate(days) if d <= lead["flagged"]), default=-1)      # from the close of the day it was flagged
        if not side or i is None or j < 30 or j + SESSIONS >= len(days):
            continue
        if j not in seen:
            seen[j] = np.nanstd(R[:, max(j - 60, 0):j], axis=1), C[:, j + SESSIONS] / C[:, j] - 1
        swing, after = seen[j]
        peers = np.isfinite(after) & (swing > swing[i] / SWING) & (swing < swing[i] * SWING) & (C[:, j] > C[i, j] / PRICE) & (C[:, j] < C[i, j] * PRICE)
        peers[i] = False
        if np.isfinite(after[i]) and peers.sum() >= PEERS:
            out.append(dict(ticker=lead["ticker"], side=side, kept=kept, day=lead["flagged"], source=(lead.get("stage") or lead.get("source", "manual")) + (f" from {lead['via']}" if lead.get("via") else ""),
                            own=side * after[i] * 100, kind=side * float(np.median(after[peers])) * 100, rank=float((side * after[i] > side * after[peers]).mean()) * 100))
    return out


def once(rows: list[dict]) -> list[dict]:
    """Each stock in one group only: its first idea, and whether Opus or the limits threw it out within three days. Otherwise a stock picked today and thrown out next week counts for
    both sides. Sonnet turning down the same idea again, because the desk has it already, does not count."""
    first: dict[str, dict] = {}
    for r in rows:                                                              # in the order of their days
        f = first.setdefault(r["ticker"], dict(r))
        if (dt.date.fromisoformat(r["day"]) - dt.date.fromisoformat(f["day"])).days <= 3 and (r["kept"] or r["source"] in ("claude_code", "opus", "risk")):
            f["kept"] = r["kept"]
    return list(first.values())


def show(name: str, rows: list[dict], least: int = 8) -> None:
    first = list({r["ticker"]: r for r in reversed(rows)}.values())             # one case per stock: the first time
    if len(first) < least:
        return
    weeks = defaultdict(list)
    for r in first:
        weeks[dt.date.fromisoformat(r["day"]).isocalendar()[:2]].append(r["rank"] - 50)
    m, sums = st.mean(r["rank"] for r in first), [sum(v) - len(v) * (st.mean(r["rank"] for r in first) - 50) for v in weeks.values()]
    t = (m - 50) / ((sum(x * x for x in sums) * len(sums) / (len(sums) - 1)) ** .5 / len(first)) if len(sums) > 3 and any(sums) else None      # the cases of a week count as one group
    print(f"{name:40s} {len(first):4d} stocks in {len(weeks):2d} weeks | ours typical {st.median(r['own'] for r in first):+6.1f}% | their kind {st.median(r['kind'] for r in first):+6.1f}% | "
          f"rank {m:3.0f}%" + (f", t {t:+.1f}" if t is not None else " (too few weeks for a t)"))


def main() -> None:
    names, days, C = table(closes(sorted(set(scan.universe()))))
    print(f"{len(names)} stocks, {days[0]} to {days[-1]}. 50% = chance")
    with np.errstate(all="ignore"):
        rows = rank(json.load(open(sys.argv[1])), names, days, C)
    for side, word in ((-1, "shorts"), (1, "longs")):
        mine = [r for r in rows if r["side"] == side]
        show(f"all {word}", mine)
        for kept, did in ((True, "kept"), (False, "thrown away")):
            show(f"{word} {did}, each stock once", [r for r in once(mine) if r["kept"] == kept])
        for kept, did in ((True, "kept by"), (False, "thrown away by")):
            for src in sorted({r["source"] for r in mine if r["kept"] == kept}):
                show(f"{word} {did} {src}", [r for r in mine if r["kept"] == kept and r["source"] == src])


if __name__ == "__main__":
    main()
