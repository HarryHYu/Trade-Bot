"""Do ideas about a linked company beat ideas about the company in the headline? Rule: knowledge/replay/2026-12/linked.md
usage: LEDGER_DIR=<ledger> score_linked.py <key.json> <first sorter, two files> <second sorter, two files>"""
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


def main() -> None:
    key = json.loads(Path(sys.argv[1]).read_text())
    read = lambda files: dict(ln.split()[:2] for f in files for ln in Path(f).read_text().splitlines() if len(ln.split()) >= 2)
    a, b = read(sys.argv[2:4]), read(sys.argv[4:6])
    both = [k for k in key if k in a and k in b]
    print(f"{len(key)} ideas, sorted by both {len(both)}, alike {sum(a[k] == b[k] for k in both) / len(both):.0%}")
    print("pairs", collections.Counter((a[k], b[k]) for k in both).most_common(12))
    kind = {key[k]: a[k] for k in both if a[k] == b[k]}
    first: dict = {}
    for x in sorted((x for x in ledger.load("leads") if x["id"] in kind), key=lambda x: x["flagged"]):
        side = ledger.sign_of(x) * (-1 if x["stance"] == "rejected" else 1)      # the way the idea leaned, not the way we went
        first.setdefault((x["ticker"], side), (kind[x["id"]], side, x))
    right = collections.defaultdict(list)
    edge = collections.defaultdict(list)
    for k, side, x in first.values():
        ok = ledger.came_true(x["judgement"]) if x.get("judgement") else None
        if ok is not None:
            right[k].append(ok)
        if side and x.get("final"):
            f = x["final"]
            edge[k, side].append((f["move"] - f["bench"]) * side)
            edge[k, 0].append((f["move"] - f["bench"]) * side)
    for k in ("own", "other", "theme"):
        r = right[k]
        print(f"{k:6s} reason right {sum(r)} of {len(r)} ({sum(r) / max(1, len(r)):.0%})", end="")
        for s, name in ((0, "all"), (-1, "shorts"), (1, "longs")):
            if v := edge[k, s]:
                print(f" | {name} {len(v)}: typical {st.median(v):+.1%}, average {st.mean(v):+.1%}, won {sum(e > 0 for e in v) / len(v):.0%}", end="")
        print()
    o, w = right["other"], right["own"]
    print(f"other against own: {sum(o) / len(o) - sum(w) / len(w):+.0%} points, p {fisher(sum(o), len(o) - sum(o), sum(w), len(w) - sum(w)):.3f}")


if __name__ == "__main__":
    main()
