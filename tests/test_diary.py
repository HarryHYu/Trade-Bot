"""Decisions with a date: each goes out once, on its day, with our rule, and what it brings is read first."""
import datetime as dt
import json

import pytest

from tradebot import cards, db, diary, explore, page
from test_cards import FULL, desk  # noqa: F401
from test_explore import Fake

NOW = dt.datetime(2027, 1, 5, 12, 5)
LIST = """diary:
  - {id: later, day: 2027-02-01, title: Later, rule: r}
  - {id: eggs, day: 2027-01-05, title: Eggs, tickers: [CALM], ask: "What do eggs cost?", rule: Short below 90 cents, known: They fell}
  - {id: noon, day: 2027-01-05, at: "18:00", title: Evening, ask: a, rule: r}
  - {id: gone, day: 2027-01-01, title: Too late, ask: a, rule: r}
  - {id: hand, day: 2027-01-05, title: By hand, rule: r, who: hand}
  - {id: broken, title: No day}
"""


@pytest.fixture
def book(desk, tmp_path, monkeypatch):  # noqa: F811
    (tmp_path / "diary.yaml").write_text(LIST)
    s = explore.get_settings().model_copy(update={"knowledge_dir": tmp_path, "explorer_concurrency": 1})
    monkeypatch.setattr(diary, "get_settings", lambda: s)
    monkeypatch.setattr(explore, "get_settings", lambda: s)
    monkeypatch.setattr(diary, "utcnow", lambda: NOW)
    return desk


def missions():
    with db.session() as s:
        return s.scalars(db.select(db.Mission).order_by(db.Mission.id)).all()


def test_each_goes_out_once_on_its_day_and_again_only_if_it_broke_off(book):
    assert [e["id"] for e in diary.entries()] == ["gone", "eggs", "hand", "noon", "later"]
    assert diary.run() == 1 and diary.run() == 0
    m = missions()[0]
    assert m.kind == "diary" and m.angle == "Diary: Eggs" and "Short below 90 cents" in m.brief and "They fell" in m.brief and "CALM" in m.brief
    for left in (1, 1, 0):                        # three times at most
        with db.session() as s:
            s.scalars(db.select(db.Mission).order_by(db.Mission.id.desc())).first().status = "failed"
        assert diary.run() == left
    assert len(missions()) == 3


def test_an_outage_on_the_day_does_not_lose_it(book, monkeypatch):
    monkeypatch.setattr(diary, "utcnow", lambda: NOW + dt.timedelta(days=1, hours=20))
    assert diary.run() == 2                       # eggs and the evening one
    monkeypatch.setattr(diary, "utcnow", lambda: NOW + dt.timedelta(days=20))
    assert diary.run() == 0


def test_a_standing_search_goes_out_every_week(book, tmp_path, monkeypatch):
    (tmp_path / "diary.yaml").write_text('diary:\n  - {id: supply, day: 2026-12-29, every: 7, title: New shares, ask: "Who?", rule: Fifteen days}\n')
    assert [e["id"] for e in diary.entries()] == ["supply-2027-01-05", "supply-2027-01-12"]
    assert diary.run() == 1 and diary.run() == 0
    assert missions()[0].brief.startswith("STANDING SEARCH. Who?") and diary.rule_of(missions()[0].id).endswith("Fifteen days")
    ahead, past = diary.shown()
    assert [e["id"] for e in ahead] == ["supply-2027-01-12"] and [e["id"] for e, _ in past] == ["supply-2027-01-05"]
    for days, sent in ((3, 0), (7, 1), (11, 0), (14, 1)):         # nothing in between, nor late; the next one on its day
        monkeypatch.setattr(diary, "utcnow", lambda days=days: NOW + dt.timedelta(days=days))
        assert diary.run() == sent
    monkeypatch.setattr(diary, "utcnow", lambda: dt.datetime(2026, 12, 20))
    assert [e["id"] for e in diary.entries()] == ["supply-2026-12-29", "supply-2027-01-05"] and diary.run() == 0


def test_it_is_dispatched_first_and_its_find_brings_our_rule_to_the_readers(book, monkeypatch):
    diary.run()
    with db.session() as s:
        s.add(db.Mission(angle="newer", kind="lookup", brief="b", seeds=["size"]))
        s.add(db.Mission(angle="newest", kind="theme", brief="b", seeds=[]))
    sent = []
    monkeypatch.setattr(explore, "allowance_left", lambda: 1.0)
    monkeypatch.setattr(explore, "_pool", type("P", (), {"submit": lambda self, f, i: sent.append(i)})())
    assert explore.dispatch() == 1 and sent == [1]
    find = dict(FULL(what="Eggs cost 30 cents a dozen in New York, Cal-Maine reports tomorrow"), ticker="CALM", direction="short", guess="short", surprise=2)
    seen = {}

    class Scout(Fake):
        def agent(self, purpose, model, system, user, tools, run_tool, **kw):
            seen.update(system=system, user=user)
            return super().agent(purpose, model, system, user, tools, run_tool, **kw)

        def parse(self, purpose, model, system, user, schema, **kw):
            seen["parse"] = system
            return schema(summary="Our rule is met", findings=[], affected=[], surprises=[], unverified=[], follow_up_angles=[], interest=5, finds=[find])
    monkeypatch.setattr(explore, "claude", lambda: Scout())
    explore.run_mission(1)
    assert "Never bend the rule" in seen["system"] and "OUR RULE, written beforehand: Short below 90 cents" in seen["user"] and "there is no find about it" in seen["parse"]
    with db.session() as s:
        c = s.scalars(db.select(db.Card)).one()
        assert c.via == "diary" and c.ticker == "CALM" and any("OUR OWN RULE" in x and "90 cents" in x for x in c.boxes["also"])
        livelier = db.Card(ticker="X", lean="long", via="free", surprise=5, boxes=FULL())
        s.add(livelier)
        s.flush()
        assert cards._choose([livelier, c], 2)[0] is c
        s.expunge_all()
    monkeypatch.setattr(cards, "_measure", lambda c: {})
    monkeypatch.setattr(cards, "claude", lambda: type("R", (), {"parse": lambda self, *a, **k: cards.Choice(order=[2, 1])})())
    with db.session() as s:
        rows = s.scalars(db.select(db.Card)).all()
        assert [x.via for x in cards._choose(rows, 1)] == ["diary", "free"]


def test_the_page_shows_what_comes_and_what_came(book, monkeypatch):
    diary.run()
    with db.session() as s:
        s.get(db.Mission, 1).status, s.get(db.Mission, 1).dossier = "done", {"summary": "Not met: eggs cost 1.20"}
    text = "\n".join(page._diary())
    assert "**5 Jan**: Evening" in text and "**1 Feb**: Later" in text and "Not met: eggs cost 1.20" in text and "nobody went" in text and "to be judged by hand" in text


def test_the_real_list_is_complete():
    import yaml
    from pathlib import Path
    raw = yaml.safe_load((Path(__file__).parent.parent / "knowledge" / "diary.yaml").read_text())["diary"]
    ids = [e["id"] for e in raw]
    assert len(ids) == len(set(ids)) and all(len(i) <= 50 for i in ids) and len(raw) >= 20
    for e in raw:
        assert isinstance(e["day"], dt.date) and e["title"] and e["rule"] and e.get("who", "bot") in ("bot", "hand") and (e.get("ask") or e.get("who") == "hand"), e["id"]
        assert set(e) <= {"id", "day", "at", "days", "who", "title", "tickers", "ask", "rule", "known", "every"}, e["id"]
    assert len(json.dumps(raw, default=str)) < 60000
