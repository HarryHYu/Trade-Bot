"""Claude client: rotates across Console orgs by month-to-date spend, logs every call's cost."""
from __future__ import annotations

import contextlib
import datetime as dt
import logging
import threading
import time
from types import SimpleNamespace
from typing import Any, TypeVar

import anthropic
from pydantic import BaseModel
from sqlalchemy import func

from .config import get_settings
from .db import ApiUsage, select, session, utcnow

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

# USD per million tokens: (input, output, cache read). Cache writes are 1.25x input.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
    "claude-sonnet-5-6": (2.0, 10.0, 0.10),
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-opus-5-6": (4.0, 20.0, 0.20),
    "claude-fable-5-1": (10.0, 50.0, 0.25),
}
WEB_SEARCH_USD = 0.01
FALLBACK_MODELS = {"claude-fable-5-1", "claude-opus-5-5", "claude-opus-5-6", "claude-sonnet-5-5", "claude-sonnet-5-6"}


class NoAnswer(RuntimeError):
    """Paid for, and nothing usable came: refused, empty or cut off. The same question again most likely ends the same way."""


class CutShort(NoAnswer):
    """The answer did not fit in max_tokens."""


class KeysRejected(RuntimeError):
    pass


class BudgetExceeded(RuntimeError):
    pass


failing: dict[str, list[Any]] = {}      # model: [first failure, last one, why]; gone with its next answer. health.py tells the owner
SKIP_SECONDS = 6 * 3600     # then a key that was refused is tried again: credit is bought, limits are raised, months end


def _out_of_money(e: anthropic.APIStatusError) -> bool:
    """The account cannot pay: 402, no credit left (400), the owner's own spending limit (400) or the one of its tier (429, "usage limits")."""
    text = str(e).lower()
    return e.status_code == 402 or e.status_code == 400 and "credit" in text or e.status_code in (400, 429) and "usage limits" in text


def outage(e: BaseException) -> bool:
    """The API did not take the question at all: that says nothing about the question. (A time-out is not one, nor an error in the middle of an answer, which
    carries the status 200 the answer began with: what was done until then is paid.)"""
    return (isinstance(e, (BudgetExceeded, KeysRejected)) or isinstance(e, anthropic.APIConnectionError) and type(e.__cause__).__name__ in ("ConnectError", "ConnectTimeout")
            or isinstance(e, anthropic.APIStatusError) and (e.status_code not in (200, 400) or _out_of_money(e)))


def _said(parts: list[Any]) -> str:
    """The text of an answer that came in several parts because the server paused in between."""
    return "\n".join(b.text for resp in parts for b in resp.content if b.type == "text").strip()


def _month_start() -> dt.datetime:
    now = dt.datetime.now(dt.UTC).replace(tzinfo=None)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def spend_by_key() -> dict[int, float]:
    with session() as s:
        rows = s.execute(
            select(ApiUsage.key_index, func.sum(ApiUsage.cost_usd))
            .where(ApiUsage.ts >= _month_start()).group_by(ApiUsage.key_index)
        ).all()
    return {k: float(v or 0) for k, v in rows}


def _cost(model: str, usage: Any, searches: int) -> float:
    pin, pout, pcr = PRICES.get(model, PRICES["claude-opus-5-5"])
    cr = getattr(usage, "cache_read_input_tokens", 0) or 0
    cw = getattr(usage, "cache_creation_input_tokens", 0) or 0
    if model == "claude-haiku-5-5" and usage.input_tokens + cr + cw > 100_000:      # its second rate card, for long prompts
        pin, pout, pcr = pin * 5, pout * 5, pcr * 5
    return (usage.input_tokens * pin + cr * pcr + cw * pin * 1.25
            + usage.output_tokens * pout) / 1e6 + searches * WEB_SEARCH_USD


class Claude:
    """Picks the key with most remaining free credit; once all credit is used, spends paid up to the cap."""

    def __init__(self) -> None:
        self.s = get_settings()
        keys = self.s.api_keys
        if not keys:
            raise RuntimeError("No Anthropic API key yet. In Telegram send: /setkey ANTHROPIC_API_KEYS key1,key2")
        self.keys = keys
        self.clients = [self._make(k, both=False, index=i) for i, k in enumerate(keys)]
        self._both: set[int] = set()  # keys switched to x-api-key + Bearer after a 401
        self._skip: set[int] = set()
        self._rest: dict[int, float] = {}   # when a skipped key is tried again
        self._unbooked: list[dict[str, Any]] = []
        self._booking = threading.Lock()

    def _make(self, key: str, both: bool, index: int = 0) -> anthropic.Anthropic:
        """Console user/service keys (sk-ant-usr-, sk-ant-svc-) may need a Bearer header as well as x-api-key.
        Standard keys use x-api-key only. An optional workspace id is sent for multi-workspace keys."""
        ws = self.s.workspace_for(index)
        headers = {"anthropic-workspace-id": ws} if ws else {}
        if both:  # Bearer as the credential, x-api-key added explicitly (the SDK accepts only one credential)
            return anthropic.Anthropic(auth_token=key, max_retries=3, timeout=900,
                                       default_headers=headers | {"x-api-key": key})
        return anthropic.Anthropic(api_key=key, max_retries=3, timeout=900, default_headers=headers or None)

    def _pick(self) -> int:
        spend = spend_by_key()
        if sum(spend.values()) >= self.s.monthly_spend_cap_usd:
            raise BudgetExceeded(f"monthly cap ${self.s.monthly_spend_cap_usd} reached")
        for i, until in list(self._rest.items()):
            if until < time.time():
                self._rest.pop(i, None)
                self._skip.discard(i)
        live = [i for i in range(len(self.clients)) if i not in self._skip]
        if not live:                    # all of them rest: the one that is due back first, not the one without credit
            return min(range(len(self.clients)), key=lambda i: self._rest.get(i, 0.0))
        # Use the key with the most credit left; once every key's credit is used, spend paid up to the cap.
        return max(live, key=lambda i: self.s.credit_for(i) - spend.get(i, 0.0))

    def _record(self, idx: int, model: str, purpose: str, resp: Any) -> None:
        searches = 0
        stu = getattr(resp.usage, "server_tool_use", None)
        if stu is not None:
            searches = getattr(stu, "web_search_requests", 0) or 0
        self._unbooked.append(dict(
            ts=utcnow(), key_index=idx, model=model, purpose=purpose,
            input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens,
            cache_read_tokens=getattr(resp.usage, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(resp.usage, "cache_creation_input_tokens", 0) or 0,
            web_searches=searches, cost_usd=_cost(model, resp.usage, searches),
        ))
        try:
            self._book()
        except Exception:               # the answer is paid for: it is used all the same
            log.exception("the cost of %s could not be written down", purpose)

    def _final(self, st: Any, c: Any, purpose: str, model: str) -> Any:
        """The finished answer. When a stream breaks off in the middle, what came until then is paid: the service has reported the input, and the output is at least the letters we have seen
        (four to a token; thinking that is not shown is missing, so it is rather too little)."""
        try:
            return st.get_final_message()
        except Exception:
            with contextlib.suppress(Exception):            # nothing had come yet; and a fault in here must not hide the real one
                half = st.current_message_snapshot
                seen = sum(len(str(getattr(b, k, None) or "")) for b in half.content for k in ("text", "thinking", "input"))
                searches = sum(b.type == "server_tool_use" and b.name == "web_search" for b in half.content)
                usage = half.usage.model_copy(update={"output_tokens": max(half.usage.output_tokens, seen // 4), "server_tool_use": SimpleNamespace(web_search_requests=searches)})
                self._record(self.clients.index(c), model, purpose, SimpleNamespace(usage=usage))
            raise

    def _book(self) -> None:
        """A full disk or a locked database: what a call cost is written down before the next one is made, or there is none. Otherwise every
        limit sees a month without spending while the jobs, which cannot file what they get, ask and pay again for ever."""
        with self._booking:
            while self._unbooked:
                with session() as s:
                    s.add(ApiUsage(**self._unbooked[0]))
                self._unbooked.pop(0)

    def _call(self, purpose: str, model: str, fn: Any, talk: dict[str, int] | None = None) -> Any:
        self._book()
        try:
            return self._ask(purpose, model, fn, talk)
        except NoAnswer:
            raise
        except Exception as e:
            failing[model] = [failing.get(model, [utcnow()])[0], utcnow(), str(e)[:300]]
            raise

    def _ask(self, purpose: str, model: str, fn: Any, talk: dict[str, int] | None = None) -> Any:
        """talk: pass the same empty dict to every call of one conversation. It then stays on the account that began it: the prompt
        cache, the model's thinking and stored search results do not work in another account. When that account stops working and there is
        another one, talk["stopped"] is set and the error raised: the caller decides how to go on. Without another one the call is repeated."""
        def stop(e: Exception, seconds: float = SKIP_SECONDS) -> None:
            self._skip.add(idx)
            self._rest[idx] = time.time() + seconds
            if talk and len(self._skip) < len(self.clients):
                talk["stopped"] = 1
                raise e
        for _ in range(2 * len(self.clients) + 1):
            idx = self._pick()
            if talk:
                idx = talk["key"]
            try:
                resp = fn(self.clients[idx])
            except anthropic.AuthenticationError as e:
                if idx not in self._both and not self.keys[idx].startswith("sk-ant-api"):
                    self._both.add(idx)
                    self.clients[idx] = self._make(self.keys[idx], both=True, index=idx)
                    last = e
                    continue  # retry the same key with both auth headers
                last = e
                stop(e)
                if len(self._skip) >= len(self.clients):
                    raise KeysRejected(f"Every Anthropic key was rejected (401). Check them in the Console. Last: {e}")
                continue
            except anthropic.APIStatusError as e:
                if "not scoped to a workspace" in str(e):
                    raise RuntimeError(
                        "These keys are organisation-scoped, so each needs its workspace ID. In the Console open "
                        "Settings > Workspaces, copy each org's workspace ID (wrkspc_...), then send: "
                        "/set ANTHROPIC_WORKSPACE_IDS wrkspc_first,wrkspc_second (same order as your keys)") from e
                broke = _out_of_money(e)
                if not broke and e.status_code not in (403, 429):
                    raise
                last = e
                stop(e, 900 if e.status_code == 429 and not broke else SKIP_SECONDS)
                if broke and len(self._skip) >= len(self.clients):
                    raise
                continue
            if talk is not None:
                talk["key"] = idx
            failing.pop(model, None)
            self._record(idx, model, purpose, resp)
            if resp.stop_reason == "refusal":
                raise NoAnswer(f"{purpose}: model refused")
            return resp
        raise last  # noqa: F821

    def _begin_again(self, run: Any) -> Any:
        """Run a whole conversation. If its account stops working half way (limit, credit), begin it again on another one, once."""
        talk: dict[str, int] = {}
        try:
            return run(talk)
        except anthropic.APIStatusError as e:
            if "stopped" not in talk:
                raise
            log.warning("conversation begun again on another key: %s", type(e).__name__)
        return run({})

    def parse(self, purpose: str, model: str, system: str, user: str, schema: type[T],
              effort: str | None = None, max_tokens: int = 16000) -> T:
        """Single structured call. System prompt is cached so repeated triage is cheap."""
        kw: dict[str, Any] = dict(
            model=model, max_tokens=max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user}],
        )
        kw["output_config"] = {"format": {"type": "json_schema", "schema": anthropic.transform_schema(schema.model_json_schema())}}
        if effort:
            kw["output_config"]["effort"] = effort
        if max_tokens <= 4000:              # a short answer takes seconds. Fifteen minutes, four times over, held up the armed price orders, the rules and the news for an hour
            kw["timeout"] = 180
        # create() and not the SDK's parse(): parse() raises on a cut-off or invalid answer before its cost can be recorded.
        def ask(c: anthropic.Anthropic) -> Any:
            if max_tokens <= 24000:
                return c.messages.create(**kw)
            with c.messages.stream(**kw) as st:         # a long answer without a stream runs into the time-out of 900 seconds, and the SDK then asks (and we pay) three times more, which nobody books
                return self._final(st, c, purpose, model)
        resp = self._call(purpose, model, ask)
        text = "".join(b.text for b in resp.content if b.type == "text")
        if resp.stop_reason == "max_tokens":
            raise CutShort(f"{purpose}: answer cut off at {max_tokens} tokens")
        if resp.stop_reason not in ("end_turn", "stop_sequence") or not text:
            raise NoAnswer(f"{purpose}: no parsed output (stop_reason={resp.stop_reason})")
        return schema.model_validate_json(text)

    def research(self, purpose: str, model: str, system: str, user: str,
                 effort: str = "high", max_searches: int = 15, max_continuations: int = 5) -> str:
        """Agentic research turn with server-side web search and fetch. Returns the final text."""
        from . import sources
        basic = "haiku" in model   # dynamic-filtering web tools need Opus/Sonnet
        tools = [{"type": "web_search_20250305" if basic else "web_search_20260209", "name": "web_search", "max_uses": max_searches}]
        if not basic:
            tools.append({"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": max_searches} | sources.not_for_web_fetch())
        extra: dict[str, Any] = {}
        if model in FALLBACK_MODELS:
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}

        def converse(talk: dict[str, int]) -> str:
            messages: list[dict[str, Any]] = [{"role": "user", "content": user}]
            box: dict[str, str] = {}            # the search tools' working place at Anthropic; without it a resumed search starts empty
            parts: list[Any] = []

            def run(c: anthropic.Anthropic) -> Any:
                with c.beta.messages.stream(
                    model=model, max_tokens=64000, tools=tools, messages=messages,
                    system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                    output_config={"effort": effort}, cache_control={"type": "ephemeral"}, **extra, **box,
                ) as st:
                    return self._final(st, c, purpose, model)

            for _ in range(max_continuations):
                resp = self._call(purpose, model, run, talk)
                parts.append(resp)
                if resp.stop_reason != "pause_turn":
                    break
                messages.append({"role": "assistant", "content": resp.content})     # every part stays: a later one can hold the result of a search begun in this one
                if getattr(resp, "container", None):
                    box["container"] = resp.container.id
            return _said(parts)

        return self._begin_again(converse)

    def agent(self, purpose: str, model: str, system: str, user: str, tools: list[dict[str, Any]],
              run_tool: Any, effort: str = "high", max_turns: int = 30, max_searches: int = 12,
              max_fetches: int | None = None) -> str:
        """Agent loop: server web tools plus our own data tools. Returns the final text.
        run_tool(name, input) -> str executes client-side tools; errors go back as is_error results.
        The last of max_turns is for the answer: a model that kept searching to the end used to return nothing at all."""
        # Dynamic-filtering web tools need Opus/Sonnet; Haiku gets the basic versions.
        from . import sources
        basic = "haiku" in model
        server = []
        if max_searches:
            server.append({"type": "web_search_20250305" if basic else "web_search_20260209", "name": "web_search",
                           "max_uses": max_searches})
        fetches = max_searches if max_fetches is None else max_fetches
        if fetches:
            server.append({"type": "web_fetch_20250910" if basic else "web_fetch_20260209", "name": "web_fetch",
                           "max_uses": fetches} | sources.not_for_web_fetch())
        all_tools = [*server, *tools]
        extra: dict[str, Any] = {}
        if model in FALLBACK_MODELS:
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        sys_blocks = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]

        def converse(talk: dict[str, int]) -> str:
            messages: list[dict[str, Any]] = [{"role": "user", "content": user}]
            more: dict[str, Any] = {}
            parts: list[Any] = []

            def call(c: anthropic.Anthropic) -> Any:
                with c.beta.messages.stream(model=model, max_tokens=32000, system=sys_blocks, tools=all_tools,
                                            messages=messages, output_config={"effort": effort},
                                            cache_control={"type": "ephemeral"}, **extra, **more) as st:
                    return self._final(st, c, purpose, model)

            for turn in range(1, max_turns + 2):
                resp = self._call(purpose, model, call, talk)
                parts.append(resp)
                messages.append({"role": "assistant", "content": resp.content})
                if getattr(resp, "container", None):
                    more["container"] = resp.container.id
                if resp.stop_reason == "pause_turn":
                    continue
                if resp.stop_reason != "tool_use":
                    break
                parts = []
                results = []
                for b in resp.content:
                    if b.type == "tool_use":
                        try:
                            out, err = run_tool(b.name, b.input), False
                        except Exception as e:  # tool failures go back to the model, never crash the run
                            out, err = f"Error: {e}", True
                        results.append({"type": "tool_result", "tool_use_id": b.id, "content": out, "is_error": err})
                done = {getattr(b, "tool_use_id", None) for b in resp.content}
                if turn >= max_turns - 1 and all(b.id in done for b in resp.content if b.type == "server_tool_use"):   # no text while a search is waiting to run
                    results.append({"type": "text", "text": "That was the last tool call. Write your final answer now, from what you have."})
                    if turn >= max_turns:       # asked once and still searching. Not at first: it makes the whole conversation count as new (no cache)
                        more["tool_choice"] = {"type": "none"}
                messages.append({"role": "user", "content": results})
            return _said(parts)

        return self._begin_again(converse)


_claude: Claude | None = None


def claude() -> Claude:
    global _claude
    if _claude is None:
        _claude = Claude()
    return _claude
