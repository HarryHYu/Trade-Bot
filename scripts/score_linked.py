"""Do ideas about a linked company come true less often than ideas about the company in the news? Rule: knowledge/replay/2026-12/linked.md

usage: LEDGER_DIR=<ledger> score_linked.py <labels.json> [first day]
labels.json: {"<lead id>|<ticker>|<day>": ["<first sorter>", "<second sorter>"], ...}. December 2026 used own, other, theme, unclear;
from January 2027 "other" is split into tied (supplier, customer, lender, landlord, owner, partner) and rival."""
import collections
import json
import math
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tradebot import ledger  # noqa: E402


def fisher(a: int, b: int, c: int, d: int) -> float:
    """Two-sided, for the table right/wrong by group."""
    n, r, k = a + b + c + d, a + b, a + c
    p = lambda x: math.comb(r, x) * math.comb(n - r, k - x) / math.comb(n, k)
    return min(1, sum(p(x) for x in range(max(0, k - (n - r)), min(r, k) + 1) if p(x) <= p(a) * (1 + 1e-9)))


def verdict(link: list[bool], own: list[bool]) -> str:
    """The rule fixed on 24 December 2026, before the ideas it judges were flagged."""
    gap = sum(link) / len(link) - sum(own) / len(own)
    if gap <= -.15 and fisher(sum(link), len(link) - sum(link), sum(own), len(own) - sum(own)) < .05:
        return "the size rule stays"
    if gap >= -.05 and len(link) >= 20:
        return "the size rule goes"
    return "open: the size rule stays as a precaution, count again in a month"


def main() -> None:
    labels, start = json.loads(Path(sys.argv[1]).read_text()), sys.argv[2] if len(sys.argv) > 2 else ""
    print(f"{len(labels)} ideas, sorted alike {sum(a == b for a, b in labels.values()) / len(labels):.0%}")
    kind = {k: a for k, (a, b) in labels.items() if a == b}
    first: dict = {}
    for x in sorted(ledger.load("leads"), key=lambda x: x["flagged"]):
        k = kind.get(f"{x['id']}|{x['ticker']}|{x['flagged']}")
        if k and x["flagged"] >= start:
            side = ledger.sign_of(x) * (-1 if x["stance"] == "rejected" else 1)      # the way the idea leaned, not the way we went
            first.setdefault((x["ticker"], side), (k, side, x))
    true, ahead, edge = (collections.defaultdict(list) for _ in range(3))
    for k, side, x in first.values():
        ok = ledger.came_true(x["judgement"]) if x.get("judgement") else None
        if ok is not None:
            true[k].append(ok)
            ahead[k].append(ok and not (x["judgement"].get("notes") or "").startswith("[right but already priced]"))
        if side and x.get("final"):
            edge[k, side].append((x["final"]["move"] - x["final"]["bench"]) * side)
    for k in ("own", "tied", "rival", "other", "theme"):
        if r := true[k]:
            print(f"{k:6s} reason came true {sum(r)} of {len(r)} ({sum(r) / len(r):.0%}), before the price had it {sum(ahead[k])} ({sum(ahead[k]) / len(r):.0%})", end="")
            for s, name in ((-1, "shorts"), (1, "longs")):
                if v := edge[k, s]:
                    print(f" | {name} {len(v)}: typical {st.median(v):+.1%}, won {sum(e > 0 for e in v) / len(v):.0%}", end="")
            print()
    for k in ("tied", "rival", "other"):
        if ahead[k] and ahead["own"]:
            o, w = ahead[k], ahead["own"]
            print(f"{k} against own, before the price had it: {(sum(o) / len(o) - sum(w) / len(w)) * 100:+.0f} points, p {fisher(sum(o), len(o) - sum(o), sum(w), len(w) - sum(w)):.3f}"
                  + (f" -> {verdict(o, w)}" if k == "tied" else ""))


if __name__ == "__main__":
    main()
