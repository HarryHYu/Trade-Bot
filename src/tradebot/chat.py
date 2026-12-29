"""Telegram chat with Claude. It can read the bot's database and knowledge, check the account,
research, make charts and send files. Changes to rules come back as a proposal you confirm."""
from __future__ import annotations

import base64
import json
import logging
import re
import uuid
from pathlib import Path
from typing import Any

import anthropic
from sqlalchemy import text as sqltext

from . import sources
from .config import get_settings, load_yaml
from .db import ChatTurn, kv_get, kv_set, log_decision, select, session
from .llm import claude

log = logging.getLogger(__name__)
OUT_DIR = Path("data/outbox")

SYSTEM = """You are the trading desk's partner, chatting with the owner on Telegram. Talk like a sharp,
direct colleague: short messages, plain text (Telegram does not render markdown tables), no fluff.

Each owner message starts with a [Desk status: ...] line with live facts (what is connected, spend, counts). Trust
it over assumptions, and say plainly what you cannot do yet because something is not connected.

You run inside the desk's own system and have tools for it: the database (items, leads, theses,
proposals, predictions, decisions, api_usage), the knowledge base (security profiles, situations,
lessons, type briefings), the broker account, web search, charts and files. Use them instead of guessing,
and say when something is not in the data. The owner may send photos, screenshots, PDFs and files:
read them properly.

You can start or stop watching any source (add_source/list_sources/remove_source) when the owner asks, or when the
conversation shows something worth tracking. If a source needs an account or API key, tell the owner exactly where
to sign up and which .env variable the key goes in.

You never place trades or change rules directly. To change any setting, risk limit or strategy rule, call
propose_change; the owner confirms with a button. API keys are never handled in chat: tell the owner to send
/setkey NAME value (the bot deletes that message). Paper vs live is never changed from chat."""

TOOLS: list[dict[str, Any]] = [
    {"type": "web_search_20260209", "name": "web_search", "max_uses": 10},
    {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 10},
    {"name": "sql_query", "description": "Read-only SQL (SQLite) over the desk database. Tables: items, leads, theses, "
     "proposals, predictions, decisions, api_usage, chat_turns. Max 100 rows returned.",
     "input_schema": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}},
    {"name": "list_knowledge", "description": "List files in the knowledge base.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "read_knowledge", "description": "Read a knowledge base file by its relative path.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}},
    {"name": "account", "description": "Broker account equity, day P&L and open positions.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "scorecard", "description": "The desk's paper ledger: every trade, prediction and idea with how it scored "
     "(full markdown report), plus the daily review and today's API budget.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "price_chart", "description": "Make a daily price chart PNG for a US ticker and send it to the owner.",
     "input_schema": {"type": "object", "properties": {"symbol": {"type": "string"}, "days": {"type": "integer"}},
                      "required": ["symbol"]}},
    {"name": "send_file", "description": "Send a file to the owner: a knowledge path, or new content you write "
     "(e.g. a CSV or notes). Give either path, or filename plus content.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "filename": {"type": "string"},
                                                       "content": {"type": "string"}, "caption": {"type": "string"}}}},
    {"name": "add_source", "description": "Start watching something: kind is one of rss, news_query, subreddit, "
     "youtube_channel, web_page, sec_ticker, steam_app, roblox_game. key is the URL, query, subreddit name, channel id, "
     "ticker or app id.",
     "input_schema": {"type": "object", "properties": {"kind": {"type": "string"}, "key": {"type": "string"},
                                                       "name": {"type": "string"}, "ticker": {"type": "string"},
                                                       "reason": {"type": "string"}}, "required": ["kind", "key"]}},
    {"name": "list_sources", "description": "List everything currently being watched, with ids.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "remove_source", "description": "Stop watching a source by id.",
     "input_schema": {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]}},
    {"name": "propose_change", "description": "Propose changing any bot setting. target is 'risk' (config/risk.yaml), "
     "'strategy' (config/strategy.yaml) or 'setting' (spend cap, diligence per day, models, efforts, approval mode, etc.; "
     "see show_settings). The owner confirms by button. API keys are never set here: tell the owner to use /setkey.",
     "input_schema": {"type": "object", "properties": {"target": {"type": "string", "enum": ["risk", "strategy", "setting"]},
                                                       "key": {"type": "string"}, "value": {}, "reason": {"type": "string"}},
                      "required": ["target", "key", "value", "reason"]}},
    {"name": "show_settings", "description": "Current settings, risk limits and strategy rules, and which API keys are set.",
     "input_schema": {"type": "object", "properties": {}}},
]


class Ctx:
    """Collects files and buttons the tools want sent alongside the reply."""
    def __init__(self) -> None:
        self.files: list[tuple[Path, str]] = []
        self.buttons: list[list[dict[str, str]]] = []


def _kroots() -> list[Path]:
    """The desk's knowledge base, and the bot's own notes, which are laid out the same way."""
    return [get_settings().knowledge_dir.resolve(), get_settings().notes_dir.resolve()]


def _safe_paths(rel: str) -> list[Path]:
    ps = [(root / rel).resolve() for root in _kroots()]
    if not all(p.is_relative_to(root) for p, root in zip(ps, _kroots())):
        raise ValueError("path outside knowledge base")
    return [p for p in ps if p.is_file()] or ps[:1]


def run_tool(name: str, inp: dict[str, Any], ctx: Ctx) -> str:
    if name == "sql_query":
        q = inp["sql"].strip().rstrip(";")
        if not re.match(r"(?is)^\s*(select|with)\b", q) or ";" in q:
            return "Only a single SELECT is allowed."
        from .db import _engine, init_db
        if _engine is None:
            init_db()
        from . import db as dbmod
        if dbmod._engine.dialect.name == "sqlite":
            # A separate read-only connection: nothing about it can leak into the pool the bot writes with.
            import sqlite3
            path = dbmod._engine.url.database
            con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
            try:
                con.row_factory = sqlite3.Row
                rows = [dict(r) for r in con.execute(q).fetchmany(100)]
            finally:
                con.close()
        else:
            with dbmod._engine.connect() as c:
                rows = [dict(r) for r in c.execute(sqltext(q)).mappings().fetchmany(100)]
        return json.dumps(rows, default=str)[:30000]
    if name == "list_knowledge":
        return "\n".join(sorted({str(p.relative_to(root)) for root in _kroots() for p in root.rglob("*") if p.is_file()}))[:20000]
    if name == "read_knowledge":
        return "\n\n".join(p.read_text()[:40000] for p in _safe_paths(inp["path"]))
    if name == "scorecard":
        from . import budget, ledger, review
        return (review.build() + "\n\n" + budget.status() + "\n\n" + ledger.report(chart=False))[:60000]
    if name == "account":
        from .broker import get_broker
        b = get_broker()
        a = b.account()
        return json.dumps({"equity": a["equity"], "last_equity": a["last_equity"], "cash": a["cash"],
                           "positions": [{k: p[k] for k in ("symbol", "qty", "avg_entry_price", "market_value", "unrealized_pl")}
                                         for p in b.positions()]})
    if name == "price_chart":
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from .broker import get_broker
        sym = inp["symbol"].upper()
        from . import market
        bars = [{"t": b["t"].isoformat(), "c": b["c"]} for b in market.bars(sym, "1y")][-int(inp.get("days") or 120):]
        if not bars:
            return f"No bars for {sym}."
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        fig, ax = plt.subplots(figsize=(9, 4.5), dpi=120)
        ax.plot([b["t"][:10] for b in bars], [b["c"] for b in bars], color="#2b6cb0")
        ax.set_title(f"{sym} daily close")
        ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(6))
        ax.grid(alpha=0.3)
        fig.tight_layout()
        path = OUT_DIR / f"{sym}-{uuid.uuid4().hex[:6]}.png"
        fig.savefig(path)
        plt.close(fig)
        ctx.files.append((path, f"{sym}, last {len(bars)} days"))
        return f"Chart made and will be sent. Last close {bars[-1]['c']}, first {bars[0]['c']}."
    if name == "send_file":
        if inp.get("path"):
            p = _safe_paths(inp["path"])[-1]
        else:
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            fname = re.sub(r"[^\w.\-]", "_", inp.get("filename") or "notes.txt")
            p = OUT_DIR / fname
            p.write_text(inp.get("content", ""))
        ctx.files.append((p, inp.get("caption", "")))
        return f"{p.name} will be sent."
    if name == "add_source":
        from . import sources as reg
        return reg.add(inp["kind"], inp["key"], inp.get("name", ""), ticker=inp.get("ticker"),
                       reason=inp.get("reason", ""), added_by="owner")
    if name == "list_sources":
        from . import sources as reg
        return "\n".join(f"#{s.id} {s.kind}: {s.name or s.key} ({s.added_by})" for s in reg.list_active())[:20000] or "None"
    if name == "remove_source":
        from . import sources as reg
        return reg.remove(int(inp["id"]))
    if name == "show_settings":
        from .config import EDITABLE_SETTINGS, SECRET_SETTINGS
        s = get_settings()
        return json.dumps({"settings": {n: getattr(s, n) for n in sorted(EDITABLE_SETTINGS)},
                           "keys_set": {n: bool(getattr(s, n)) for n in sorted(SECRET_SETTINGS)},
                           "risk": load_yaml("risk.yaml"), "strategy": load_yaml("strategy.yaml")}, default=str)
    if name == "propose_change":
        from .config import EDITABLE_SETTINGS, same_kind
        target = inp.get("target", "risk")
        if target == "setting":
            if inp["key"].lower() not in EDITABLE_SETTINGS:
                return f"Not changeable here. Settings: {', '.join(sorted(EDITABLE_SETTINGS))}. Keys use /setkey."
            old = getattr(get_settings(), inp["key"].lower())
        else:
            cfg = load_yaml(f"{target}.yaml")
            if inp["key"] not in cfg:
                return f"Unknown key. Valid {target} keys: {', '.join(cfg)}"
            old = cfg[inp["key"]]
            try:
                inp = inp | {"value": same_kind(old, inp["value"])}
            except (ValueError, TypeError) as e:
                return f"Not a valid value for {inp['key']}: {e}"
        cid = uuid.uuid4().hex[:8]
        with session() as db:
            kv_set(db, f"cfg:{cid}", json.dumps(inp | {"target": target}))
        ctx.buttons += [[{"text": f"Set {inp['key']} = {inp['value']}"[:60], "callback_data": f"c:{cid}"},
                         {"text": "Cancel", "callback_data": f"x:{cid}"}]]
        return f"Proposal shown to the owner: {target}.{inp['key']} {old} -> {inp['value']}."
    return f"Unknown tool {name}"


def apply_change(cid: str, by: str) -> str:
    from .config import set_override, set_rule
    from .db import kv_get
    with session() as db:
        raw = kv_get(db, f"cfg:{cid}")
        if not raw:
            return "That change expired or was already handled."
        ch = json.loads(raw)
        kv_set(db, f"cfg:{cid}", "")
        target = ch.get("target", "risk")
        try:                # both are kept on the data volume: a change inside the git checkout would block the updates
            old, new = (getattr(get_settings(), ch["key"].lower()), set_override(ch["key"], ch["value"])) if target == "setting" else \
                set_rule(target, ch["key"], ch["value"])
        except Exception as e:
            return f"Could not apply: {e}"
        log_decision(db, "config_change", ch["key"], target=target, old=old, new=new, reason=ch["reason"], by=by)
    return f"Done: {ch['key']} {old} -> {new}"


def media_block(data: bytes, filename: str, mime: str | None) -> dict[str, Any] | None:
    b64 = base64.standard_b64encode(data).decode()
    mime = mime or ""
    if mime.startswith("image/") or filename.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
        mt = mime if mime.startswith("image/") else "image/jpeg"
        return {"type": "image", "source": {"type": "base64", "media_type": mt, "data": b64}}
    if mime == "application/pdf" or filename.lower().endswith(".pdf"):
        return {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": b64}}
    try:
        return {"type": "text", "text": f"FILE {filename}:\n{data.decode('utf-8')[:200000]}"}
    except UnicodeDecodeError:
        return None


def _history(thread: str, n: int = 30) -> list[dict[str, Any]]:
    with session() as db:
        rows = db.scalars(select(ChatTurn).where(ChatTurn.thread == thread)
                          .order_by(ChatTurn.id.desc()).limit(n)).all()[::-1]
    for i in range(len(rows) - 1, -1, -1):
        if rows[i].text == "--- new conversation ---":
            rows = rows[i + 1:]
            break
    msgs: list[dict[str, Any]] = []
    for r in rows:  # merge consecutive same-role turns; history must start with user
        if msgs and msgs[-1]["role"] == r.role:
            msgs[-1]["content"] += "\n" + r.text
        elif msgs or r.role == "user":
            msgs.append({"role": r.role, "content": r.text})
    if msgs and msgs[-1]["role"] == "user":
        msgs.pop()
    # Cap history by size too (~40k chars, about 10k tokens): drop the oldest exchanges first.
    while sum(len(m["content"]) for m in msgs) > 40000 and len(msgs) > 2:
        msgs = msgs[2:]
    return msgs


def status_line() -> str:
    """Live facts about the desk, sent with every message (after the cache breakpoint, so it costs little)."""
    from sqlalchemy import func
    from .db import Item, Lead, Proposal, Thesis, Source
    from .llm import spend_by_key
    s = get_settings()
    try:
        with session() as db:
            items = db.scalar(select(func.count()).select_from(Item)) or 0
            leads = db.scalar(select(func.count()).select_from(Lead)) or 0
            theses = db.scalar(select(func.count()).select_from(Thesis).where(Thesis.status == "open")) or 0
            props = db.scalar(select(func.count()).select_from(Proposal).where(Proposal.state.in_(["proposed", "filled"]))) or 0
            srcs = db.scalar(select(func.count()).select_from(Source).where(Source.active.is_(True))) or 0
            paused = kv_get(db, "research_paused", "0") == "1"
        spend = sum(spend_by_key().values())
    except Exception:
        items = leads = theses = props = srcs = 0
        paused = False
        spend = 0.0
    from .broker import broker_label
    broker = broker_label()
    missing = [n for n, v in (("Reddit", s.reddit_client_id), ("YouTube", s.youtube_api_key)) if not v]
    return (f"[Desk status: broker {broker}; Claude keys {len(s.api_keys)}; API spend this month ${spend:.2f} of "
            f"${s.monthly_spend_cap_usd:.0f} cap; sources {srcs}; items collected {items}; leads {leads}; open theses {theses}; "
            f"open proposals/positions {props}; approval mode {s.approval_mode}"
            + ("; ALL AI JOBS PAUSED by owner (/unpause to restart)" if paused else f"; AI jobs on: {s.enabled_jobs}")
            + (f"; not connected: {', '.join(missing)}" if missing else "") + "]")


def _portable(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The conversation without what only the account that made it can read: thinking, stored search results, citations into them."""
    out = []
    for m in messages:
        if m["role"] == "assistant" and not isinstance(m["content"], str):
            kept: list[dict[str, Any]] = []
            for b in m["content"]:
                b = b if isinstance(b, dict) else b.model_dump()
                if b["type"] == "text" and b["text"].strip():
                    kept.append({"type": "text", "text": b["text"]})
                elif b["type"] == "tool_use":
                    kept.append({k: b[k] for k in ("type", "id", "name", "input")})
            if not kept:
                continue
            m = {"role": "assistant", "content": kept}
        out.append(m)
    while out and out[-1]["role"] == "assistant":      # a turn that was still going on is done again
        out.pop()
    return out


def reply(thread: str, user_text: str, media: list[dict[str, Any]]) -> tuple[str, Ctx]:
    s = get_settings()
    ctx = Ctx()
    content: list[dict[str, Any]] = [*media, {"type": "text", "text": f"{status_line()}\n\n{user_text or '(see attached)'}"}]
    messages = _history(thread) + [{"role": "user", "content": content}]
    note = user_text + (f" [sent {len(media)} attachment(s)]" if media else "")
    with session() as db:
        db.add(ChatTurn(thread=thread, role="user", text=note or "(attachment)"))
    system = [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}]
    resp = None
    talk: dict[str, int] = {}                       # one conversation, one account
    for _ in range(15):
        def call(c: Any) -> Any:
            return c.beta.messages.create(
                model=s.chat_model, max_tokens=16000, system=system, tools=[t | sources.not_for_web_fetch() if t["name"] == "web_fetch" else t for t in TOOLS], messages=messages,
                output_config={"effort": s.chat_effort}, cache_control={"type": "ephemeral"},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        try:
            resp = claude()._call("chat", s.chat_model, call, talk)
        except anthropic.APIStatusError:
            if "stopped" not in talk:
                raise
            talk.clear()                            # that account stopped working: carry on with another, tools have already run
            messages = _portable(messages)
            resp = claude()._call("chat", s.chat_model, call, talk)
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason == "pause_turn":
            continue
        if resp.stop_reason != "tool_use":
            break
        results = []
        for b in resp.content:
            if b.type == "tool_use":
                try:
                    out, err = run_tool(b.name, b.input, ctx), False
                except Exception as e:
                    out, err = f"Error: {e}", True
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out, "is_error": err})
        messages.append({"role": "user", "content": results})
    text = "\n".join(b.text for b in (resp.content if resp else []) if b.type == "text").strip() or "(no reply)"
    with session() as db:
        db.add(ChatTurn(thread=thread, role="assistant", text=text))
    return text, ctx
