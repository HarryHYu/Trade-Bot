import datetime as dt
import importlib.util
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location("kind_rank", Path(__file__).parents[1] / "scripts" / "kind_rank.py")
kind_rank = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kind_rank)


def test_an_idea_is_ranked_among_stocks_that_swing_as_much():
    days = [(dt.date(2026, 8, 3) + dt.timedelta(days=i)).isoformat() for i in range(60)]
    wild = np.where(np.arange(60) % 2, 10.0, 10.5)
    C = np.tile(wild, (22, 1))
    C[:, 41:] *= np.linspace(.6, 1.02, 22)[:, None]             # twenty-two wild stocks; the first falls the most
    calm = np.tile(np.where(np.arange(60) % 2, 10.0, 10.05), (30, 1))
    calm[:, 41:] *= .5                                          # calm ones that fall more must not count
    names = [f"W{i}" for i in range(22)] + [f"C{i}" for i in range(30)]
    lead = lambda t, stance, **k: dict(ticker=t, stance=stance, flagged=days[40], source="opus", **k)
    rows = kind_rank.rank([lead("W0", "watch_short"), lead("W0", "rejected", implied="long", stage="sonnet"), lead("W1", "watch"), lead("NONE", "short"),
                           lead("W5", "short") | {"flagged": days[-3]}], names, days, np.vstack([C, calm]))
    assert [(r["ticker"], r["side"], r["kept"], r["source"], r["rank"]) for r in rows] == [("W0", -1, True, "opus", 100), ("W0", 1, False, "sonnet", 0)]


def test_a_stock_is_in_one_group_only():
    row = lambda t, day, kept, source="opus": dict(ticker=t, day=f"2026-12-{day:02d}", kept=kept, source=source)
    got = kind_rank.once([row("A", 1, True), row("B", 1, True), row("D", 1, True), row("A", 3, False), row("D", 3, False, "sonnet"), row("B", 9, False), row("C", 9, False), row("C", 10, True)])
    assert {r["ticker"]: r["kept"] for r in got} == {"A": False, "B": True, "C": True, "D": True}          # D: Sonnet only turned down what we had already
