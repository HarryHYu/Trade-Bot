"""Imports what the Claude Code sessions (on the Ultra plan) decide: since 24 December 2026 they are the desk's main brain.
The thinking happens there; here we only validate, apply hard caps, and hand the idea to the normal flow. A file opens an idea,
or, with "close", ends one, or, with "promise", says what must be seen if its reason is right, or, with "plain", explains it in everyday words, or, with "rejected" or "read", lists what was looked at and thrown away, or, with "notebook", adds notes to the notebook of the slow bets. The format is in inbox/README.md."""
from __future__ import annotations

import datetime as dt
import json
import logging
from pathlib import Path

from .brain import ThesisOut, Trigger, tier_for
from .db import Decision, Proposal, Thesis, log_decision, select, session, utcnow
from .knowledge import append_lesson, profile_context

log = logging.getLogger(__name__)
INBOX = Path("inbox")
ORDER = ["watch", "small", "standard", "big"]
SOURCE = "claude_code"          # scored apart from what the API models decide
EXITS = {"stop_pct": (1, 60), "stop_atr_mult": (.5, 10), "breakeven_at_r": (.3, 99), "trail_activate_r": (.3, 99), "trail_atr_mult": (.3, 10), "target_r_min": (.5, 20),
         "max_position_pct": (.2, 8)}      # the size at risk is not among them: that is the tier's


def _imported() -> set[str]:
    with session() as db:
        return {d.ref for d in db.scalars(select(Decision).where(Decision.kind == "inbox_imported"))}


def _moment(text: str) -> dt.datetime:
    t = dt.datetime.fromisoformat(text)
    if t.tzinfo is None:
        raise ValueError(f"{text} needs its time zone, like 2026-12-29T05:05Z")
    return t.astimezone(dt.UTC).replace(tzinfo=None)


def _too_early(raw: dict) -> bool:
    """A file may wait for its moment: "not_before" (an idea that starts on a known day, or an ending set for one). With "enter_by" it is void afterwards."""
    if raw.get("enter_by") and utcnow() > _moment(raw["enter_by"]):
        raise ValueError(f"too late: this was only good until {raw['enter_by']}")
    return bool(raw.get("not_before")) and utcnow() < _moment(raw["not_before"])


def _plan(raw: dict) -> dict:
    """How the trade is to be made, where it differs from the desk's own rules: worst price, days, exits. A number out of range is a mistake in the file."""
    out: dict = {}
    if raw.get("entry_limit") is not None:
        out["entry_limit"] = float(raw["entry_limit"])
        if not out["entry_limit"] > 0:
            raise ValueError("entry_limit must be above zero")
    if raw.get("time_stop_days") is not None:
        out["time_stop_days"] = int(raw["time_stop_days"])
        if not 1 <= out["time_stop_days"] <= 30:
            raise ValueError("time_stop_days must be between 1 and 30")
    if raw.get("max_borrow_fee_pct") is not None:
        out["max_borrow_fee_pct"] = float(raw["max_borrow_fee_pct"])
        if raw["direction"] != "short" or not 0 < out["max_borrow_fee_pct"] <= 200:
            raise ValueError("max_borrow_fee_pct is for shorts, above 0 and up to 200")
    if raw.get("rule") is not None:                          # one more case of a rule with its own test: the rule's stop, size and fee limit, not those of an opinion
        from .config import load_yaml
        from .execution import RULES
        ours = (load_yaml("strategy.yaml").get(raw["rule"]) or {}) if raw["rule"] in RULES else {}
        if not ours.get("exits") or ours.get("trade") is False:
            raise ValueError(f"no rule {raw['rule']!r} that trades")
        if raw["direction"] != (way := "long" if raw["rule"] in ("insiders", "special_dividend", "hk_dividend") else "short"):
            raise ValueError(f"the rule {raw['rule']} is a {way}")
        out |= {"rule": raw["rule"], "exits": dict(ours["exits"])}
        out.setdefault("time_stop_days", ours.get("time_stop_days") or ours.get("sessions"))
        if not out["time_stop_days"]:
            raise ValueError(f"the rule {raw['rule']} needs time_stop_days: sessions until the share trades without the dividend, or until the offer ends")
        if raw["direction"] == "short" and ours.get("max_borrow_fee_pct"):
            out.setdefault("max_borrow_fee_pct", ours["max_borrow_fee_pct"])
    for k, v in (raw.get("exits") or {}).items():
        lo, hi = EXITS[k]
        if not lo <= float(v) <= hi:
            raise ValueError(f"exits.{k} must be between {lo} and {hi}")
        out.setdefault("exits", {})[k] = float(v)
    return out


def _end(name: str, raw: dict) -> None:
    """Every open idea on this stock is dropped: a position is closed by the next pass while its market is open, a waiting order and its triggers lapse."""
    ticker, why = str(raw["close"]).upper(), str(raw["reason"])
    with session() as db:
        rows = list(db.scalars(select(Thesis).where(Thesis.ticker == ticker, Thesis.status == "open")))
        if not rows:
            raise ValueError(f"no open idea on {ticker}")
        for th in rows:
            th.status, th.closed_at = "killed", utcnow()
            log_decision(db, "thesis_killed", th.id, reason=why[:500], by=SOURCE)
        # An order that has not been sent goes with it, now and not at the next opening: until then it would keep a better idea on the same stock out.
        for p in db.scalars(select(Proposal).where(Proposal.thesis_id.in_([th.id for th in rows]), Proposal.state.in_(("proposed", "approved")))):
            p.state, p.note = "canceled", "its idea was dropped"
        log_decision(db, "inbox_imported", name, closed=[th.id for th in rows])
    from .telegram import send_later
    send_later(f"DROPPED {ticker}: {why[:600]}", topic="Research")


def _thrown_away(name: str, raw: dict) -> None:
    """What the session looked at and did not take, with the reason: followed on paper like every other rejection, to see whether the choosing helps."""
    from . import cards, ledger
    nos = [int(x.get("card") or 0) for x in raw["rejected"]]
    rows = [(str(x["ticker"]).upper(), {"long": "long", "short": "short"}[x["direction"]], str(x["reason"]), str(x["idea"])) for x in raw["rejected"]]      # all or none
    n = sum(bool(ledger.reject(tk, way, SOURCE, why, idea)) for tk, way, why, idea in rows)
    with session() as db:
        read = sum(cards.read_by_hand(db, cid, why) for cid, (*_, why, _idea) in zip(nos, rows) if cid)
        log_decision(db, "inbox_imported", name, rejected=len(rows), written=n, cards=read)


def _said(raw: dict) -> list[tuple[str, dict]]:
    """The promises of a file, or the reason why it is refused. scripts/check_inbox.py asks the same."""
    from .readers import no_event, price_only
    rows = [(str(x["ticker"]).upper(), dict(should=str(x["should"])[:300], by=str(dt.date.fromisoformat(x["by"])), p_happens=float(x["p"]))) for x in raw["promise"]]      # all or none
    for tk, said in rows:
        if not 0 < said["p_happens"] < 1 or price_only(said["should"]) or no_event(said["should"]):
            raise ValueError(f"{tk}: needs a chance between 0 and 1, and something that is seen besides the price")
    return rows


def _promises(name: str, raw: dict) -> None:
    """What must be seen, and by when, if the reason of an open idea is right: written by hand for ideas that only named a share price."""
    from . import ledger
    rows, found = _said(raw), []
    with session() as db:
        for tk, said in rows:
            ths = list(db.scalars(select(Thesis).where(Thesis.ticker == tk, Thesis.status == "open")))
            if not ths:
                raise ValueError(f"no open idea on {tk}")
            for th in ths:
                th.meta = {**(th.meta or {}), "claim": said}
                found.append((th.id, said))
        log_decision(db, "inbox_imported", name, promised=[i for i, _ in found])
    for tid, said in found:
        ledger.update("leads", {"thesis_id": tid}, **said)


def _words(name: str, raw: dict) -> None:
    """Plain words for open ideas (plain.py), written by hand where the small model would do worse."""
    from . import plain
    rows = [(str(x["ticker"]).upper(), plain.check(x)) for x in raw["plain"]]      # all or none
    with session() as db:
        for tk, said in rows:
            ths = list(db.scalars(select(Thesis).where(Thesis.ticker == tk, Thesis.status == "open")))
            if not ths:
                raise ValueError(f"no open idea on {tk}")
            for th in ths:
                th.meta = {**(th.meta or {}), "plain": said}
        log_decision(db, "inbox_imported", name, plain=[tk for tk, _ in rows])


def _seen(name: str, raw: dict) -> None:
    """Finds of the bot that a session has read and that are no idea at all (no size, no day, wrong company): closed with the reason, not followed on paper."""
    from . import cards
    rows = [(int(x["card"]), str(x["why"])) for x in raw["read"]]      # all or none
    with session() as db:
        log_decision(db, "inbox_imported", name, cards=sum(cards.read_by_hand(db, cid, why, only_read=True) for cid, why in rows))


def _notes(name: str, raw: dict) -> None:
    """Things seen by hand, for the notebook of the slow bets (hunch.py)."""
    from . import hunch
    things = hunch.jot(raw["notebook"])
    with session() as db:
        log_decision(db, "inbox_imported", name, notebook=things)


def import_inbox() -> list[int]:
    if not INBOX.exists():
        return []
    done = _imported()
    made = []
    for f in sorted(INBOX.glob("*.json")):
        if f.name in done:
            continue
        try:
            raw = json.loads(f.read_text())
            if _too_early(raw):
                continue
            if "close" in raw:
                _end(f.name, raw)
                continue
            if "rejected" in raw:
                _thrown_away(f.name, raw)
                continue
            if "promise" in raw:
                _promises(f.name, raw)
                continue
            if "plain" in raw:
                _words(f.name, raw)
                continue
            if "read" in raw:
                _seen(f.name, raw)
                continue
            if "notebook" in raw:
                _notes(f.name, raw)
                continue
            plan, triggers, card = _plan(raw), [Trigger(**x) for x in raw.get("triggers", [])], int(raw.get("card") or 0)
            out = ThesisOut(has_thesis=True, ticker=raw["ticker"], security_type=raw.get("security_type", "_default"),
                            driver=raw["driver"], mechanism=raw["mechanism"], direction=raw["direction"],
                            probability=raw["probability"], expected_move_pct=raw["expected_move_pct"],
                            horizon_days=raw["horizon_days"], checks=raw.get("checks", []),
                            catalysts=raw.get("catalysts", []), kill_criteria=raw.get("kill_criteria", []),
                            hedge_idea=raw.get("hedge_idea", ""), monitor=raw.get("monitor", []),
                            diligence=raw["diligence"], situation_updates=raw.get("situation_updates", []),
                            summary=raw.get("summary", ""))
            # Hard caps still apply: the session's own tier can only be lowered, never raised.
            tier = min(raw.get("tier", "small"), tier_for(out), key=ORDER.index) if tier_for(out) != "none" else "watch"
        except Exception as e:                  # whatever is wrong with this file, the next ones still count
            log.warning("inbox file %s invalid: %s", f.name, e)
            with session() as db:
                log_decision(db, "inbox_imported", f.name, error=str(e)[:500])
            from .telegram import send_later        # with Telegram down the ideas of the files before this one must still get their orders
            send_later(f"Inbox file {f.name} was invalid and skipped: {str(e)[:300]}", topic="Alerts")
            continue
        with session() as db:
            th = Thesis(ticker=out.ticker.upper(), security_type=out.security_type, driver=out.driver,
                        mechanism=out.mechanism, direction=out.direction, probability=out.probability,
                        expected_move_pct=out.expected_move_pct, horizon_days=out.horizon_days, tier=tier,
                        checks=[c.model_dump() for c in out.checks], catalysts=out.catalysts,
                        kill_criteria=out.kill_criteria, summary=out.summary,
                        situation_snapshot=profile_context(out.ticker),
                        evidence=[{"inbox_file": f.name, "sources": raw.get("sources", [])}],
                        meta={"origin": "claude_code_session", "diligence": out.diligence.model_dump(),
                              "full_diligence_done": True, "fast": False, "source": SOURCE} | plan)
            db.add(th)
            db.flush()
            if card:
                from . import cards
                cards.read_by_hand(db, card, f"taken up as idea {th.id} ({tier})")
            log_decision(db, "inbox_imported", f.name, thesis=th.id, tier=tier)
            log_decision(db, "thesis_opened", th.id, tier=tier, ticker=th.ticker, summary=out.summary, origin="inbox")
            tid = th.id
        made.append(tid)
        try:                                    # bookkeeping: whatever goes wrong here must not cost the trade
            from . import recorder, sources as reg
            recorder.on_thesis(tid)
            if triggers:
                from . import armed
                armed.arm(tid, triggers, max_n=6)
            for m in out.monitor[:8]:
                reg.add("web_page" if m.startswith("http") else "news_query", m, ticker=out.ticker,
                        reason=f"inbox thesis {tid}", added_by="research_session")
            for u in out.situation_updates:
                append_lesson(out.ticker, out.security_type, "situation", u)
        except Exception:
            log.exception("notes on thesis %s could not be filed", tid)
    return made
