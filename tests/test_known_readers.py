"""Faults that earlier reviews had written down and left: a run lost in an outage, a reading paid for twice, an answer that broke off and was not booked, a fact thrown away behind "not found", a "not
again" list without days, a file parsed again and again, and our own chance in front of the outsider."""
import datetime as dt
import json
import types

import anthropic
import httpx2
import pytest
import yaml
from pydantic import BaseModel
from test_cards import ASK, FULL, Reader, Turns, desk as cards_desk, get, ready, said  # noqa: F401
from test_newspaper import NOW, desk as paper_desk, find, item  # noqa: F401
from test_readers import desk as readers_desk  # noqa: F401

from tradebot import brain, budget, cards, config, db, ledger, llm, main, newspaper, readers

DOWN = llm.KeysRejected("the service takes no question")


@pytest.fixture(autouse=True)
def fresh():
    readers._down.clear(), cards._down.clear(), cards._since.clear()


class Service(Reader):
    """Takes no question whose purpose begins with one of `log["down"]`."""
    def parse(self, purpose, *a, **k):
        if purpose.startswith(tuple(self.log["down"])):
            self.log["refused"] = self.log.get("refused", 0) + 1
            raise DOWN
        return super().parse(purpose, *a, **k)


def paid(log):
    return [p for p, _ in log["calls"]]


# ---------- 1: a run that falls into an outage ----------

def test_a_run_of_the_readers_lost_in_an_outage_is_tried_again_until_the_end(readers_desk, monkeypatch):
    clock, good, up = [dt.datetime(2026, 12, 24, 13, 40)], readers.claude(), []

    class Api:
        def parse(self, *a, **k):
            if not up:
                raise DOWN
            return good.parse(*a, **k)
    monkeypatch.setattr(readers, "utcnow", lambda: clock[0])
    monkeypatch.setattr(readers, "claude", lambda: Api())
    monkeypatch.setattr(main.execution, "propose", lambda tid: None)
    monkeypatch.setattr(main.telegram, "announce_new_theses", lambda: None)
    monkeypatch.setattr(main.telegram, "announce_new_proposals", lambda: None)
    monkeypatch.setattr(cards, "read", lambda: [])
    assert not readers.refused() and readers.run() == [] and readers.refused()
    with db.session() as s:
        assert db.kv_get(s, "readers_used:2026-12-24", "0") == "0"               # nobody has read anything: the day's places are all there
    clock[0] += dt.timedelta(minutes=91)
    assert not readers.refused()
    clock[0] -= dt.timedelta(minutes=80)
    up.append(1)
    main.readers_again()
    n = len(readers_desk["calls"])
    assert n and not readers.refused()
    main.readers_again()
    assert len(readers_desk["calls"]) == n                                       # once it has been read it is over


def test_a_paid_failure_of_the_readers_is_not_repeated_every_quarter_of_an_hour(readers_desk, monkeypatch):
    class CutOff:
        def parse(self, *a, **k):
            raise llm.CutShort("cut off")
    monkeypatch.setattr(readers, "claude", lambda: CutOff())
    monkeypatch.setattr(readers, "_missed", lambda: True)
    assert readers.run() == [] and not readers.refused()


def test_cards_lost_in_an_outage_are_read_later_and_none_twice(cards_desk, monkeypatch):
    log = cards_desk | {"down": ["reader_card"]}
    monkeypatch.setattr(cards, "claude", lambda: Service(log))
    monkeypatch.setattr(readers, "refused", lambda: False)
    ids = [cards.add(t, "short", FULL(what=f"{w} is closed since Monday"), "free") for t, w in (("AAA", "Bridge"), ("BBB", "Harbour"), ("CCC", "Refinery"))]
    cards.advance()
    assert not cards.refused() and cards.read() == [] and cards.refused() and paid(log) == []
    since = cards._since[0]
    for _ in range(3):
        main.readers_again()
    assert [(get(i).status, get(i).result) for i in ids] == [("ready", "")] * 3 and cards._since == [since]        # no card is blamed, and a further try does not move the end
    log["down"] = ["reader_card_b"]                                               # half of it is back
    main.readers_again()
    assert paid(log) == ["reader_card_a"] and cards.refused()
    log["down"] = []
    main.readers_again()
    assert [get(i).status for i in ids] == ["traded"] * 3 and paid(log) == ["reader_card_a", "reader_card_b"] and not cards.refused()
    main.readers_again()
    assert len(paid(log)) == 2


def test_the_tries_for_the_cards_end_and_the_next_outage_has_its_own(cards_desk, monkeypatch):
    log, now = cards_desk | {"down": ["reader_card"]}, db.utcnow()
    monkeypatch.setattr(cards, "claude", lambda: Service(log))
    ready()
    cards.read()
    monkeypatch.setattr(cards, "utcnow", lambda: now + dt.timedelta(minutes=91))
    assert not cards.refused()
    cards.read()                                                                 # the next of the four runs
    assert cards.refused()


def test_the_tries_never_fall_into_the_minute_of_a_run(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)         # main.run marks its data folder: not the one of the checkout
    jobs = []

    class Sch:
        def __init__(self, **k): pass
        def add_job(self, fn, trigger=None, **k): jobs.append((fn.__name__, trigger, k))
        def start(self): pass
    monkeypatch.setattr(main, "BlockingScheduler", Sch)
    for where, name in ((main, "init_db"), (main.telegram, "start_listener"), (main.telegram, "send_later"), (main.explore, "recover"), (main.brain, "recover"), (main.execution, "recover"), (main.ledger, "seed")):
        monkeypatch.setattr(where, name, lambda *a, **k: None)
    main.run()
    (_, trigger, k), = [j for j in jobs if j[0] == "readers_again"]
    minutes = [int(x) for x in k["minute"].split(",")]
    assert trigger == "cron" and max(b - a for a, b in zip(minutes, minutes[1:])) <= 15 and not {m for _, m in readers.RUNS} & set(minutes)


# ---------- 2: the money ends between the two readers ----------

def broke_after(log, monkeypatch, purpose):
    class Dear(Reader):
        def parse(self, p, *a, **k):
            out = super().parse(p, *a, **k)
            if p == purpose:
                monkeypatch.setattr(budget, "left", lambda g=None: 0.0)
            return out
    monkeypatch.setattr(cards, "claude", lambda: Dear(log))


def test_a_first_reading_is_not_paid_for_twice_on_one_day(cards_desk, monkeypatch):
    i = ready()
    broke_after(cards_desk, monkeypatch, "reader_card_a")
    assert cards.read() == [] and get(i).status == "ready" and paid(cards_desk) == ["reader_card_a"]
    monkeypatch.setattr(budget, "left", lambda g=None: 5.0)
    monkeypatch.setattr(cards, "claude", lambda: Reader(cards_desk))
    assert len(cards.read()) == 1 and paid(cards_desk) == ["reader_card_a", "reader_card_b"] and len(get(i).reads) == 2


@pytest.mark.parametrize("why", ["another text", "another day"])
def test_a_first_reading_is_old_with_the_text_or_the_day(cards_desk, monkeypatch, why):
    i = ready()
    broke_after(cards_desk, monkeypatch, "reader_card_a")
    cards.read()
    monkeypatch.setattr(budget, "left", lambda g=None: 5.0)
    monkeypatch.setattr(cards, "claude", lambda: Reader(cards_desk))
    if why == "another text":
        cards.add("CART.DE", "short", FULL(what="The trade union of CartonCo calls its drivers out on strike"), "free", 5)
    else:
        later = db.utcnow() + dt.timedelta(days=1)
        monkeypatch.setattr(cards, "utcnow", lambda: later)
    cards.read()
    assert paid(cards_desk) == ["reader_card_a", "reader_card_a", "reader_card_b"] and get(i).status == "traded"


# ---------- 3: what an answer cost that broke off ----------

class Out(BaseModel):
    n: int


def sse(*events):
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)


START = dict(type="message_start", message=dict(id="m", type="message", role="assistant", model="claude-opus-5-6", content=[], stop_reason=None, stop_sequence=None,
                                                usage=dict(input_tokens=200_000, output_tokens=1, cache_read_input_tokens=0, cache_creation_input_tokens=0)))
TEXT = [dict(type="content_block_start", index=0, content_block=dict(type="text", text="")), dict(type="content_block_delta", index=0, delta=dict(type="text_delta", text="word " * 8000))]
BROKEN = dict(type="error", error=dict(type="overloaded_error", message="Overloaded"))
SEARCH = [dict(type="content_block_start", index=0, content_block=dict(type="server_tool_use", id="s", name="web_search", input={})), dict(type="content_block_stop", index=0)]


@pytest.fixture
def api(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/l.db")
    s = config.Settings(anthropic_api_keys="sk-ant-api-test")
    monkeypatch.setattr(llm, "get_settings", lambda: s)
    c, state = llm.Claude(), {}
    c.clients = [anthropic.Anthropic(api_key="x", max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(
        lambda r: httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=state["body"]))))]
    return c, state


def booked():
    with db.session() as s:
        return [(u.purpose, u.input_tokens, u.output_tokens, u.web_searches, round(u.cost_usd, 4)) for u in s.scalars(db.select(db.ApiUsage))]


def test_an_answer_that_breaks_off_in_the_middle_is_booked(api):
    c, state = api
    state["body"] = sse(START, *TEXT, BROKEN)
    with pytest.raises(anthropic.APIStatusError):
        c.parse("direct_paper", "claude-opus-5-6", "sys", "user", Out, max_tokens=32000)
    assert booked() == [("direct_paper", 200_000, 10_000, 0, 1.0)]              # 0.80 as reported, 40,000 letters at four to a token: 0.20


def test_a_time_out_in_the_middle_is_booked_and_stays_a_time_out(api):
    c, state = api

    def slow():
        yield sse(START, *TEXT).encode()
        raise httpx2.ReadTimeout("slow")
    state["body"] = slow()
    with pytest.raises(Exception) as e:
        c.parse("direct_paper", "claude-opus-5-6", "sys", "user", Out, max_tokens=32000)
    assert "slow" in str(e.value) or "timed out" in str(e.value).lower()
    assert [b[1:3] for b in booked()] == [(200_000, 10_000)]


@pytest.mark.parametrize("ask", [lambda c: c.research("research", "claude-opus-5-6", "s", "u"), lambda c: c.agent("research", "claude-opus-5-6", "s", "u", [], None)])
def test_a_search_that_breaks_off_is_booked_with_its_searches(api, ask):
    c, state = api
    state["body"] = sse(START, *SEARCH, BROKEN)
    with pytest.raises(anthropic.APIStatusError):
        ask(c)
    (purpose, tokens, _, searches, cost), = booked()
    assert (purpose, tokens, searches) == ("research", 200_000, 1) and cost >= .81


def test_a_stream_that_never_began_costs_nothing(api):
    c, state = api
    state["body"] = sse(BROKEN)
    with pytest.raises(anthropic.APIStatusError):
        c.parse("direct_paper", "claude-opus-5-6", "sys", "user", Out, max_tokens=32000)
    assert booked() == []


# ---------- 4: "not found", and then facts ----------

def test_facts_behind_not_found_are_read(cards_desk, monkeypatch):
    monkeypatch.setattr(brain, "claude", lambda: Turns(cards_desk, trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%", missing_fact=ASK, chance_it_turns=.3))
    monkeypatch.setattr(cards, "claude", brain.claude)
    i = ready()
    cards.read()
    said(i, answer="Not found in note 14. But the half-year report of 28 August 2026 says that 80% of the glue comes from Lemgo, https://cartonco.example/h1.pdf", looked_in="annual report")
    cards.advance()
    c = get(i)
    assert "80% of the glue comes from Lemgo" in c.boxes["answer"] and not c.boxes["answer"].startswith(cards.NOT_FOUND)
    assert c.status == "traded" and paid(cards_desk) == ["reader_card_a", "reader_card_a", "reader_card_b"]


def test_not_found_without_a_fact_costs_no_reading_but_keeps_its_words(cards_desk, monkeypatch):
    monkeypatch.setattr(brain, "claude", lambda: Reader(cards_desk, reader_card_a=dict(trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%", missing_fact=ASK, chance_it_turns=.3)))
    monkeypatch.setattr(cards, "claude", brain.claude)
    i = ready()
    cards.read()
    said(i, answer="not found: note 14 speaks of several suppliers and names none", looked_in="annual report")
    cards.advance()
    c = get(i)
    assert c.boxes["answer"].startswith("NOT FOUND, looked in: annual report") and "several suppliers" in c.boxes["answer"] and c.status == "read" and paid(cards_desk) == ["reader_card_a"]


def test_what_a_scout_found_on_the_way_stays_on_the_box(cards_desk):
    i = cards.add("GLUE.MI", "long", FULL(link="ASSUMED: it buys its glue there; its yearly report would show it", size="not found"), "link", 3)
    cards.advance()
    said(i, link="Not found: no paper names both. Note 14 says that 80% of the glue comes from one supplier, https://glue.example/ar", size="not found", looked_in="annual report")
    cards.advance()
    b = get(i).boxes
    assert b["link"].startswith("NOT FOUND, looked in: annual report. The finder wrote, without a source that holds: ASSUMED") and "80% of the glue comes from one supplier" in b["link"]
    assert b["size"] == "NOT FOUND, looked in: annual report"


# ---------- 5: the newspaper ----------

def next_day(monkeypatch, days=1):
    later = NOW + dt.timedelta(days=days)
    monkeypatch.setattr(newspaper, "utcnow", lambda: later)
    with db.session() as s:
        for m in s.scalars(db.select(db.Mission)):
            m.created_at = NOW
        for i in range(110):
            item(s, "news/x", f"A new day brings story {i} of {i * 13}", at=later - dt.timedelta(hours=1))


def test_what_was_found_before_has_its_day_and_what_became_of_it(paper_desk, monkeypatch):
    paper_desk["finds"] = [find(), find(company="Mast AG", what="A crane fell on the pier of Nordenham and shut it for weeks")]
    newspaper.run()
    next_day(monkeypatch)
    with db.session() as s:
        for m in s.scalars(db.select(db.Mission)):
            m.status, m.dossier = "done", {"finds": [{"what": "x"}] if m.angle.startswith("Mast") else []}
    newspaper.run()
    lines = [x for x in paper_desk["calls"][-1][3].split("\n") if x.startswith("- 12 Jan: ")]
    assert len(lines) == 2 and [x.endswith("(checked and dropped)") for x in sorted(lines)] == [True, False]


def test_a_follow_up_says_what_is_new_and_is_not_struck_out_as_a_repeat(paper_desk, monkeypatch):
    newspaper.run()
    next_day(monkeypatch)
    new = "The insurer refuses to pay and the owner files for insolvency"
    paper_desk["finds"] = [find(follows="none"), find(follows="The only glue plant of the north burned down"), find(follows=new)]
    assert newspaper.run() == 1                                                  # the bare repeat, and the one that calls old things new, are not sent
    with db.session() as s:
        m = s.scalars(db.select(db.Mission).order_by(db.Mission.id.desc())).first()
        assert m.angle.startswith(f"CartonCo: {new}") and f"New in it: {new}" in m.brief and "burned down in Lemgo" in m.brief
    assert "`follows`" in paper_desk["calls"][-1][3] and newspaper.Find(**find()).follows == ""


def test_the_reader_is_told_what_a_topic_feed_means():
    assert "named after a topic" in newspaper.SYSTEM and "named after a company" in newspaper.SYSTEM
    form = anthropic.transform_schema(newspaper.Finds.model_json_schema())["$defs"]["Find"]
    assert "follows" in form["properties"] and "follows" not in form["required"]


# ---------- 6: the settings are not parsed again and again ----------

def test_a_settings_file_is_parsed_once_and_every_change_is_seen_at_once(tmp_path, monkeypatch):
    import os
    f, n, real = tmp_path / "flow.yaml", [], yaml.safe_load
    monkeypatch.setattr(config, "OVERRIDES_FILE", tmp_path / "data" / "o.json")
    monkeypatch.setattr(config.yaml, "safe_load", lambda t: n.append(1) or real(t))
    s = types.SimpleNamespace(config_dir=tmp_path)
    f.write_text("cards: {max: 1}\n")
    os.utime(f, (1e9, 1e9))
    for _ in range(4):
        got = config.load_yaml("flow.yaml", s)
        assert got == {"cards": {"max": 1}}
        got["cards"]["max"] = 99                                                 # a caller that changes what it got changes nobody else's
    assert len(n) == 1
    for k in (2, 3, 4):                                                          # same length, and faster than the clock of the disk
        f.write_text(f"cards: {{max: {k}}}\n")
        assert config.load_yaml("flow.yaml", s) == {"cards": {"max": k}}
    f.write_text("cards: {max: 5\n")
    assert config.load_yaml("flow.yaml", s) == {"cards": {"max": 4}} and "flow.yaml" in config.broken_yaml
    f.write_text("cards: {max: 6}\n")
    assert config.load_yaml("flow.yaml", s) == {"cards": {"max": 6}} and "flow.yaml" not in config.broken_yaml
    config._write_json(tmp_path / "data" / "rule_overrides.json", {"flow": {"cards": {"max": 7}}})
    assert config.load_yaml("flow.yaml", s) == {"cards": {"max": 7}}             # what the owner changes in Chat too


# ---------- 7: our own chance ----------

@pytest.mark.parametrize("should, p, event", [
    ("70% chance of revenue rising by 12%", .7, "revenue rising by 12%"),
    ("There is a 70% chance of revenue rising by 12% by 4 February.", .7, "revenue rising by 12% by 4 February."),
    ("A 0.7 chance of revenue rising by 12%", .7, "revenue rising by 12%"), ("70 percent chance of revenue rising by 12%", .7, "revenue rising by 12%"),
    ("The board meets on 3 February and there is about a 35 % probability that it cuts the dividend by 40%", .35, "The board meets on 3 February and it cuts the dividend by 40%"),
    ("Futures show a 60% chance of a cut, against 40% before", .6, "Futures show a 60% chance of a cut, against 40% before"),
    ("The panel says the drug lowers the likelihood of relapse by 30% by 2027-01-29.", .3, "The panel says the drug lowers the likelihood of relapse by 30% by 2027-01-29.")])
def test_the_outsider_reads_the_event_with_its_number_and_not_our_chance(should, p, event):
    assert ledger.event({"should": should, "p_happens": p}) == event


def test_a_promise_without_a_chance_of_ours_keeps_its_full_stops():
    said = "The chairman resigns. Chance of a bid grows"
    assert ledger.event({"should": said}) == ledger.event({"should": said, "p_happens": 1.0}) == said


def test_our_chance_behind_the_word_is_taken_out_too():
    said = ledger.event({"should": "We give a probability of 70% that revenue rises by 12%", "p_happens": .7})
    assert "70" not in said and "12%" in said
