"""What the bot does when the world misbehaves: the API, the disk, Telegram, the prices and the clock."""
import datetime as dt
import json
import time
import types

import anthropic
import httpx
import pytest
from sqlalchemy import func
from test_pipeline import _thesis, world  # noqa: F401  (world is the fixture)

from tradebot import armed, brain, db, execution, health, inbox, llm, main, market, readers, simbroker, telegram

SEND_LATER = telegram.send_later             # conftest puts a stand-in there
TRIAGE = json.dumps(dict(kind="witness", driver="d", tickers=["XYZ"], novelty=.1, materiality=.1, urgency="slow", reason="r", direction="up"))


@pytest.fixture
def api(tmp_path, monkeypatch):
    """The real client; `answer(question)` gives (text, stop_reason) or raises."""
    db.init_db(f"sqlite:///{tmp_path}/a.db")
    monkeypatch.setattr(llm.get_settings(), "anthropic_api_keys", "sk-ant-api03-x")
    monkeypatch.setattr(llm, "failing", {})
    monkeypatch.setattr(brain, "_failed", {})

    def install(answer):
        asked = []

        def create(**kw):
            asked.append(kw["model"])
            text, stop = answer(kw["messages"][0]["content"])
            return types.SimpleNamespace(stop_reason=stop, content=[types.SimpleNamespace(type="text", text=text)], usage=types.SimpleNamespace(input_tokens=1000, output_tokens=400))
        monkeypatch.setattr(llm.Claude, "_make", lambda self, key, both, index=0: types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))
        c = llm.Claude()
        monkeypatch.setattr(brain, "claude", lambda: c)
        return c, asked
    return install


def _error(code, msg="Overloaded"):
    return anthropic.APIStatusError(msg, response=httpx.Response(code, request=httpx.Request("POST", "http://x")), body=None)


def _fail(e):
    raise e


def _items(n, start=0, text="hello"):
    with db.session() as s:
        for i in range(start, start + n):
            s.add(db.Item(source="rss", source_tier=2, external_id=str(i), title="t", text=text, observed_at=db.utcnow() - dt.timedelta(seconds=1000 - i)))


@pytest.fixture
def told(monkeypatch):
    sent = []
    monkeypatch.setattr(health, "_behind", lambda: [])
    monkeypatch.setattr(health, "disk_free_gb", lambda: 40.0)
    monkeypatch.setattr(health, "stops", {})
    monkeypatch.setattr(health, "_told", {})
    monkeypatch.setattr(llm, "failing", {})
    monkeypatch.setattr(telegram, "send", lambda text, **k: sent.append(text) or True)
    return sent


def _full(monkeypatch, on=True):
    """A full disk: everything can be read, nothing written."""
    from sqlalchemy.orm import Session
    if on:
        monkeypatch.setattr(Session, "flush", lambda self, *a: _fail(OSError("database or disk is full")) if self.new or self.dirty else None)
    else:
        monkeypatch.undo()


def test_nothing_is_asked_while_costs_cannot_be_written_down(api, monkeypatch):
    c, asked = api(lambda q: (TRIAGE, "end_turn"))
    with monkeypatch.context() as m:
        _full(m)
        assert c.parse("triage", "claude-haiku-5-5", "s", "u", brain.TriageOut).kind == "witness"       # paid for, so it is used
        for _ in range(5):
            with pytest.raises(OSError):
                c.parse("triage", "claude-haiku-5-5", "s", "u", brain.TriageOut)
    assert len(asked) == 1
    c.parse("triage", "claude-haiku-5-5", "s", "u", brain.TriageOut)
    with db.session() as s:
        assert s.scalar(db.select(func.count()).select_from(db.ApiUsage)) == 2


def test_a_full_disk_is_told_although_nothing_can_be_written(api, told, monkeypatch):
    api(None)
    monkeypatch.setattr(health, "disk_free_gb", lambda: 0.0)
    with monkeypatch.context() as m:
        _full(m)
        for _ in range(3):
            with pytest.raises(OSError):
                health.check()
    health.check()
    assert len(told) == 1 and "disk" in told[0]


def test_a_silent_api_is_told(api, told, monkeypatch):
    c, _ = api(lambda q: _fail(_error(404, "model: claude-haiku-5-5")))
    _items(1)
    brain.triage_pending()
    assert health.check() == {}                        # one hiccup is nothing
    llm.failing["claude-haiku-5-5"][0] -= dt.timedelta(hours=2)
    brain.triage_pending()
    health.check()
    assert "claude-haiku-5-5 has not answered since" in told[0]
    c.clients[0].messages.create = lambda **kw: types.SimpleNamespace(stop_reason="end_turn", content=[types.SimpleNamespace(type="text", text=TRIAGE)], usage=types.SimpleNamespace(input_tokens=1, output_tokens=1))
    brain.triage_pending()
    assert health.check() == {}


def test_an_item_nobody_can_answer_is_given_up(api):
    _, asked = api(lambda q: ("no", "refusal") if "POISON" in q else (TRIAGE, "end_turn"))
    _items(3, text="POISON")
    for _ in range(12):
        brain.triage_pending()
    assert len(asked) == 9                             # it was 36 an hour, for ever
    with db.session() as s:
        assert s.scalars(db.select(db.Item.triage)).first()["failed"]


def test_an_outage_gives_nothing_up(api):
    _, asked = api(lambda q: _fail(_error(529)))
    _items(3)
    for _ in range(5):
        brain.triage_pending()
    with db.session() as s:
        assert not s.scalar(db.select(func.count()).select_from(db.Item).where(db.Item.triaged))


def test_ideas_survive_a_long_outage(world, monkeypatch):
    monkeypatch.setattr(brain, "claude", lambda: types.SimpleNamespace(research=lambda *a, **k: _fail(_error(529))))
    monkeypatch.setattr("tradebot.budget.left_now", lambda g: 5.0)
    with db.session() as s:
        it = db.Item(source="evaluator", source_tier=1, external_id="1", title="t", text="x", triaged=True)
        s.add(it)
        s.flush()
        s.add(db.Lead(item_id=it.id, tickers=["XYZ"], theme="t", signal_kind="evaluated", priority=1, urgency="now", summary="s"))
    for _ in range(12):
        brain.research_top(2)
    with db.session() as s:
        assert s.scalars(db.select(db.Lead)).one().status == "new"


def test_a_trigger_question_without_an_answer_is_not_asked_for_ever(world, monkeypatch):
    asked = []
    monkeypatch.setattr(armed, "_failed", {})
    monkeypatch.setattr(armed, "_really_happened", lambda *a: asked.append(1) or _fail(llm.CutShort("cut off")))
    tid = _thesis("XYZ")
    with db.session() as s:
        s.add(db.ArmedOrder(thesis_id=tid, ticker="XYZ", direction="long", kind="event", keywords=["deal"], description="deal", created_at=db.utcnow() - dt.timedelta(hours=2), expires_at=db.utcnow() + dt.timedelta(days=9)))
        s.add(db.Item(source="rss", source_tier=2, external_id="n", title="the deal", text="deal", published_at=db.utcnow()))
    for _ in range(20):
        armed.check()
    assert len(asked) == 3


def test_a_broken_inbox_file_costs_no_order_while_telegram_is_down(world, monkeypatch, tmp_path):
    good = dict(ticker="XYZ", driver="d", mechanism="m", direction="long", probability=.7, expected_move_pct=12, horizon_days=10, tier="small", summary="s",
                checks=[dict(name=n, verdict="pass", reasoning="x") for n in ("real_and_size", "noticed", "transmission", "reversal", "override", "reaction")],
                diligence={k: [] if k == "unverified" else "x" for k in brain.Diligence.model_fields})
    (tmp_path / "inbox").mkdir()
    (tmp_path / "inbox" / "a.json").write_text(json.dumps(good))
    (tmp_path / "inbox" / "b.json").write_text('{"ticker": "XY')
    monkeypatch.setattr(telegram, "send", lambda *a, **k: _fail(httpx.ConnectError("down")))
    monkeypatch.setattr(telegram, "send_later", lambda *a, **k: None)
    main._safe(main.inbox_cycle)()
    with db.session() as s:
        assert s.scalars(db.select(db.Proposal)).one().symbol == "XYZ"


def test_a_dead_trading_pass_is_told_and_gives_no_sign_of_life(world, told, monkeypatch):
    pings = []
    monkeypatch.setattr(main.httpx, "get", lambda url, **k: pings.append(url) if url == "http://x" else _fail(httpx.ConnectError("no")))
    monkeypatch.setattr(main.get_settings(), "heartbeat_url", "http://x")
    execution.propose_for_thesis(_thesis("XYZ"))
    main.trade_cycle()
    main.heartbeat()
    assert len(pings) == 1 and "stops" not in health.check()
    monkeypatch.setattr(simbroker.SimBroker, "positions", lambda self: _fail(ValueError("anything")))
    health.stops["ok"] -= dt.timedelta(hours=1)
    main.trade_cycle()
    main.heartbeat()
    assert len(pings) == 1 and "stops" in health.check() and "stops have not been looked at" in told[-1]


def test_a_warning_telegram_refused_is_sent_again(api, told, monkeypatch):
    api(None)
    monkeypatch.setattr(health, "disk_free_gb", lambda: 1.0)
    tries = []
    monkeypatch.setattr(telegram, "send", lambda text, **k: tries.append(1) or len(tries) > 2)
    for _ in range(6):
        health.check()
    assert len(tries) == 3


def test_a_holding_without_a_price_is_told(api, told):
    api(None)
    with db.session() as s:
        db.kv_set(s, "sim_no_price", json.dumps({"XYZ": (db.utcnow() - dt.timedelta(hours=3)).isoformat(), "ABC": db.utcnow().isoformat()}))
    assert "XYZ" in health.check()["prices"] and "ABC" not in told[0]


def test_pence_taken_for_pounds_make_nobody_rich(monkeypatch):
    cur, now = ["GBp"], [time.time()]
    monkeypatch.setattr(simbroker, "_fx_cache", {})
    monkeypatch.setattr(simbroker, "time", types.SimpleNamespace(time=lambda: now[0]))
    monkeypatch.setattr(simbroker, "_chart", lambda s: {"meta": {"currency": cur[0], "regularMarketPrice": .8}})
    assert simbroker.fx_to_usd("ABC.L") == pytest.approx(.0125)
    cur[0], now[0] = "GBP", now[0] + 3601
    with pytest.raises(LookupError):
        simbroker.fx_to_usd("ABC.L")
    cur[0] = "GBp"
    assert simbroker.fx_to_usd("ABC.L") == pytest.approx(.0125)


def test_a_price_ten_times_too_high_waits_longer_than_a_real_jump(world, monkeypatch):
    _, prices = world
    now = [time.time()]
    monkeypatch.setattr(simbroker, "time", types.SimpleNamespace(time=lambda: now[0], time_ns=time.time_ns))
    monkeypatch.setattr(simbroker, "tradable_now", lambda s: True)
    prices["ABC"] = 100.0
    for s in ("XYZ", "ABC"):
        simbroker.SimBroker().submit_bracket(s, "sell", 1, None, None, s)
    simbroker.SimBroker().adjust_splits()
    prices |= {"XYZ": 1000.0, "ABC": 200.0}
    for _ in range(25):
        simbroker.SimBroker().adjust_splits()
        now[0] += 60
    assert simbroker._unsure == {"XYZ"}                # a double is real after 20 minutes; ten times is looked at for two hours


def test_sixty_is_sixty_percent():
    r = dict(id="1", theme="t", driver="d", direction="long", exp_move_5d_pct=5, falsifier="f", trade=True, conviction=3, horizon_sessions=5, already_priced="no", why="w", should_happen="s",
             by_date="2027-01-10", p_happens=.6, reason_fails_if="x")
    assert [readers.Read(**r, p_beat_5d=p).p_beat_5d for p in (60, .6, .99, .2)] == [.6, .6, .97, .5]


def test_the_clock_set_back_starts_the_bot_again(monkeypatch):
    wall, done = iter([1000.0, 1030.0, 1000.0 - 3540]), []
    mono = iter([0.0, 30.0, 60.0])
    monkeypatch.setattr(time, "time", lambda: next(wall))
    monkeypatch.setattr(time, "monotonic", lambda: next(mono))
    monkeypatch.setattr(time, "sleep", lambda s: None)
    monkeypatch.setattr("os._exit", lambda code: done.append(code) or _fail(SystemExit))
    with pytest.raises(SystemExit):
        main.mind_the_clock()
    monkeypatch.undo()
    assert done == [1]


def test_a_message_waits_until_telegram_is_back(monkeypatch):
    tries, waited = [], []
    monkeypatch.setattr(telegram, "time", types.SimpleNamespace(sleep=waited.append, time=time.time))
    monkeypatch.setattr(telegram, "send", lambda text, topic: tries.append(text) or (_fail(httpx.ConnectError("down")) if len(tries) == 1 else len(tries) > 2))
    monkeypatch.setattr(telegram, "_out", types.SimpleNamespace(submit=lambda go: go()))
    SEND_LATER("EXIT XYZ")
    assert tries == ["EXIT XYZ"] * 3 and waited == [0, 30, 300]
