"""Anthropic's web_fetch opens pages for the bot from Anthropic's machines: it gets the sites of `closed` (config/sources.yaml) as `blocked_domains`."""
from contextlib import contextmanager
from types import SimpleNamespace

from tradebot import llm, sources


def test_the_fetch_tool_is_told_which_sites_are_closed(monkeypatch):
    hosts = sources.not_for_web_fetch()["blocked_domains"]
    assert {"asx.com.au", "oslobors.no", "nvidia.com"} <= set(hosts) and not any("/" in h or "fss.or.kr" in h for h in hosts)
    asked = []

    @contextmanager
    def stream(**kw):
        asked.append(kw["tools"])
        yield None
    c = llm.Claude.__new__(llm.Claude)
    api = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))
    monkeypatch.setattr(c, "_begin_again", lambda f: f({}), raising=False)
    monkeypatch.setattr(c, "_call", lambda purpose, model, fn, talk=None: fn(api), raising=False)
    monkeypatch.setattr(c, "_final", lambda *a, **k: SimpleNamespace(content=[], stop_reason="end_turn"), raising=False)
    monkeypatch.setattr(llm, "_said", lambda parts: "x")
    c.research("t", "claude-opus-5-6", "s", "u")
    c.agent("t", "claude-opus-5-6", "s", "u", [], lambda *a: "")
    for tools in asked:
        assert next(t for t in tools if t["name"] == "web_fetch")["blocked_domains"] == hosts and "blocked_domains" not in next(t for t in tools if t["name"] == "web_search")
    monkeypatch.setattr(sources, "load_yaml", lambda name: {"closed": []})
    assert sources.not_for_web_fetch() == {} and len(asked) == 2
