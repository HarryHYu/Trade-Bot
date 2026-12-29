"""Review of 29 December 2026: what the API, Telegram and a currency do when they misbehave twice in a row."""
import datetime as dt
import json
import time
import types

import anthropic
import httpx
import httpx2
import pytest
from sqlalchemy import func
from test_misbehaving_world import SEND_LATER, TRIAGE, _error, _fail, _items, api, told  # noqa: F401  (fixtures)
from test_pipeline import _thesis, world  # noqa: F401

from tradebot import armed, brain, db, health, hedge, llm, page, simbroker, telegram


@pytest.fixture
def pounds(monkeypatch):
    """Yahoo's answers for a London share: fx.cur is the currency it names, fx.now the clock."""
    fx = types.SimpleNamespace(cur="GBp", now=time.time())
    monkeypatch.setattr(simbroker, "_fx_cache", {})
    monkeypatch.setattr(simbroker, "_fx_odd", {})
    monkeypatch.setattr(simbroker, "time", types.SimpleNamespace(time=lambda: fx.now))
    monkeypatch.setattr(simbroker, "_chart", lambda s: {"meta": {"currency": fx.cur, "regularMarketPrice": .8}})
    assert simbroker.fx_to_usd("ABC.L") == pytest.approx(.0125)
    fx.now += 3601
    return fx


def test_the_same_wrong_currency_twice_in_one_pass_is_not_believed(pounds):
    """The trading pass asks for a price several times within a second: `clock`, `positions`, `quote`."""
    pounds.cur = "GBP"
    for _ in range(5):
        with pytest.raises(LookupError):
            simbroker.fx_to_usd("ABC.L")
        pounds.now += 60
    pounds.now += 400
    assert simbroker.fx_to_usd("ABC.L") == pytest.approx(1.25)          # ten minutes later still the same: the old one was wrong


def test_a_wrong_currency_of_last_week_does_not_vouch_for_todays(pounds):
    pounds.cur = "GBP"
    with pytest.raises(LookupError):
        simbroker.fx_to_usd("ABC.L")
    pounds.cur = "GBp"
    assert simbroker.fx_to_usd("ABC.L") == pytest.approx(.0125)
    pounds.cur, pounds.now = "GBP", pounds.now + 7 * 86400
    with pytest.raises(LookupError):
        simbroker.fx_to_usd("ABC.L")


def _client(handler):
    return anthropic.Anthropic(api_key="x", max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))


def _ask(client):
    with pytest.raises(anthropic.APIError) as e, client.messages.stream(model="claude-opus-5-6", max_tokens=9, messages=[{"role": "user", "content": "x"}]) as st:
        st.get_final_message()
    return e.value


def test_an_answer_that_breaks_off_is_no_outage_and_a_dead_line_is_one():
    broken = 'event: error\ndata: {"type":"error","error":{"type":"overloaded_error","message":"Overloaded"}}\n\n'
    half = _ask(_client(lambda r: httpx2.Response(200, headers={"content-type": "text/event-stream"}, text=broken)))
    assert half.status_code == 200 and not llm.outage(half)            # paid until then: four tries, not one every half hour for twenty hours

    def dead(r):
        raise httpx2.ConnectError("no route", request=r)

    def slow(r):
        raise httpx2.ReadTimeout("slow", request=r)
    assert llm.outage(_ask(_client(dead))) and not llm.outage(_ask(_client(slow)))
    assert llm.outage(_error(529)) and not llm.outage(_error(400)) and llm.outage(_error(400, "Your credit balance is too low"))


def _lead(notes=""):
    with db.session() as s:
        it = db.Item(source="evaluator", source_tier=1, external_id="1", title="t", text="x", triaged=True)
        s.add(it)
        s.flush()
        s.add(db.Lead(item_id=it.id, tickers=["XYZ"], theme="t", signal_kind="evaluated", priority=1, urgency="now", summary="s", notes=notes))


def test_an_outage_uses_up_no_tries(world, monkeypatch):  # noqa: F811
    _lead()
    why = [_error(529)]
    monkeypatch.setattr(brain, "claude", lambda: types.SimpleNamespace(research=lambda *a, **k: _fail(why[0])))
    monkeypatch.setattr("tradebot.budget.left_now", lambda g: 5.0)
    for _ in range(6):
        brain.research_top(2)
    why[0] = httpx.ReadError("broke off")              # the first hiccup after the outage
    status = []
    for _ in range(4):
        brain.research_top(2)
        with db.session() as s:
            status.append(s.scalars(db.select(db.Lead)).one().status)
    assert status == ["new", "new", "new", "failed"]


def test_no_credit_left_says_nothing_about_the_news(api):  # noqa: F811
    left = [0]

    def answer(q):
        left[0] -= 1
        return (TRIAGE, "end_turn") if left[0] >= 0 else _fail(_error(400, "Your credit balance is too low to access the Anthropic API"))
    api(answer)
    _items(20)
    for _ in range(3):                                 # credit is bought three times and runs out in the middle of a pass
        left[0] = 2
        brain.triage_pending()
    with db.session() as s:
        assert s.scalar(db.select(func.count()).select_from(db.Item).where(db.Item.triaged)) == 6
        assert not s.scalar(db.select(func.count()).select_from(db.Decision).where(db.Decision.kind == "triage_failed"))


def test_a_price_order_does_not_wait_for_a_model_that_hangs(world, monkeypatch):  # noqa: F811
    _, prices = world
    prices["ABC"] = 100.0
    monkeypatch.setattr(armed, "_failed", {})
    monkeypatch.setattr(simbroker, "market_open", lambda s, now=None: True)
    monkeypatch.setattr(armed, "_local_price", lambda s: 100.0)
    monkeypatch.setattr("tradebot.execution.propose", lambda tid: [])
    asked = []

    def hangs(*a):
        with db.session() as s:
            asked.append(s.scalars(db.select(db.ArmedOrder.status).where(db.ArmedOrder.kind == "price")).one())
        raise anthropic.APITimeoutError(request=httpx2.Request("POST", "http://x"))
    monkeypatch.setattr(armed, "_really_happened", hangs)
    soon, ago = db.utcnow() + dt.timedelta(days=9), db.utcnow() - dt.timedelta(hours=2)
    ids = [_thesis("XYZ"), _thesis("ABC"), _thesis("DEF")]
    with db.session() as s:
        for tid, tk, kind in zip(ids, ("XYZ", "DEF", "ABC"), ("event", "event", "price")):
            s.add(db.ArmedOrder(thesis_id=tid, ticker=tk, direction="long", kind=kind, op="close_above", level=90.0, keywords=["deal"], description="deal", created_at=ago, expires_at=soon))
            s.flush()
        s.add(db.Item(source="rss", source_tier=2, external_id="n", title="the deal", text="deal", published_at=db.utcnow()))
    armed.check()
    assert asked == ["fired"]                          # the price first, and the second event waits for the next pass: each question can hang for minutes


def test_a_short_question_gives_up_after_minutes(api):  # noqa: F811
    c, _ = api(None)
    seen = []
    c.clients[0].messages.create = lambda **kw: seen.append(kw.get("timeout", 900)) or _fail(_error(529))
    for room in (1000, 16000):
        with pytest.raises(anthropic.APIStatusError):
            c.parse("triage", "claude-haiku-5-5", "s", "u", brain.TriageOut, max_tokens=room)
    assert seen == [180, 900]


def test_an_account_reset_by_the_old_program_begins_that_day(world):  # noqa: F811
    old = db.utcnow() - dt.timedelta(days=30)
    with db.session() as s:
        s.add(simbroker.SimOrder(client_order_id="hedge-1", symbol=hedge.symbol(), side="sell", qty=10, status="filled", filled_avg_price=600.0, created_at=old, filled_at=old))
        db.kv_set(s, "sim_reset_at", "")
        db.kv_set(s, "sim_reset_day", (db.utcnow() - dt.timedelta(days=9)).date().isoformat())       # /resetpaper took the position away without an order; sim_reset_at is new
    assert hedge.result(simbroker.SimBroker().positions()) == 0        # it was +$6,000
    with db.session() as s:
        assert page._began(s) > old


def test_a_long_silence_of_telegram_loses_nothing_and_ends_at_once(monkeypatch):
    clock, sent = [0.0], []
    monkeypatch.setattr(telegram, "time", types.SimpleNamespace(sleep=lambda s: clock.__setitem__(0, clock[0] + s), time=time.time))
    monkeypatch.setattr(telegram, "send", lambda text, topic: sent.append((text, clock[0])) if clock[0] > 3600 else _fail(httpx.ConnectError("down")))
    monkeypatch.setattr(telegram, "_out", types.SimpleNamespace(submit=lambda go: go()))
    for x in ("EXIT XYZ", "EXIT ABC"):
        SEND_LATER(x)
    assert [t for t, _ in sent] == ["EXIT XYZ", "EXIT ABC"] and sent[0][1] <= 3600 + 300


def test_a_model_nobody_asks_any_more_is_not_told_every_day(api, told):  # noqa: F811
    api(None)
    llm.failing["claude-hiaku"] = [db.utcnow() - dt.timedelta(days=3), db.utcnow() - dt.timedelta(days=2), "404 no such model"]      # /set TRIAGE_MODEL, put right since
    assert health.check() == {} and not told
