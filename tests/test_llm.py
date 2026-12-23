"""What a structured call sends, and that every paid answer is counted, also the unusable ones."""
import json

import anthropic
import httpx2
import pytest
from pydantic import BaseModel

from tradebot import db, llm
from tradebot.config import Settings


class Out(BaseModel):
    n: int


@pytest.fixture
def api(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/l.db")
    s = Settings(anthropic_api_keys="sk-ant-api-test")
    monkeypatch.setattr(llm, "get_settings", lambda: s)
    state = dict(text='{"n": 3}', stop="end_turn", sent=[])

    def handler(req):
        state["sent"].append(json.loads(req.content))
        return httpx2.Response(200, json=dict(id="m", type="message", role="assistant", model="claude-haiku-5-5", stop_reason=state["stop"],
                                             stop_sequence=None, content=[dict(type="text", text=state["text"])],
                                             usage=dict(input_tokens=1000, output_tokens=500)))
    c = llm.Claude()
    c.clients = [anthropic.Anthropic(api_key="x", max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))]
    return c, state


def _spent():
    with db.session() as s:
        return [round(u.cost_usd, 6) for u in s.scalars(db.select(db.ApiUsage))]


def test_a_structured_call_sends_the_schema_and_returns_the_object(api):
    c, st = api
    assert c.parse("triage", "claude-haiku-5-5", "sys", "user", Out, effort="low").n == 3
    oc = st["sent"][0]["output_config"]
    assert oc["effort"] == "low" and oc["format"]["type"] == "json_schema" and oc["format"]["schema"]["properties"]["n"]["type"] == "integer"
    assert len(_spent()) == 1 and _spent()[0] > 0


@pytest.mark.parametrize("text,stop", [('{"n": "x"}', "end_turn"), ('{"n": 3', "max_tokens"), ("", "schema_enforcement_failed")])
def test_an_unusable_answer_still_counts_against_the_budget(api, text, stop):
    c, st = api
    st |= dict(text=text, stop=stop)
    with pytest.raises(Exception):
        c.parse("triage", "claude-haiku-5-5", "sys", "user", Out)
    assert len(_spent()) == 1 and _spent()[0] > 0
