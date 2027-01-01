"""Reads the files in inbox/ the way the bot will, in a throw-away database, and prints the tier and plan of each. Nothing is sent or traded."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def main() -> int:
    from tradebot import armed, db, hunch, inbox, ledger, plain, recorder, sources, telegram
    bad: list[str] = []
    with tempfile.TemporaryDirectory() as d:
        db.init_db(f"sqlite:///{d}/check.db")
        telegram.send = lambda text, **k: bad.append(text) or True
        telegram.send_later = lambda text, topic=None: None
        recorder.on_thesis = lambda tid: None                       # no lines in the real ledger
        sources.add = lambda *a, **k: None
        inbox.append_lesson = lambda *a, **k: None
        assert armed                                                # its messages go through send_later above
        waits = {}
        for f in inbox.INBOX.glob("*.json"):
            try:
                raw = json.loads(f.read_text())
                waits |= {f.name: {k: str(inbox._moment(raw[k])) + " UTC" for k in ("not_before", "enter_by") if raw.get(k)}}
            except Exception:                                       # it is reported as faulty below
                pass
        early, inbox._too_early = inbox._too_early, lambda raw: early(raw) and False       # read now what waits for its moment
        closes = [f for f in inbox.INBOX.glob("*.json") if '"close"' in f.read_text()[:200]]
        real = inbox._end, inbox._promises, inbox._words, ledger.reject, ledger.save
        inbox._end = lambda name, raw: print(f"{name}: ends every open idea on {raw['close'].upper()}: {raw['reason']}")
        inbox._promises = lambda name, raw: [print(f"{name}: {tk} is right if by {x['by']} ({x['p_happens']:.0%}): {x['should']}") for tk, x in inbox._said(raw)]
        inbox._words = lambda name, raw: [print(f"{name}: {x['ticker']}, in plain words: {plain.check(x)}") for x in raw["plain"]]
        ledger.save = lambda name, rows: [print(f"  notebook: {hunch._told(r)}") for r in hunch.watching(rows)] if name == hunch.FILE else None
        ledger.reject = lambda tk, way, stage, why, idea: print(f"  thrown away: {tk} {way}: {why[:110]}") or {"id": 0}
        try:
            ids = inbox.import_inbox()
        finally:
            inbox._end, inbox._promises, inbox._words, ledger.reject, ledger.save = real
            inbox._too_early = early
        for name, w in sorted(waits.items()):
            if w:
                print(f"{name}: waits, {w}")
        with db.session() as s:
            for i in ids:
                t = s.get(db.Thesis, i)
                plan = {k: t.meta[k] for k in ("entry_limit", "time_stop_days", "exits") if k in t.meta}
                n = len(s.scalars(db.select(db.ArmedOrder).where(db.ArmedOrder.thesis_id == i)).all())
                print(f"{t.evidence[0]['inbox_file']}: {t.ticker} {t.direction} {t.tier}, chance {t.probability:.0%}, move {t.expected_move_pct:g}%, {t.horizon_days} days, {plan}, {n} triggers")
    print(f"{len(ids)} ideas, {len(closes)} endings, {len(bad)} faulty")
    for b in bad:
        print("FAULTY:", b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
