"""One conversation stays on one account; if that account stops, the conversation begins again on another."""
from types import SimpleNamespace as NS

import anthropic
import httpx
import pytest

from tradebot import db, feed, llm


def _error(cls, code, text):
    r = httpx.Response(code, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    return cls(text, response=r, body={"error": {"message": text}})


def _usage(n=10):
    return NS(input_tokens=n, output_tokens=1, cache_read_input_tokens=0, cache_creation_input_tokens=0, server_tool_use=None)


@pytest.fixture
def two(monkeypatch, tmp_path):
    db.init_db(f"sqlite:///{tmp_path}/c.db")
    monkeypatch.setenv("ANTHROPIC_API_KEYS", "sk-ant-api-one,sk-ant-api-two")
    llm.get_settings.cache_clear()
    c, asked = llm.Claude(), []
    fail = {}

    class Stream:
        def __init__(self, i, kw): self.i, self.n = i, len(kw["messages"])
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get_final_message(self):
            if self.i in fail and self.n >= fail[self.i][0]:
                raise fail[self.i][1]
            asked.append((self.i, self.n))
            last = self.n >= 7
            return NS(stop_reason="end_turn" if last else "tool_use", usage=_usage(),
                      content=[NS(type="text", text=f"done by {self.i}") if last else NS(type="tool_use", name="x", id="t", input={})])

    c.clients = [NS(beta=NS(messages=NS(stream=lambda i=i, **kw: Stream(i, kw)))) for i in range(2)]
    turn = iter(range(1000))
    monkeypatch.setattr(c, "_pick", lambda: next((i for i in (next(turn) % 2, 0, 1) if i not in c._skip), 0))     # the other key each time
    yield c, asked, fail
    llm.get_settings.cache_clear()


def _go(c):
    return c.agent("explore", "claude-haiku-5-5", "s", "u", [], lambda *a: "ok")


def test_a_conversation_does_not_change_account(two):
    c, asked, _ = two
    assert _go(c) == "done by 0" and asked == [(0, 1), (0, 3), (0, 5), (0, 7)]
    assert _go(c).startswith("done by")


def test_an_account_that_stops_half_way_means_a_fresh_start_on_the_other(two):
    c, asked, fail = two
    fail[0] = (5, _error(anthropic.RateLimitError, 429, "slow down"))
    assert _go(c) == "done by 1" and asked == [(0, 1), (0, 3), (1, 1), (1, 3), (1, 5), (1, 7)]


def test_a_request_the_api_refuses_is_not_tried_twice(two):
    c, asked, fail = two
    fail[0] = fail[1] = (3, _error(anthropic.BadRequestError, 400, "messages.1: invalid"))
    with pytest.raises(anthropic.BadRequestError):
        _go(c)
    assert len(asked) == 1


def test_long_haiku_prompts_cost_five_times_as_much():
    assert llm._cost("claude-haiku-5-5", _usage(100_000), 0) == pytest.approx(.0100005)
    assert llm._cost("claude-haiku-5-5", _usage(200_000), 0) == pytest.approx(.1000025)


def test_the_reason_a_mission_failed_is_fit_for_a_public_file():
    raw = ("Error code: 400 - {'type': 'error', 'error': {'type': 'invalid_request_error', 'message': 'messages.3.content.12: bad block, "
           "see https://x.y/a?key=1 for org 1b2c3d4e-1111-2222-3333-444455556666 sk-ant-abc'}, 'request_id': 'req_011'}")
    assert feed.why(raw) == "messages.N.content.N: bad block, see .. for org .. .."
    assert feed.why(None) == "no reason kept" and feed.why("explore: model refused") == "explore: model refused"


def test_with_no_other_account_left_the_call_is_repeated_and_nothing_is_lost(two):
    c, asked, fail = two
    c._skip.add(1)
    boom = _error(anthropic.RateLimitError, 429, "slow down")
    real, n = c.clients[0].beta.messages.stream, []

    def stream(**kw):
        st = real(**kw)
        if len(kw["messages"]) == 5 and not n:
            n.append(1)
            st.get_final_message = lambda: (_ for _ in ()).throw(boom)
        return st
    c.clients[0].beta.messages.stream = stream
    assert _go(c) == "done by 0" and n and asked == [(0, 1), (0, 3), (0, 5), (0, 7)]


def test_an_ordinary_error_does_not_start_the_conversation_again(two):
    c, asked, fail = two
    fail[0] = (5, _error(anthropic.BadRequestError, 400, "something else"))
    c._skip.add(0)                                 # another thread found this key at its limit meanwhile
    c._pick = lambda: 0
    with pytest.raises(anthropic.BadRequestError):
        _go(c)
    assert asked == [(0, 1), (0, 3)]


def test_a_key_at_its_limit_rests_and_comes_back(monkeypatch, tmp_path):
    db.init_db(f"sqlite:///{tmp_path}/k.db")
    monkeypatch.setenv("ANTHROPIC_API_KEYS", "sk-ant-api-one,sk-ant-api-two")
    llm.get_settings.cache_clear()
    c = llm.Claude()
    first = c._pick()

    def fn(client):
        if client is c.clients[first]:
            raise _error(anthropic.RateLimitError, 429, "slow down")
        return NS(stop_reason="end_turn", usage=_usage(), content=[])
    c._call("x", "claude-haiku-5-5", fn)
    assert first in c._skip and c._pick() != first
    now = llm.time.time()
    monkeypatch.setattr(llm.time, "time", lambda: now + 1000)
    assert c._pick() == first and first not in c._skip
    llm.get_settings.cache_clear()


def test_chat_carries_on_in_another_account_without_what_only_the_first_can_read():
    from tradebot.chat import _portable
    msgs = [{"role": "user", "content": "hi"},
            {"role": "assistant", "content": [{"type": "thinking", "thinking": "", "signature": "s"}, {"type": "server_tool_use", "id": "a", "name": "web_search", "input": {}},
                                              {"type": "web_search_tool_result", "tool_use_id": "a", "content": [{"encrypted_content": "zz"}]},
                                              {"type": "text", "text": "found", "citations": [{"encrypted_index": "zz"}]}, {"type": "tool_use", "id": "t", "name": "x", "input": {"q": 1}, "caller": None}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "ok"}]},
            {"role": "assistant", "content": [{"type": "server_tool_use", "id": "b", "name": "web_search", "input": {}}, {"type": "text", "text": "so far"}]}]
    out = _portable(msgs)
    assert "zz" not in str(out) and "thinking" not in str(out) and [m["role"] for m in out] == ["user", "assistant", "user"]
    assert out[1]["content"] == [{"type": "text", "text": "found"}, {"type": "tool_use", "id": "t", "name": "x", "input": {"q": 1}}]


@pytest.mark.parametrize("cls,code,text", [
    (anthropic.BadRequestError, 400, "You have reached your specified API usage limits. You will regain access on 2027-01-01 at 00:00 UTC."),
    (anthropic.BadRequestError, 400, "Your credit balance is too low to access the Anthropic API."),
    (anthropic.RateLimitError, 429, "You have reached your API usage limits: 500 USD. You will regain access on 2027-01-01."),
    (anthropic.APIStatusError, 402, "billing_error"),
    (anthropic.PermissionDeniedError, 403, "no")])
def test_a_key_without_money_is_left_for_six_hours_and_the_other_one_used(monkeypatch, tmp_path, cls, code, text):
    db.init_db(f"sqlite:///{tmp_path}/m.db")
    monkeypatch.setenv("ANTHROPIC_API_KEYS", "sk-ant-api-one,sk-ant-api-two")
    llm.get_settings.cache_clear()
    c = llm.Claude()
    first = c._pick()

    def fn(client):
        if client is c.clients[first]:
            raise _error(cls, code, text)
        return NS(stop_reason="end_turn", usage=_usage(), content=[])
    assert c._call("x", "claude-haiku-5-5", fn).stop_reason == "end_turn"
    now = llm.time.time()
    monkeypatch.setattr(llm.time, "time", lambda: now + 5 * 3600)
    assert c._pick() != first
    monkeypatch.setattr(llm.time, "time", lambda: now + 6 * 3600 + 60)
    assert c._pick() == first
    llm.get_settings.cache_clear()


def _scripted(c, answers):
    """Every request is answered with the next answer; returns what was sent."""
    sent, left = [], iter(answers)

    class Stream:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get_final_message(self): return next(left)

    def stream(**kw):
        sent.append(kw | {"messages": list(kw["messages"])})
        return Stream()
    c.clients = [NS(beta=NS(messages=NS(stream=stream)))] * 2
    return sent


def _said(stop, *content, box=None):
    return NS(stop_reason=stop, usage=_usage(), content=list(content), container=box and NS(id=box))


def _text(t): return NS(type="text", text=t)


def test_a_search_that_pauses_twice_loses_nothing(two):
    c, *_ = two
    a, b, end = _said("pause_turn", _text("one"), box="c1"), _said("pause_turn", _text("two"), box="c1"), _said("end_turn", _text("three"))
    sent = _scripted(c, [a, b, end])
    assert c.research("research", "claude-opus-5-6", "s", "u") == "one\ntwo\nthree"
    assert [m["content"] for m in sent[2]["messages"]] == ["u", a.content, b.content]
    assert "container" not in sent[0] and sent[1]["container"] == sent[2]["container"] == "c1"


def test_an_explorer_at_its_last_turn_writes_its_notes(two):
    c, *_ = two
    use = lambda i: _said("tool_use", NS(type="tool_use", name="x", id=f"t{i}", input={}))
    sent = _scripted(c, [use(1), use(2), _said("end_turn", _text("notes"))])
    assert c.agent("explore", "claude-haiku-5-5", "s", "u", [], lambda *a: "ok", max_turns=3) == "notes"
    assert "last tool call" in sent[2]["messages"][-1]["content"][-1]["text"] and "tool_choice" not in sent[2]
    sent = _scripted(c, [use(1), use(2), use(3), _said("end_turn", _text("notes after all"))])         # it kept searching
    assert c.agent("explore", "claude-haiku-5-5", "s", "u", [], lambda *a: "ok", max_turns=3) == "notes after all"
    assert sent[3]["tool_choice"] == {"type": "none"} and sent[3]["tools"] == sent[0]["tools"]
    assert sent[3]["messages"][:len(sent[2]["messages"])] == sent[2]["messages"]                    # only ever added to


def test_nothing_is_written_behind_a_search_that_has_not_run_yet(two):
    c, *_ = two
    both = _said("tool_use", NS(type="server_tool_use", name="web_search", id="s1", input={}), NS(type="tool_use", name="x", id="t1", input={}))
    sent = _scripted(c, [both, _said("end_turn", _text("notes"))])
    assert c.agent("explore", "claude-haiku-5-5", "s", "u", [], lambda *a: "ok", max_turns=2) == "notes"
    assert [b["type"] for b in sent[1]["messages"][-1]["content"]] == ["tool_result"]
