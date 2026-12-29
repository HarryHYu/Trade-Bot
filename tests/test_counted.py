"""The table of everything the desk has counted, and who gets to see it."""
import re
from pathlib import Path

import pytest

from tradebot import brain, cards, explore, knowledge
from tradebot.config import load_yaml

ROOT = Path(__file__).parent.parent
ROWS = load_yaml("counted.yaml")["counted"]


def test_every_line_can_be_checked():
    assert len(ROWS) > 50 and len({r["id"] for r in ROWS}) == len(ROWS)
    reports = {p.name for p in (ROOT / "knowledge").rglob("*.md")}
    for r in ROWS:
        assert r["sure"] in knowledge.SURE and (r["n"] is None or r["n"] > 0) and re.search(r"\d", r["then"]) or r["sure"] == "nothing", r["id"]
        assert r["report"] in reports, f"{r['id']}: nobody can look this up"
        assert len(r["event"]) < 200 and len(r["then"]) < 260, r["id"]


def test_the_readers_and_the_research_see_the_table_the_scouts_do_not():
    table = knowledge.counted()
    assert table.count("\n") == len(ROWS) and table.split("\n")[1].startswith(ROWS[0]["id"] + ": ") and "None cases" not in table and "[[" not in table
    assert knowledge.with_counts(cards.READ_SYSTEM).startswith(cards.READ_SYSTEM) and knowledge.with_counts("x").endswith(table)
    assert not any("WHAT WE COUNTED" in str(v) for m in (explore,) for k, v in vars(m).items() if k.isupper())        # they are to find what nobody has counted yet
    assert "WHAT WE COUNTED" in next(q["ask"] for q in cards.questions("counted") if q["key"] == "before")


@pytest.mark.parametrize("content", ["", "counted: []\n", "counted: [nonsense, {id: a}]\n"])
def test_without_the_table_everything_goes_on(monkeypatch, content):
    import yaml
    monkeypatch.setattr(knowledge, "load_yaml", lambda name: yaml.safe_load(content) or {})
    assert knowledge.counted() == "" and knowledge.with_counts("the prompt") == "the prompt"


def test_what_all_lines_say_together_stands_above_them():
    head = knowledge.counted().split("\n")[0]
    said = load_yaml("counted.yaml")["in_short"]
    assert 1 <= len(said) <= 5 and all(t in head for t in said) and len(head) < 1300


def test_a_line_without_a_number_of_cases_does_not_invent_one(monkeypatch):
    monkeypatch.setattr(knowledge, "load_yaml", lambda name: {"counted": [{"id": "rain", "event": "It  rains", "then": "Fell\n 2%", "n": None, "sure": "odd"}, {"id": "b_b", "event": "b", "then": "c", "n": 4, "sure": "solid"}]})
    assert knowledge.counted().split("\n")[1:] == ["rain: It rains -> Fell 2% [not proven]", "b_b: b -> c [4 cases, tested twice]"]
    assert brain.with_counts is knowledge.with_counts
