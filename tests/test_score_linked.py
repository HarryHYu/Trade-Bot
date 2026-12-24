import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import score_linked  # noqa: E402

OWN = [True] * 30 + [False] * 85


def test_the_rule_for_the_january_recount():
    """Fixed on 24 December 2026 (knowledge/replay/2026-12/linked.md): what it decides must not change once the ideas are known."""
    of = lambda right, n: [True] * right + [False] * (n - right)
    assert score_linked.verdict(of(1, 23), OWN) == "the size rule stays"
    assert score_linked.verdict(of(6, 25), OWN) == "the size rule goes"            # two points worse, enough cases
    assert score_linked.verdict(of(3, 12), OWN).startswith("open")                 # as good, but too few
    assert score_linked.verdict(of(1, 8), OWN).startswith("open")                  # worse, but may be chance
