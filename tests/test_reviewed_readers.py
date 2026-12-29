"""Found by the second look at the repairs of 29 December 2026 (readers, cards, newspaper): most of these failed before, the others guard a repaired line that no test noticed."""
import datetime as dt
import os
import threading
import time
import types

import pytest
from test_cards import ASK, FULL, Reader, Turns, desk as cards_desk, get, ready, said  # noqa: F401
from test_known_readers import BROKEN, DOWN, START, TEXT, Out, Service, api, booked, broke_after, fresh, next_day, paid, sse  # noqa: F401
from test_newspaper import NOW, desk as paper_desk, find, item, missions  # noqa: F401
from test_readers import desk as readers_desk  # noqa: F401

from tradebot import brain, budget, cards, config, db, ledger, llm, main, newspaper, readers

THREE = (("AAA", "Bridge"), ("BBB", "Harbour"), ("CCC", "Refinery"))


def three():
    ids = [cards.add(t, "short", FULL(what=f"{w} is closed since Monday"), "free") for t, w in THREE]
    cards.advance()
    return ids


def cfg(monkeypatch, **k):
    c = cards._cfg() | k
    monkeypatch.setattr(cards, "_cfg", lambda: c)


# ---------- the cards ----------

def test_a_first_reading_that_waits_needs_no_second_place_among_the_days_cards(cards_desk, monkeypatch):
    """The evening's run has the last places of the day. Its second reader fell into an outage: no place was left, nothing was read again, and the first reading was paid for in vain."""
    log = cards_desk | {"down": ["reader_card_b"]}
    monkeypatch.setattr(cards, "claude", lambda: Service(log))
    monkeypatch.setattr(readers, "refused", lambda: False)
    cfg(monkeypatch, max_per_day=3)
    ids = three()
    cards.read()
    assert paid(log) == ["reader_card_a"] and cards._room(cards._cfg()) == 0 and cards.refused()
    log["down"] = []
    main.readers_again()
    assert [get(i).status for i in ids] == ["traded"] * 3 and paid(log) == ["reader_card_a", "reader_card_b"]
    with db.session() as s:
        assert cards._today(s, "cards_used") == 3


def test_a_first_reading_that_waits_goes_before_livelier_cards(cards_desk, monkeypatch):
    log = cards_desk | {"down": ["reader_card_b"]}
    monkeypatch.setattr(cards, "claude", lambda: Service(log))
    cfg(monkeypatch, max_per_run=1)
    i = ready()
    cards.read()
    assert get(i).result.startswith(cards.HELD)
    j = cards.add("NEW.DE", "short", FULL(what="A harbour is closed since Monday"), "diary", 5)
    cards.advance()
    log["down"] = []
    cards.read()
    assert get(i).status == "traded" and get(j).status == "ready" and "reader_choice" not in paid(log)


def test_a_day_without_places_reads_no_new_card(cards_desk, monkeypatch):
    monkeypatch.setattr(cards, "claude", lambda: Reader(cards_desk))
    cfg(monkeypatch, max_per_day=0)
    i = ready()
    assert cards.read() == [] and get(i).status == "ready" and paid(cards_desk) == []


def test_a_card_that_was_cut_off_is_not_excused_by_an_outage_of_its_neighbours(cards_desk, monkeypatch):
    """The three together were refused, then two answered alone and the third was cut off, which is paid for. It was asked, and paid for, again every quarter of an hour."""
    ids = three()

    class Flicker(Reader):
        def parse(self, purpose, model, system, user, schema, **k):
            cases = [x.split()[0] for x in user.split("CASE ")[1:]]
            if len(cases) > 1:
                raise DOWN
            if cases == [f"C{ids[1]}"]:
                self.log["cut"] = self.log.get("cut", 0) + 1
                raise llm.CutShort("cut off")
            return super().parse(purpose, model, system, user, schema, **k)
    monkeypatch.setattr(cards, "claude", lambda: Flicker(cards_desk))
    cards.read()
    assert cards_desk["cut"] == 1 and get(ids[1]).result == cards.FAILED and not cards.refused()


def test_a_yes_that_could_not_be_completed_in_an_outage_is_no_end(cards_desk, monkeypatch):
    """The answer came back with a hole, and the service did not take the question that closes it: the card was filed for good as "an answer kept its holes"."""
    log = cards_desk | {"down": ["reader_card_a_again"]}

    class Holes(Service):
        def parse(self, purpose, *a, **k):
            self.by = {"reader_card_a": dict(should_happen="")} if self.log["down"] else {}
            return super().parse(purpose, *a, **k)
    monkeypatch.setattr(cards, "claude", lambda: Holes(log))
    monkeypatch.setattr(readers, "refused", lambda: False)
    i = ready()
    cards.read()
    assert get(i).status == "ready" and cards.refused()
    log["down"] = []
    main.readers_again()
    assert get(i).status == "traded"


def test_whoever_was_not_asked_alone_any_more_was_lost_with_the_outage(cards_desk, monkeypatch):
    """Cut off together, and then the service goes: two are refused alone, the third is not asked any more. None of them is blamed."""
    ids = three()

    class Going(Reader):
        def parse(self, purpose, model, system, user, schema, **k):
            raise llm.CutShort("cut off") if user.count("CASE ") > 1 else DOWN
    monkeypatch.setattr(cards, "claude", lambda: Going(cards_desk))
    cards.read()
    assert cards._down == {f"C{i}" for i in ids} and cards.refused() and [get(i).result for i in ids] == [""] * 3


def test_a_slow_try_does_not_begin_another_hour_and_a_half(cards_desk, monkeypatch):
    now, clock = db.utcnow(), [db.utcnow()]

    class Slow(Reader):
        def parse(self, *a, **k):
            clock[0] += dt.timedelta(minutes=self.log["slow"])
            raise DOWN
    monkeypatch.setattr(cards, "utcnow", lambda: clock[0])
    monkeypatch.setattr(cards, "claude", lambda: Slow(cards_desk))
    monkeypatch.setattr(readers, "refused", lambda: False)
    cards_desk["slow"] = 0
    ready()
    cards.read()
    clock[0], cards_desk["slow"] = now + dt.timedelta(minutes=85), 5
    main.readers_again()
    assert clock[0] > now + dt.timedelta(minutes=90) and not cards.refused()


def test_a_round_of_look_ups_in_the_same_minute_does_not_cost_the_try(cards_desk, monkeypatch):
    """The look-ups come every three minutes and the tries every fifteen: what meets once meets every time, and no card was ever read again."""
    log = cards_desk | {"down": ["reader_card"]}
    monkeypatch.setattr(cards, "claude", lambda: Service(log))
    monkeypatch.setattr(readers, "refused", lambda: False)
    i = ready()
    cards.read()
    log["down"] = []
    cards._busy.acquire()                                                        # a round of advance()
    threading.Timer(.3, cards._busy.release).start()
    main.readers_again()
    assert get(i).status == "traded"


def test_the_reading_after_an_answer_does_not_stand_as_the_one_before_it(cards_desk, monkeypatch):
    monkeypatch.setattr(brain, "claude", lambda: Turns(cards_desk, trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%", missing_fact=ASK, chance_it_turns=.3))
    monkeypatch.setattr(cards, "claude", brain.claude)
    i = ready()
    cards.read()
    with db.session() as s:
        s.get(db.Card, i).reads = []                                             # something joined the card while it waited: his first word was about another text (_join)
    broke_after(cards_desk, monkeypatch, "reader_card_a")
    said(i, answer="80% of the glue comes from Lemgo, https://cartonco.example/h1.pdf", looked_in="annual report")
    cards.advance()
    assert get(i).result.startswith(cards.HELD)
    monkeypatch.setattr(budget, "left", lambda g=None: 5.0)
    monkeypatch.setattr(cards, "claude", lambda: Reader(cards_desk))
    cards.read()
    assert get(i).status == "traded"
    with db.session() as s:
        assert all("before_answer" not in d.payload for d in s.scalars(db.select(db.Decision).where(db.Decision.kind == "card_read")))


# ---------- the readers' run ----------

def quiet(monkeypatch):
    monkeypatch.setattr(main.execution, "propose", lambda tid: None)
    monkeypatch.setattr(main.telegram, "announce_new_theses", lambda: None)
    monkeypatch.setattr(main.telegram, "announce_new_proposals", lambda: None)


@pytest.mark.parametrize("lost", [False, True])
def test_cards_that_were_read_are_not_lost_with_the_readers(monkeypatch, lost):
    """The outage hit the readers alone: the repeat read a second dozen of cards, and the evening's run had no places left."""
    quiet(monkeypatch)
    did = []
    monkeypatch.setattr(readers, "refused", lambda: True)
    monkeypatch.setattr(readers, "run", lambda: did.append("readers") or [])
    monkeypatch.setattr(cards, "refused", lambda: lost)
    monkeypatch.setattr(cards, "read", lambda: did.append("cards") or [])
    main.readers_again()
    assert did == ["readers"] + ["cards"] * lost
    main.readers_cycle()
    assert did[-2:] == ["readers", "cards"]                                      # an ordinary run always reads both


@pytest.mark.parametrize("words, again", [((DOWN, llm.CutShort("x"), llm.CutShort("x")), False), ((llm.CutShort("x"), DOWN, DOWN), True), ((DOWN, None, None), False)])
def test_the_last_word_of_the_service_decides_whether_a_run_was_lost(readers_desk, monkeypatch, words, again):
    """Refused once and then cut off twice is paid for: it was tried, and paid for, again every quarter of an hour."""
    n = threading.local()

    class Api:
        def parse(self, *a, **k):
            n.k = getattr(n, "k", -1) + 1
            if words[n.k % 3] is None:
                return readers.Reads(cases=[])                                   # it answers, and about none of our cases: paid for too
            raise words[n.k % 3]
    monkeypatch.setattr(readers, "claude", lambda: Api())
    monkeypatch.setattr(readers, "_missed", lambda: True)
    assert readers.run() == [] and readers.refused() is again
    with db.session() as s:
        assert (int(db.kv_get(s, f"readers_used:{readers.utcnow():%Y-%m-%d}", "0")) == 0) is again


# ---------- the newspaper ----------

@pytest.mark.parametrize("new, sent", [
    ("The strike is over", 1), ("It has reopened", 1), ("The Lemgo glue plant of CartonCo has reopened", 1), ("The fire has killed 40, not 12", 1), ("None of the bidders came", 1),
    ("The only glue plant of the north burned down", 0), ("The glue plant of Lemgo burned down, killing 12", 0), ("None: a new story", 0), ("Nothing new", 0), ("It is still the same", 0)])
def test_a_short_piece_of_news_about_an_old_find_is_news(paper_desk, monkeypatch, new, sent):
    """A follow-up of one or two words that count was measured with the old story behind it, so it was always a repeat; and so was one that names the old company and place again."""
    what = "The only glue plant of the north burned down in Lemgo, killing 12 in the fire"
    paper_desk["finds"] = [find(what=what)]
    newspaper.run()
    next_day(monkeypatch)
    paper_desk["finds"] = [find(what=what, follows=new)]
    assert newspaper.run() == sent


def test_what_is_no_news_does_not_stand_in_front_of_a_find(paper_desk):
    paper_desk["finds"] = [find(follows="None: a new story")]
    newspaper.run()
    (_, angle, brief, _), = missions()
    assert angle.startswith("CartonCo: The only") and "New in it" not in brief


def test_a_line_without_a_day_is_of_the_last_two_days(paper_desk):
    """That is what the reader is told of every line. One of three days ago had no day, and in a paper that begins before a failed day even one of five."""
    with db.session() as s:
        item(s, "news/x", "A bridge fell three days ago", published_at=NOW - dt.timedelta(hours=70))
        item(s, "news/x", "A bridge fell before the failed day", at=NOW - dt.timedelta(hours=60), published_at=NOW - dt.timedelta(hours=60 + 47))
        item(s, "news/x", "A bridge fell long ago", at=NOW - dt.timedelta(hours=60), published_at=NOW - dt.timedelta(hours=60 + 24 * 7))
        item(s, "news/x", "A bridge fell the day before yesterday", published_at=NOW - dt.timedelta(hours=40))
        item(s, "news/x", "A bridge will fall", published_at=NOW + dt.timedelta(days=30))
        item(s, "web/x", "A bridge without a date")
    assert "in the last two days, or on the day in [brackets]" in newspaper.SYSTEM
    text, _ = newspaper.paper(NOW - dt.timedelta(hours=72))
    assert "|[9 Jan] A bridge fell three" in text and "|[8 Jan] A bridge fell before" in text and "long ago" not in text
    assert "|A bridge fell the day" in text and "|A bridge will" in text and "|A bridge without" in text


# ---------- repaired lines that no test noticed when they were broken on purpose ----------

def test_a_first_reading_is_not_kept_for_a_text_that_grew_while_he_read(cards_desk, monkeypatch):
    i = ready()

    class Grows(Reader):
        def parse(self, purpose, *a, **k):
            out = super().parse(purpose, *a, **k)
            if purpose == "reader_card_a":
                cards.add("CART.DE", "short", FULL(what="The trade union of CartonCo calls its drivers out on strike"), "free", 5)
                monkeypatch.setattr(budget, "left", lambda g=None: 0.0)
            return out
    monkeypatch.setattr(cards, "claude", lambda: Grows(cards_desk))
    cards.read()
    assert paid(cards_desk) == ["reader_card_a"] and "strike" in str(get(i).boxes) and not get(i).reads and not get(i).result.startswith(cards.HELD)


def test_with_an_answer_the_later_reading_waits_and_not_the_one_before_it(cards_desk, monkeypatch):
    monkeypatch.setattr(brain, "claude", lambda: Turns(cards_desk, trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%", missing_fact=ASK, chance_it_turns=.3))
    monkeypatch.setattr(cards, "claude", brain.claude)
    i = ready()
    cards.read()
    broke_after(cards_desk, monkeypatch, "reader_card_a")
    said(i, answer="80% of the glue comes from Lemgo, https://cartonco.example/h1.pdf", looked_in="annual report")
    cards.advance()
    assert [r["trade"] for r in get(i).reads] == [False, True]
    monkeypatch.setattr(budget, "left", lambda g=None: 5.0)
    monkeypatch.setattr(cards, "claude", lambda: Reader(cards_desk))
    cards.read()
    assert get(i).status == "traded" and paid(cards_desk) == ["reader_card_a", "reader_card_a", "reader_card_b"]


def test_waiting_cards_too_are_read_only_as_far_as_the_run_goes(cards_desk, monkeypatch):
    log = cards_desk | {"down": ["reader_card_b"]}
    monkeypatch.setattr(cards, "claude", lambda: Service(log))
    ids = three()
    cards.read()
    log["down"] = []
    cfg(monkeypatch, max_per_run=2)
    cards.read()
    assert sorted(get(i).status for i in ids) == ["ready", "traded", "traded"]


def test_an_address_alone_behind_not_found_is_no_fact(cards_desk, monkeypatch):
    monkeypatch.setattr(brain, "claude", lambda: Reader(cards_desk, reader_card_a=dict(trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%", missing_fact=ASK, chance_it_turns=.3)))
    monkeypatch.setattr(cards, "claude", brain.claude)
    i = ready()
    cards.read()
    said(i, answer="Not found: the report at https://cartonco.example/2025/ar-120.pdf does not name the supplier", looked_in="annual report")
    cards.advance()
    assert get(i).boxes["answer"].startswith(cards.NOT_FOUND) and paid(cards_desk) == ["reader_card_a"]


def test_two_changes_of_the_settings_in_one_tick_of_the_clock_are_two(tmp_path, monkeypatch):
    f, now = tmp_path / "flow.yaml", time.time_ns()
    monkeypatch.setattr(config, "OVERRIDES_FILE", tmp_path / "data" / "o.json")
    s = types.SimpleNamespace(config_dir=tmp_path)
    for k in (1, 2):
        f.write_text(f"cards: {{max: {k}}}\n")
        os.utime(f, ns=(now, now))
        assert config.load_yaml("flow.yaml", s) == {"cards": {"max": k}}


def test_an_answer_that_broke_off_is_booked_on_the_key_that_paid(api):
    c, state = api
    c.clients, c._skip, c._rest = [object(), *c.clients], {0}, {0: time.time() + 900}
    state["body"] = sse(START, *TEXT, BROKEN)
    with pytest.raises(Exception, match="Overloaded"):
        c.parse("direct_paper", "claude-opus-5-6", "sys", "user", Out, max_tokens=32000)
    with db.session() as s:
        assert [u.key_index for u in s.scalars(db.select(db.ApiUsage))] == [1]


def test_a_settings_file_of_the_same_length_is_another_file(tmp_path, monkeypatch):
    """max_per_day 40 became 30: as long as before. Told apart by its time, and a file put in its place with the old time by its number."""
    f, g = tmp_path / "flow.yaml", tmp_path / "new.yaml"
    monkeypatch.setattr(config, "OVERRIDES_FILE", tmp_path / "data" / "o.json")
    s = types.SimpleNamespace(config_dir=tmp_path)
    see = lambda: config.load_yaml("flow.yaml", s)["cards"]["max"]
    for k, at in ((1, 1e9), (2, 1e9 + 10)):
        f.write_text(f"cards: {{max: {k}}}\n")
        os.utime(f, (at, at))
        assert see() == k
    g.write_text("cards: {max: 3}\n")
    os.utime(g, (1e9 + 10, 1e9 + 10))
    g.replace(f)
    assert see() == 3


def test_what_a_new_search_brings_up_from_before_the_paper_is_not_in_it(paper_desk):
    mark = {"reason": "older than this search"}
    with db.session() as s:
        item(s, "news/new", "A lock gate broke the day before", published_at=NOW - dt.timedelta(hours=40), triage=mark)
        item(s, "news/new", "A lock gate broke this night", published_at=NOW - dt.timedelta(hours=14), triage=mark)
        item(s, "news/new", "A lock gate was read by nobody", published_at=NOW - dt.timedelta(hours=40), triage={"reason": "x"})
    text, _ = newspaper.paper(NOW - dt.timedelta(hours=24))
    assert "the day before" not in text and "this night" in text and "by nobody" in text


def test_what_the_service_had_counted_itself_is_not_made_smaller(api):
    c, state = api
    state["body"] = sse(START, *TEXT, dict(type="message_delta", delta=dict(stop_reason=None, stop_sequence=None), usage=dict(output_tokens=30_000)), BROKEN)
    with pytest.raises(Exception, match="Overloaded"):
        c.parse("direct_paper", "claude-opus-5-6", "sys", "user", Out, max_tokens=32000)
    assert [b[2] for b in booked()] == [30_000]                                  # with the thinking, which nobody has seen


def test_a_find_whose_scout_is_still_out_was_not_dropped(paper_desk):
    newspaper.run()
    with db.session() as s:
        for status, finds, dropped in (("queued", None, False), ("running", None, False), ("done", [], True), ("done", [{"what": "x"}], False)):
            m = s.scalars(db.select(db.Mission)).one()
            m.status, m.dossier, m.created_at = status, finds if finds is None else {"finds": finds}, NOW
            s.commit()
            (_, line), = newspaper._known()
            assert line.endswith("(checked and dropped)") is dropped


def test_our_chance_without_its_nought_is_our_chance():
    assert ledger.event({"should": "A .7 chance of revenue rising by 12%", "p_happens": .7}) == "revenue rising by 12%"
