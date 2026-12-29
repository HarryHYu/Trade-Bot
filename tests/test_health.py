import datetime as dt
import hashlib
from pathlib import Path

import pytest

from tradebot import config, db, health, telegram


@pytest.fixture(autouse=True)
def desk(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/t.db")
    (tmp_path / "config").mkdir()
    for n in ("risk", "strategy", "sources"):
        (tmp_path / "config" / f"{n}.yaml").write_text("a: 1\nb: {c: 2, d: 3}\nclosed: []\nrobots_not_asked: []\n")
    monkeypatch.setattr(config, "OVERRIDES_FILE", tmp_path / "data" / "o.json")
    monkeypatch.setattr(config, "_good", {})
    monkeypatch.setattr(config, "broken_yaml", {})
    monkeypatch.setattr(config.get_settings(), "config_dir", tmp_path / "config")
    monkeypatch.setattr(health, "_behind", lambda: [])
    monkeypatch.setattr(health, "disk_free_gb", lambda: 40.0)
    return tmp_path


def test_each_problem_is_told_once_a_day(monkeypatch):
    sent = []
    monkeypatch.setattr(telegram, "send", lambda text, **k: sent.append(text) or True)
    assert health.check() == {} and not sent
    monkeypatch.setattr(health, "disk_free_gb", lambda: 1.2)
    monkeypatch.setattr(health, "_behind", lambda: ["src/tradebot/main.py"])
    health.check(); health.check()
    assert len(sent) == 1 and "1.2 GB" in sent[0]                      # the update has only just come out
    later = db.utcnow() + dt.timedelta(hours=2)
    monkeypatch.setattr(health, "utcnow", lambda: later)
    health.check(); health.check()
    assert len(sent) == 2 and "main.py" in sent[1] and "GB" not in sent[1]


def test_a_botched_settings_file_does_not_stop_the_stops(desk):
    assert config.load_yaml("strategy.yaml")["a"] == 1
    (desk / "config" / "strategy.yaml").write_text("<<<<<<< Updated\na: 1\n=======\na: 2\n>>>>>>> Stashed\n")
    assert config.load_yaml("strategy.yaml")["b"] == {"c": 2, "d": 3}
    config._good.clear()                                              # and after a restart too
    assert config.load_yaml("strategy.yaml")["a"] == 1 and "last good copy" in health.problems()["strategy.yaml"]


def test_rules_changed_in_chat_keep_their_kind_and_let_updates_through(desk):
    assert config.set_rule("strategy", "a", "2.5") == (1, 2.5)
    for bad in ("much", -3, float("nan")):
        with pytest.raises(ValueError):
            config.set_rule("strategy", "a", bad)
    config.set_rule("strategy", "b", {"c": 9, "d": 3})
    (desk / "config" / "strategy.yaml").write_text("a: 7\nb: {c: 2, d: 4}\n")       # an update from the repository
    assert config.load_yaml("strategy.yaml") == {"a": 2.5, "b": {"c": 9, "d": 4}}


def test_the_comparison_with_the_repository_reads_git_hashes(desk, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(config.get_settings(), "config_dir", desk / "config")
    sha = lambda b: hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()
    tree = [{"path": f"src/tradebot/{f.name}", "type": "blob", "sha": sha(f.read_bytes())} for f in Path(health.__file__).parent.glob("*.py")]
    tree += [{"path": f"config/{f.name}", "type": "blob", "sha": sha(f.read_bytes())} for f in (desk / "config").glob("*.yaml")]
    monkeypatch.setattr(health.httpx, "get", lambda *a, **k: type("R", (), {"json": lambda s: {"tree": tree}, "raise_for_status": lambda s: None})())
    assert health._behind() == []
    tree[0]["sha"] = "0" * 40
    assert health._behind() == [tree[0]["path"]]


def test_a_changed_rule_file_is_told_once_a_week(monkeypatch):
    sent, day = [], [0]
    monkeypatch.setattr(telegram, "send", lambda text, **k: sent.append(text) or True)
    monkeypatch.setattr(health, "problems", lambda: {"config": "a file differs", "news": "no news"})
    now = db.utcnow()
    monkeypatch.setattr(health, "utcnow", lambda: now + dt.timedelta(days=day[0], minutes=day[0]))
    for day[0] in range(8):
        health.check()
    assert sum("differs" in x for x in sent) == 2 and sum("no news" in x for x in sent) == 8


def test_a_disk_at_the_limit_is_told_once_a_day(monkeypatch):
    sent, free = [], [2.9, 3.1] * 20
    monkeypatch.setattr(telegram, "send", lambda text, **k: sent.append(text) or True)
    monkeypatch.setattr(health, "disk_free_gb", lambda: free.pop())
    for _ in range(40):
        health.check()
    assert len(sent) == 1


def test_a_number_inside_a_section_stays_a_number(desk):
    config.set_rule("strategy", "b", {"c": "8", "d": 3})
    assert config.load_yaml("strategy.yaml")["b"] == {"c": 8, "d": 3}
    with pytest.raises(ValueError):
        config.set_rule("strategy", "b", {"c": "many"})
