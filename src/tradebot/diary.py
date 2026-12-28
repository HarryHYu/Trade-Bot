"""Decisions with a date. What we settled weeks ago ("short it on 3 March if the plant is still shut") must not depend on somebody remembering it: on its day the bot sends one scout with
the full question and our rule, and what comes back is a card for the two readers like any other. The list is knowledge/diary.yaml; a change there needs no restart."""
from __future__ import annotations

import datetime as dt
import json
import logging
from pathlib import Path
from typing import Any

import yaml

from .config import get_settings
from .db import Mission, kv_get, kv_set, log_decision, session, utcnow

log = logging.getLogger(__name__)
TRIES = 3
SYSTEM = """You are sent on an appointment. Weeks ago this desk settled what it wants to do on this day, and under which conditions. You get the question, what we knew then, and OUR RULE.

- Check every condition of the rule on its own, first-hand (the filing, the exchange's notice, the agency, the price), as it stands TODAY. Write for each one: met, not met, or not found, with the
  number, the day and the web address. What we knew then may have changed: that is the first thing to look for.
- Never bend the rule. A condition that is nearly met is not met. A condition you could not check is not met either; say where you looked.
- If all of them are met, hand over exactly one find: this company, in the direction the rule gives. In "what" say what is so today, with the number the rule turns on.
- If one is not met, hand over NO find about it. The answer "not met, because ..." is as good a result as the other one. Write it as the first sentence of your notes.
- A STANDING SEARCH asks for new cases and names no company. There, look first in the places the question names, one after the other, then wherever they lead you. Every case that meets all conditions is a
  find of its own, three at most, the one with the largest number first. Name in your notes the cases that came close, each with the condition it failed. A week without a case is normal; never fill it up.
- Something else that is new, dated and surprising about this company may be handed over as a find of its own; say that it is not what you were sent for."""


def entries() -> list[dict[str, Any]]:
    """The list, soonest first. One line with a mistake in it must not take the others away."""
    path = Path(get_settings().knowledge_dir) / "diary.yaml"
    if not path.exists():
        return []
    out = []
    for e in (yaml.safe_load(path.read_text()) or {}).get("diary") or []:
        try:
            day = e["day"] if isinstance(e["day"], dt.date) else dt.date.fromisoformat(str(e["day"]))
            every, eid = int(e.get("every") or 0), str(e["id"])[:50]
            if every:                                        # a standing search: the last time it was due, and the next one
                n = max(0, (utcnow().date() - day).days // every)
                for d in (day + dt.timedelta(days=every * k) for k in (n, n + 1)):
                    out.append(_entry(e, f"{eid[:38]}-{d.isoformat()}", d))
                continue
            out.append(_entry(e, eid, day))
        except Exception:
            log.exception("diary: a line cannot be read: %s", str(e)[:120])
    return sorted(out, key=lambda e: e["due"])


def _entry(e: dict[str, Any], eid: str, day: dt.date) -> dict[str, Any]:
    h, m = str(e.get("at") or "12:00").split(":")
    return dict(e, id=eid, due=dt.datetime.combine(day, dt.time(int(h), int(m))), title=str(e["title"]), ask=str(e.get("ask") or ""), rule=str(e.get("rule") or ""),
                known=str(e.get("known") or ""), who=e.get("who") or "bot", days=int(e.get("days") or 2), tickers=[str(x) for x in e.get("tickers") or []])


def _state(db: Any, eid: str) -> dict[str, Any]:
    return json.loads(kv_get(db, f"diary:{eid}") or "{}")


def brief(e: dict[str, Any]) -> str:
    return (("STANDING SEARCH. " if e.get("every") else "") + f"{e['ask']}\n\nOUR RULE, written beforehand: {e['rule']}" + (f"\n\nWHAT WE KNEW WHEN WE WROTE IT: {e['known']}" if e["known"] else "")
            + (f"\n\nSHARES: {', '.join(e['tickers'])}" if e["tickers"] else ""))


def run() -> int:
    """Sends out what is due. A search that broke off is sent again, three times at most; one whose day fell into an outage goes out late, for as many days as the entry allows."""
    now, sent = utcnow(), 0
    for e in entries():
        if e["who"] != "bot" or not e["due"] <= now < e["due"] + dt.timedelta(days=e["days"]):
            continue
        with session() as db:
            was = _state(db, e["id"])
            m = db.get(Mission, was["mission"]) if was.get("mission") else None
            if was and (m is None or m.status not in ("failed", "expired") or was.get("tries", 1) >= TRIES):
                continue
            new = Mission(angle=f"Diary: {e['title']}"[:240], kind="diary", brief=brief(e), seeds=e["tickers"])
            db.add(new)
            db.flush()
            kv_set(db, f"diary:{e['id']}", json.dumps({"mission": new.id, "tries": was.get("tries", 0) + 1}))
            log_decision(db, "diary_sent", new.id, entry=e["id"], title=e["title"], tries=was.get("tries", 0) + 1)
            sent += 1
    return sent


def rule_of(mid: int) -> str:
    """Our rule for the readers, who get to see only the card."""
    for e in entries():
        with session() as db:
            if _state(db, e["id"]).get("mission") == mid:
                return f"OUR OWN RULE for this day, written beforehand: {e['rule'][:700]}"
    return ""


def shown(ahead: int = 6, back: int = 14) -> tuple[list[dict[str, Any]], list[tuple[dict[str, Any], str]]]:
    """For the page: what comes next, and what the last ones brought."""
    now, next_, done = utcnow(), [], []
    for e in entries():
        if e["due"] > now:
            next_.append(e)
        elif e["due"] > now - dt.timedelta(days=back):
            with session() as db:
                was = _state(db, e["id"])
                m = db.get(Mission, was["mission"]) if was.get("mission") else None
                if e["who"] != "bot":
                    said = "to be judged by hand"
                elif m is None:
                    said = "nobody went" if now >= e["due"] + dt.timedelta(days=e["days"]) else "about to be looked at"
                elif m.status == "done":
                    said = str((m.dossier or {}).get("summary") or "done")
                else:
                    said = {"queued": "about to be looked at", "running": "being looked at"}.get(m.status, "the search broke off")
                done.append((e, said))
    return next_[:ahead], done[::-1]
