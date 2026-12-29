"""Review A of the release of 29 December 2026: one missing fact, and the second reader only after a yes."""
import datetime as dt

from sqlalchemy import select

from test_cards import ASK, DAY, FULL, Reader, Turns, desk, get, ready, said  # noqa: F401
from tradebot import budget, cards, db, evaluate, explore

NO = dict(trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%")


def _use(monkeypatch, reader):
    monkeypatch.setattr(cards, "claude", lambda: reader)


def _rounds(i, n):
    """So many rounds of advance(), three minutes apart."""
    for _ in range(n):
        cards.advance()
        with db.session() as s:
            x = s.get(db.Card, i)
            x.updated_at = x.updated_at - dt.timedelta(minutes=3)


def _used():
    with db.session() as s:
        return cards._today(s, "cards_used")


def test_the_last_card_of_the_day_still_gets_its_second_reader(desk, monkeypatch):
    _use(monkeypatch, Reader(desk))
    i = ready()
    with db.session() as s:
        cards._count(s, "cards_used", cards._cfg()["max_per_day"] - 1)
    cards.read()
    assert [p for p, _ in desk["calls"]] == ["reader_card_a", "reader_card_b"] and get(i).status == "traded"


class Down:
    def __init__(self, only=""):
        self.calls, self.only = [], only

    def parse(self, purpose, *a, **k):
        self.calls.append(purpose)
        raise RuntimeError("529 overloaded")


def test_an_outage_does_not_use_up_the_days_cards_every_three_minutes(desk, monkeypatch):
    _use(monkeypatch, Turns(desk, **NO, missing_fact=ASK, chance_it_turns=.3))
    i = ready()
    cards.read()
    said(i, answer="No second supplier: note 14, 28 February 2026, https://cartonco.example/ar.pdf", looked_in="annual report")
    was, down = _used(), Down()
    _use(monkeypatch, down)
    _rounds(i, 20)                                   # an hour without the API
    assert _used() == was and len(down.calls) <= 8 and get(i).status == "ready"
    _use(monkeypatch, Reader(desk))
    cards.read()                                     # the ordinary run takes it all the same
    assert get(i).status == "traded"


def test_a_second_reader_who_fails_does_not_have_the_first_one_paid_every_three_minutes(desk, monkeypatch):
    class Half(Turns):
        def parse(self, purpose, *a, **k):
            if purpose.startswith("reader_card_b"):
                raise RuntimeError("refused")
            return super().parse(purpose, *a, **k)
    _use(monkeypatch, Half(desk, **NO, missing_fact=ASK, chance_it_turns=.3))
    i = ready()
    cards.read()
    said(i, answer="No second supplier: note 14, 28 February 2026, https://cartonco.example/ar.pdf", looked_in="annual report")
    _rounds(i, 20)
    assert sum(p == "reader_card_a" for p, _ in desk["calls"]) <= 5          # the reading that asked, and four tries


def test_an_answered_card_takes_no_second_place_among_the_days_cards(desk, monkeypatch):
    _use(monkeypatch, Turns(desk, **NO, missing_fact=ASK, chance_it_turns=.3))
    i = ready()
    cards.read()
    with db.session() as s:
        cards._count(s, "cards_used", cards._cfg()["max_per_day"] - 1)               # it was the last of the day
    said(i, answer="No second supplier: note 14, 28 February 2026, https://cartonco.example/ar.pdf", looked_in="annual report")
    cards.advance()
    assert get(i).status == "traded" and _used() == cards._cfg()["max_per_day"]


def test_what_came_in_while_the_question_was_looked_up_is_read(desk, monkeypatch):
    _use(monkeypatch, Reader(desk, reader_card_a=dict(NO, missing_fact=ASK, chance_it_turns=.3)))
    i = ready()
    cards.read()
    assert cards.add("CART.DE", "short", FULL(what="Workers voted to strike from Monday at both Polish mills"), "event") == i
    said(i, answer="not found", looked_in="annual report 2025")
    cards.advance()
    assert [p for p, _ in desk["calls"]] == ["reader_card_a", "reader_card_a"]        # the text is another one now


def test_a_word_kept_from_before_does_not_blame_other_cards_for_an_outage(desk, monkeypatch):
    _use(monkeypatch, Reader(desk, reader_card_a=dict(NO, missing_fact=ASK, chance_it_turns=.3)))
    a = ready()
    b = cards.add("GLUE.MI", "long", FULL(what="Italian rival gains orders after a flood at another mill"), "link", 3)
    cards.advance()
    cards.read()
    said(a, answer="not found", looked_in="annual report 2025")
    said(b, answer="It has one: note 14, 28 February 2026, https://glue.example/ar.pdf", looked_in="annual report")
    _use(monkeypatch, Down())
    cards.advance()
    assert get(a).status == "read" and get(b).status == "ready" and get(b).result != cards.FAILED


def test_a_card_that_was_read_once_is_not_filed_as_never_read(desk, monkeypatch):
    _use(monkeypatch, Reader(desk, reader_card_a=dict(NO, missing_fact=ASK, chance_it_turns=.3)))
    i = ready()
    cards.read()
    with db.session() as s:
        s.get(db.Card, i).created_at = db.utcnow() - dt.timedelta(hours=49)          # it was read on its last hours and waited for the scout
    monkeypatch.setattr(budget, "left", lambda g=None: 0.0)                          # and the readers' money of the day is spent
    said(i, answer="not found", looked_in="annual report 2025")
    cards.advance()
    cards.advance()
    monkeypatch.setattr(budget, "left", lambda g=None: 5.0)                          # midnight
    cards.read()
    assert get(i).status == "read" and desk["rejects"][-1][2] == "cards" and len(desk["calls"]) == 1


def test_nobody_is_promised_a_look_up_that_does_not_come(desk, monkeypatch):
    forms = {}

    class Sees(Reader):
        def parse(self, purpose, model, system, user, schema, **k):
            forms[purpose] = schema.model_json_schema()
            return super().parse(purpose, model, system, user, schema, **k)
    _use(monkeypatch, Sees(desk))
    ready()
    cards.read()
    assert "you get the case again" in str(forms["reader_card_a"]) and "you get the case again" not in str(forms["reader_card_b"])


def test_whoever_fills_in_the_answer_knows_the_question(desk, monkeypatch):
    _use(monkeypatch, Reader(desk, reader_card_a=dict(NO, missing_fact=ASK, chance_it_turns=.3)))
    i, seen = ready(), []
    cards.read()

    class Scout:
        def agent(self, purpose, model, system, task, *a, **k):
            seen.append(task)
            return "Note 14 names one supplier only. The report is of 28 February 2026. Note 41: 22% of sales."

        def parse(self, purpose, model, system, notes, form, **k):
            seen.append(system + notes + str(form.model_json_schema()))
            return form(answer="one supplier only", looked_in="annual report")
    monkeypatch.setattr(explore, "claude", Scout)
    explore.run_mission(get(i).lookup_id)
    assert ASK in seen[0] and ASK in seen[1] and "Today is" not in seen[1]


def test_the_way_to_the_money_is_that_of_its_own_company():
    x = evaluate.Passed(ticker="SPR", lean="short", idea="Spirit Aero loses fuselage orders because Boeing cuts the 737 rate", reason="size not given", kind="size_missing")
    d = {"findings": [{"fact": "Boeing cuts the 737 rate, fuselage orders at Spirit fall", "source": "https://x.example/a", "date": "2026-12-28"}],
         "affected": ["Boeing: builds fewer 737", "SPR: 60% of its sales are fuselage orders for the 737"]}
    assert evaluate._from_dossier(d, x)["link"].startswith("SPR:")
    assert "link" not in evaluate._from_dossier({"findings": [], "affected": ["MYR.AX: competitor gains share"]}, x.model_copy(update={"ticker": "M", "idea": "Macy's shuts stores"}))


def test_the_directors_headlines_are_found_by_their_time(tmp_path):
    from sqlalchemy.dialects import sqlite
    seen = []
    db.init_db(f"sqlite:///{tmp_path}/c.db")
    from sqlalchemy import event
    hook = lambda conn, cur, sql, args, *_: seen.append((sql, args)) if "items.triaged IS 1" in sql and "items.triage " in sql else None
    event.listen(db._engine, "before_cursor_execute", hook)
    explore._context()
    sql, args = seen[0]
    with db.session() as s:
        plan = str(s.connection().exec_driver_sql("EXPLAIN QUERY PLAN " + sql, args).all())
    assert "rowid>" in plan or "ix_items_observed_at (observed_at>" in plan and "ix_items_triaged (triaged=?)'" not in plan, plan         # not every item that was ever read
