"""Telegram: one bot. In a group with Topics enabled it creates Proposals, Alerts, Brief, Research and
Chat topics and posts each kind of message in its own thread. In a DM everything lands in the DM.
Any non-command message is a conversation with Claude, including photos and files."""
from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx

from .config import get_settings, load_yaml
from .db import Proposal, Thesis, kv_get, kv_set, log_decision, select, session

log = logging.getLogger(__name__)
TOPICS = ["Proposals", "Alerts", "Brief", "Research", "Chat"]
_pool = ThreadPoolExecutor(max_workers=3)


def _url(method: str) -> str:
    return f"https://api.telegram.org/bot{get_settings().telegram_bot_token}/{method}"


def _api(method: str, files: dict[str, Any] | None = None, **body: Any) -> Any:
    if not get_settings().telegram_bot_token:
        return None
    if files:
        r = httpx.post(_url(method), data={k: str(v) for k, v in body.items()}, files=files, timeout=120)
    else:
        r = httpx.post(_url(method), json=body, timeout=60)
    j = r.json()
    if not j.get("ok"):
        log.warning("telegram %s failed: %s", method, j)
    return j


def topic_id(name: str) -> int | None:
    with session() as db:
        v = kv_get(db, f"tg_topic:{name}")
    return int(v) if v else None


def setup_topics() -> None:
    """Create the topics once if the chat is a forum group. Safe to call every start."""
    s = get_settings()
    info = _api("getChat", chat_id=s.telegram_chat_id)
    if not info or not info.get("result", {}).get("is_forum"):
        return
    for name in TOPICS:
        if topic_id(name) is None:
            r = _api("createForumTopic", chat_id=s.telegram_chat_id, name=name)
            if r and r.get("ok"):
                with session() as db:
                    kv_set(db, f"tg_topic:{name}", str(r["result"]["message_thread_id"]))


def _target(topic: str | None, thread_id: int | None) -> dict[str, Any]:
    body: dict[str, Any] = {"chat_id": get_settings().telegram_chat_id}
    tid = thread_id if thread_id is not None else (topic_id(topic) if topic else None)
    if tid:
        body["message_thread_id"] = tid
    return body


def send(text: str, buttons: list[list[dict[str, str]]] | None = None, topic: str | None = "Alerts",
         thread_id: int | None = None) -> None:
    for i in range(0, max(len(text), 1), 4000):
        body = _target(topic, thread_id) | {"text": text[i:i + 4000], "disable_web_page_preview": True}
        if buttons and i + 4000 >= len(text):
            body["reply_markup"] = {"inline_keyboard": buttons}
        _api("sendMessage", **body)


def send_file(path: Path, caption: str = "", topic: str | None = "Chat", thread_id: int | None = None) -> None:
    is_img = path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
    method, field = ("sendPhoto", "photo") if is_img else ("sendDocument", "document")
    with path.open("rb") as f:
        _api(method, files={field: (path.name, f)}, caption=caption[:1000], **_target(topic, thread_id))


def announce_new_proposals() -> None:
    with session() as db:
        rows = db.scalars(select(Proposal).where(Proposal.state == "proposed", Proposal.role == "main",
                                                 Proposal.note == "")).all()
        for p in rows:
            th = db.get(Thesis, p.thesis_id)
            hedges = db.scalars(select(Proposal).where(Proposal.parent_id == p.id)).all()
            hedge_txt = "".join(f"\nHedge: {h.side} {h.qty:g} {h.symbol}" for h in hedges)
            checks = " ".join(f"{c['name']}:{c['verdict']}" for c in th.checks)
            send(f"PROPOSAL #{p.id} [{th.tier.upper()}]\n{p.side.upper()} {p.qty:g} {p.symbol} @ ~{p.entry_ref_price:.2f}"
                 f"\nStop {p.stop_price:.2f}  Target {p.take_profit:.2f}  Risk ${p.risk_usd:.0f}{hedge_txt}"
                 f"\nExit plan: stop to breakeven at +0.75R, trail from +1R, time stop {load_yaml('strategy.yaml').get('default_time_stop_days', 5)} trading days"
                 f"{'  [FAST LANE]' if (th.meta or {}).get('fast') else ''}"
                 f"\n\nDriver: {th.driver}\nP={th.probability:.0%} move={th.expected_move_pct:.0f}% {th.horizon_days}d"
                 f"\nChecks: {checks}\n\n{th.summary[:1200]}\n\nAsk about it in Chat.",
                 [[{"text": "Approve", "callback_data": f"a:{p.id}"}, {"text": "Reject", "callback_data": f"r:{p.id}"}]],
                 topic="Proposals")
            p.note = "announced"


def announce_new_theses() -> None:
    """Every new thesis goes to Research; big-tier ones also go to Alerts as an OH SHIT."""
    with session() as db:
        rows = db.scalars(select(Thesis).where(Thesis.status == "open")).all()
        for th in rows:
            if (th.meta or {}).get("announced"):
                continue
            checks = " ".join(f"{c['name']}:{c['verdict']}" for c in th.checks)
            body = (f"[{th.tier.upper()}] {th.ticker} {th.direction.upper()}  P={th.probability:.0%}  "
                    f"move {th.expected_move_pct:.0f}%  {th.horizon_days}d\nDriver: {th.driver}\n"
                    f"Mechanism: {th.mechanism}\nChecks: {checks}\nCatalysts: {'; '.join(th.catalysts)}\n"
                    f"Kill if: {'; '.join(th.kill_criteria)}\nHedge idea: {(th.meta or {}).get('hedge_idea', '')}\n\n{th.summary}")
            dil = (th.meta or {}).get("diligence_run")
            if dil:
                verdicts = " ".join(f"{r['dimension']}:{r['verdict']}" for r in dil["reports"])
                checks = dil["verification"]["checks"]
                ok = sum(c["status"] == "confirmed" for c in checks)
                body += (f"\n\nDILIGENCE (8 specialists + fact check): {verdicts}\n"
                         f"Claims confirmed {ok}/{len(checks)}. Caps: {'; '.join(dil['cap_reasons']) or 'none'}\n"
                         f"Judge: {dil['verdict']['reasoning'][:800]}")
            send(body, topic="Research")
            if th.tier == "big":
                send(f"OH SHIT: {th.ticker} {th.direction}. {th.driver}\nFull thesis in Research.", topic="Alerts")
            th.meta = (th.meta or {}) | {"announced": True}


def redact(text: str) -> str:
    """Never echo a secret back: replace every configured secret value (and anything token-shaped) with ***."""
    import re
    from .config import SECRET_SETTINGS
    s = get_settings()
    for n in SECRET_SETTINGS:
        for v in str(getattr(s, n, "") or "").replace(",", " ").split():
            if len(v) >= 8:
                text = text.replace(v, "***")
    return re.sub(r"(github_pat_|ghp_|sk-ant-)[A-Za-z0-9_\-]+", r"\1***", text)


def _setkey(text: str) -> str:
    from .config import SECRET_SETTINGS, set_override
    parts = text.split(maxsplit=2)
    if len(parts) < 3:
        return "Usage: /setkey NAME value  (e.g. /setkey ANTHROPIC_API_KEYS key1,key2). Your message was deleted."
    name = parts[1].lower()
    if name not in SECRET_SETTINGS:
        return f"/setkey is for secrets: {', '.join(sorted(n.upper() for n in SECRET_SETTINGS))}. Use /set for others."
    value = parts[2].strip().split()[0]   # first token only: a second line (e.g. "/export") must not join the secret
    try:
        set_override(name, value)
    except Exception:
        return f"Could not save {name.upper()} (value hidden)."
    with session() as db:
        log_decision(db, "setting_changed", name, secret=True)
    return f"Saved {name.upper()} (hidden). Your message was deleted."


def _settings_text() -> str:
    from .config import EDITABLE_SETTINGS, SECRET_SETTINGS
    s = get_settings()
    lines = ["SETTINGS (change with /set NAME value, or ask in Chat)"]
    lines += [f"{n.upper()} = {getattr(s, n)}" for n in sorted(EDITABLE_SETTINGS)]
    lines.append("\nKEYS (set with /setkey NAME value)")
    lines += [f"{n.upper()}: {'set' if getattr(s, n) else 'missing'}" for n in sorted(SECRET_SETTINGS)]
    return "\n".join(lines)


HELP = ("Just talk to me, or send photos and files.\n"
        "/status  /positions  /halt  /flatten  /resume  /pause  /unpause  /missions  /scorecard  /ledger  /budget  /selftest  /export  /armed  /mode manual|threshold|auto  /new (fresh chat)\n"
        "/settings  /set NAME value  /setkey NAME value (secrets; message auto-deleted)  /resetpaper [cash]")


def _command(text: str, thread: str) -> str:
    from .broker import Alpaca, get_broker
    from .execution import halt
    cmd, *args = text.strip().split()
    cmd = cmd.split("@")[0]
    if cmd == "/halt":
        halt(False)
        return "Halted. No new orders."
    if cmd == "/flatten":
        halt(True)
        return "Halted and flattening all positions."
    if cmd == "/resume":
        with session() as db:
            kv_set(db, "halted", "0")
            log_decision(db, "resume", "")
        return "Resumed."
    if cmd in ("/pause", "/unpause"):
        on = cmd == "/pause"
        with session() as db:
            kv_set(db, "research_paused", "1" if on else "0")
            log_decision(db, "research_paused" if on else "research_unpaused", "")
        return ("All AI jobs paused (triage, digests and any research). Chat, collectors and exits keep running. /unpause to restart."
                if on else f"AI jobs running: {get_settings().enabled_jobs}. Change with /set ENABLED_JOBS.")
    if cmd == "/missions":
        from .db import Mission
        from .explore import allowance_left
        with session() as db:
            ms = db.scalars(select(Mission).order_by(Mission.id.desc()).limit(12)).all()
        rows = [f"{m.status[:4]} {(m.dossier or {}).get('interest', '-')} {m.kind[:5]} {m.angle[:70]}" for m in ms]
        return f"Today's allowance left ${allowance_left():.2f}\n" + ("\n".join(rows) or "No missions yet.")
    if cmd == "/mode" and args and args[0] in ("manual", "threshold", "auto"):
        with session() as db:
            kv_set(db, "approval_mode", args[0])
            log_decision(db, "mode", args[0])
        return f"Approval mode is now {args[0]}."
    if cmd == "/resetpaper":
        from .simbroker import SimBroker
        SimBroker().reset(float(args[0]) if args else None)
        with session() as db:
            log_decision(db, "paper_reset", "", cash=args[0] if args else None)
        return f"Paper account reset to ${float(args[0]) if args else get_settings().sim_starting_cash:,.0f}. Positions cleared."
    if cmd == "/settings":
        return _settings_text()
    if cmd == "/set":
        from .config import EDITABLE_SETTINGS, set_override
        if len(args) < 2 or args[0].lower() not in EDITABLE_SETTINGS:
            return "Usage: /set NAME value. Names: " + ", ".join(sorted(n.upper() for n in EDITABLE_SETTINGS))
        try:
            v = set_override(args[0], " ".join(args[1:]))
        except Exception as e:
            return f"Could not set {args[0].upper()}: {e}"
        with session() as db:
            log_decision(db, "setting_changed", args[0].lower(), value=str(v))
        return f"{args[0].upper()} = {v}"
    if cmd == "/new":
        from .db import ChatTurn
        with session() as db:
            db.add(ChatTurn(thread=thread, role="assistant", text="--- new conversation ---"))
            kv_set(db, f"chat_reset:{thread}", str(int(time.time())))
        return "Fresh start."
    if cmd == "/status":
        a = get_broker().account()
        with session() as db:
            halted = kv_get(db, "halted") == "1"
            mode = kv_get(db, "approval_mode", get_settings().approval_mode)
            open_th = len(db.scalars(select(Thesis.id).where(Thesis.status == "open")).all())
        day = float(a["equity"]) - float(a["last_equity"])
        return (f"Equity ${float(a['equity']):,.0f}  day {day:+,.0f}\nOpen theses {open_th}  mode {mode}  "
                f"{'HALTED' if halted else 'running'}\nBroker: {__import__('tradebot.broker', fromlist=['x']).broker_label()}")
    if cmd == "/armed":
        from .db import ArmedOrder
        with session() as db:
            rows = db.scalars(select(ArmedOrder).order_by(ArmedOrder.id.desc()).limit(15)).all()
            return "\n".join(f"{o.status:9} {o.ticker} {o.direction} {o.kind}: {o.description[:90]}" for o in rows) or "No armed orders yet."
    if cmd == "/export":
        from . import feed
        try:
            return f"Exported to the desk-feed branch ({feed.export()[:8]})."
        except Exception as e:
            return f"Export failed: {redact(str(e))}"
    if cmd == "/selftest":
        from .selftest import run
        return run()
    if cmd == "/scorecard":
        from .review import build
        return build()
    if cmd == "/budget":
        from .budget import status
        return status()
    if cmd == "/ledger":
        from . import ledger
        ledger.report()
        send_file(Path(ledger._dir()) / "REPORT.md", caption="Full ledger: trades, predictions, ideas", thread_id=int(thread) if thread.isdigit() else None)
        png = Path(ledger._dir()) / "equity.png"
        if png.exists():
            send_file(png, caption="Paper equity vs SPY", thread_id=int(thread) if thread.isdigit() else None)
        return "Sent."
    if cmd == "/positions":
        ps = get_broker().positions()
        return "\n".join(f"{p['symbol']} {p['qty']} pnl {float(p['unrealized_pl']):+,.0f}" for p in ps) or "Flat."
    return HELP


def _download(file_id: str) -> tuple[bytes, str]:
    r = _api("getFile", file_id=file_id)
    path = r["result"]["file_path"]
    data = httpx.get(f"https://api.telegram.org/file/bot{get_settings().telegram_bot_token}/{path}", timeout=120).content
    return data, path.rsplit("/", 1)[-1]


def _chat(msg: dict[str, Any]) -> None:
    from .chat import media_block, reply
    tid = msg.get("message_thread_id")
    thread = str(tid or "dm")
    try:
        _api("sendChatAction", chat_id=msg["chat"]["id"], action="typing", **({"message_thread_id": tid} if tid else {}))
        media = []
        if msg.get("photo"):
            data, name = _download(msg["photo"][-1]["file_id"])
            media.append(media_block(data, name, "image/jpeg"))
        if msg.get("document"):
            d = msg["document"]
            if d.get("file_size", 0) > 20_000_000:
                send("That file is over Telegram's 20MB bot limit.", topic=None, thread_id=tid)
                return
            data, name = _download(d["file_id"])
            blk = media_block(data, d.get("file_name", name), d.get("mime_type"))
            if blk is None:
                send(f"I can't read {d.get('file_name')} (binary format). Send PDF, image or text.", topic=None, thread_id=tid)
                return
            media.append(blk)
        user_text = msg.get("text") or msg.get("caption") or ""
        rt = msg.get("reply_to_message") or {}
        quoted = rt.get("text") or rt.get("caption") or ""
        if quoted and not rt.get("forum_topic_created"):
            who = "the bot" if (rt.get("from") or {}).get("is_bot") else "the owner"
            user_text = f"[Replying to this message from {who}:]\n{quoted[:3000]}\n\n{user_text}"
        text, ctx = reply(thread, user_text, [m for m in media if m])
        send(text, buttons=ctx.buttons or None, topic=None, thread_id=tid)
        for path, cap in ctx.files:
            send_file(path, cap, topic=None, thread_id=tid)
    except Exception as e:
        log.exception("chat failed")
        send(f"Chat error: {redact(str(e))}", topic=None, thread_id=tid)


def _allowed(user_id: int) -> bool:
    ids = [x.strip() for x in get_settings().telegram_allowed_user_ids.split(",") if x.strip()]
    return not ids or str(user_id) in ids


def handle(u: dict[str, Any]) -> None:
    from .chat import apply_change
    from .execution import decide
    s = get_settings()
    if "callback_query" in u:
        cq = u["callback_query"]
        if str(cq["message"]["chat"]["id"]) != s.telegram_chat_id or not _allowed(cq["from"]["id"]):
            return
        act, ref = cq["data"].split(":", 1)
        if act in ("a", "r"):
            out = decide(int(ref), act == "a", by=f"telegram:{cq['from']['id']}")
        elif act in ("c", "s"):
            out = apply_change(ref, by=f"telegram:{cq['from']['id']}")
        else:
            with session() as db:
                kv_set(db, f"cfg:{ref}", "")
            out = "Cancelled."
        _api("answerCallbackQuery", callback_query_id=cq["id"], text=out[:190])
        send(out, topic=None, thread_id=cq["message"].get("message_thread_id"))
        return
    msg = u.get("message")
    if not msg or str(msg["chat"]["id"]) != s.telegram_chat_id or not _allowed(msg.get("from", {}).get("id", 0)):
        return
    text = msg.get("text") or ""
    tid = msg.get("message_thread_id")
    if text.split(" ")[0].split("@")[0] == "/setkey":
        # Secrets never reach Claude or chat history: save, delete the message, confirm without echoing.
        _api("deleteMessage", chat_id=msg["chat"]["id"], message_id=msg["message_id"])
        send(_setkey(text), topic=None, thread_id=tid)
        return
    if text.startswith("/"):
        send(_command(text, str(tid or "dm")), topic=None, thread_id=tid)
    else:
        _pool.submit(_chat, msg)  # chat runs in the background so buttons stay instant


def listen_forever() -> None:
    """Long-polls Telegram continuously in its own thread."""
    if not get_settings().telegram_bot_token:
        return
    try:
        setup_topics()
    except Exception:
        log.exception("topic setup failed")
    with session() as db:
        offset = int(kv_get(db, "tg_offset", "0"))
    while True:
        try:
            r = httpx.post(_url("getUpdates"), json={"offset": offset, "timeout": 50}, timeout=65).json()
            for u in r.get("result", []):
                offset = u["update_id"] + 1
                with session() as db:
                    kv_set(db, "tg_offset", str(offset))
                try:
                    handle(u)
                except Exception:
                    log.exception("update failed")
        except Exception:
            log.exception("telegram poll failed")
            time.sleep(5)


def start_listener() -> threading.Thread:
    t = threading.Thread(target=listen_forever, name="telegram", daemon=True)
    t.start()
    return t
