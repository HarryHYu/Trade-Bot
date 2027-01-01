"""Daily export for the review shift. The server makes the calls; evaluation, reflection and tuning happen in Claude Code
sessions on the Ultra plan, which read this bundle from the repo's `desk-feed` branch, then commit lessons and config
changes to main (the server pulls main every 10 minutes). One commit per export via the Git Data API.
Needs GITHUB_FEED_TOKEN (fine-grained, this repo only, Contents read/write)."""
from __future__ import annotations

import base64
import datetime as dt
import json
import logging
import re
from collections import Counter
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import func

from . import hunch, ledger, lookback, newspaper, scoreboard
from .config import get_settings
from .db import ApiUsage, ArmedOrder, Card, Decision, Lead, Mission, Proposal, Thesis, kv_get, rules_todo, select, session, utcnow

log = logging.getLogger(__name__)
BRANCH = "desk-feed"


WHO = {"name": "tradebot", "email": "tradebot@example.com"}        # nobody's; without it GitHub signs the public commits with the token owner's name and address
_URL = re.compile(r"""(https?://)(?:[^\s/@"'<>]+@)?([^\s"'<>?#]+)([?#][^\s"'<>)\]]*)?""", re.I)
_SECRET = re.compile(r"""(?:(?<![a-z0-9_-])|(?<=%[0-9a-f]{2}))(?:sk-ant|github_pat|gh[pousr]_|xox[a-z]-|AIza)[-_\w]{8,}|\bey[\w-]{15,}\.[\w-]+\.[\w-]+|\b\d{8,10}:[\w-]{30,}|\bbearer\s+[\w.~+/-]{8,}=*"""
                     r"""|(?<![a-z])(?:[a-z]+[_-])?(?:token|api_?key|key|secret|password|passwd|pwd|auth|signature|sig)=[^\s&"'<>]+""", re.I)
_RANDOM = re.compile(r"(?=[^/]*\d)(?=[^/]*[a-z])(?:[\w~%+=]{20,}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})", re.I)     # a part of a path nobody would type: private feeds carry their key there


def _url(m: re.Match) -> str:
    host, *path = m[2].split("/")
    if host.lower() == "sec.gov" or host.lower().endswith(".sec.gov"):       # the query says which company, and nobody signs in there
        return m[1] + m[2] + (m[3] or "")
    if not host.lower().endswith("news.google.com"):          # its article links are random too, but anybody gets the same ones
        path = [_RANDOM.sub("..", x) for x in path]
    return m[1] + "/".join([host, *path])


def public(x: Any) -> Any:
    """Fit for a public branch: links without their query, sign-in and random parts, and nothing that looks like a key. Goes through lists and dicts, names included."""
    if isinstance(x, str):
        return _SECRET.sub("..", _URL.sub(_url, x))
    if isinstance(x, dict):
        return {public(k): public(v) for k, v in x.items()}
    return [public(v) for v in x] if isinstance(x, (list, tuple)) else x


def _line(row: Any, **k: Any) -> str:
    from .telegram import redact        # knows the keys that are set right now
    return redact(json.dumps(public(row), default=str, **k))


def _j(rows: Any) -> str:
    return _line(rows, indent=1) + "\n"


def _cards(db: Any, since: dt.datetime, *only: Any) -> str:
    return _j([dict(id=x.id, made=x.created_at, ticker=x.ticker, lean=x.lean, via=x.via, surprise=x.surprise, status=x.status, result=x.result, boxes=x.boxes, before=[str(r.get("before") or "")[:300] for r in x.reads or [] if isinstance(r, dict)],
                    mission=x.mission_id, lookup=x.lookup_id, lead=x.lead_id, thesis=x.thesis_id) for x in db.scalars(select(Card).where(Card.created_at >= since, *only).order_by(Card.id))])


def bundle(days: int = 30) -> dict[str, str | bytes]:
    """Everything a reviewer needs, as files: ledger, theses with their reasoning, trades, the pipeline's choices, spend."""
    since = utcnow() - dt.timedelta(days=days)
    files: dict[str, str | bytes] = {}
    files["REPORT.md"] = "(no report today: a price was missing)"
    for step in (ledger.merge_judgements, ledger.auto_resolve, lambda: files.update({"REPORT.md": ledger.report()})):
        try:                            # one missing price must not cost the review sessions the whole export
            step()
        except Exception:
            log.exception("export: %s failed", step.__name__)
    files["scoreboard.md"] = scoreboard.summary() + "\n"
    with session() as db:
        files["movers.json"] = _j(json.loads(kv_get(db, "scan_movers") or "{}"))      # the last session's biggest moves, and whether we had a lead on them
    for name in ("trades", "predictions", "leads", "reads", "equity", newspaper.FILE, hunch.FILE):
        files[f"ledger/{name}.json"] = _j(ledger.load(name))
    daily = Path(ledger._dir()) / "DAILY.md"
    if daily.exists():
        files["DAILY.md"] = daily.read_text()
    png = Path(ledger._dir()) / "equity.png"
    if png.exists():
        files["equity.png"] = png.read_bytes()
    with session() as db:
        # Longer than the rest: the ninth test looks back over two months. Without the notes, which are most of the size.
        theses = db.scalars(select(Thesis).where(Thesis.opened_at >= since - dt.timedelta(days=60)).order_by(Thesis.id)).all()
        files["theses.json"] = _j([dict(id=t.id, opened=t.opened_at, ticker=t.ticker, type=t.security_type, tier=t.tier, source=(t.meta or {}).get("source", "opus"),
                                        direction=t.direction, opened_as=(t.meta or {}).get("opened_as") or [t.tier, t.direction], p=t.probability, move=t.expected_move_pct, horizon=t.horizon_days,
                                        status=t.status, driver=t.driver, mechanism=t.mechanism, checks=t.checks,
                                        catalysts=t.catalysts, kill=t.kill_criteria, summary=t.summary, outcome=t.outcome,
                                        failed_check=t.failed_check,
                                        diligence=(t.meta or {}).get("diligence"),
                                        cap_reasons=((t.meta or {}).get("diligence_run") or {}).get("cap_reasons"),
                                        note=((t.evidence or [{}])[0].get("note") or "")[:6000] if t.opened_at >= since else "") for t in theses])
        props = db.scalars(select(Proposal).where(Proposal.created_at >= since).order_by(Proposal.id)).all()
        files["trades_bot.json"] = _j([dict(id=p.id, thesis=p.thesis_id, role=p.role, symbol=p.symbol, side=p.side, qty=p.qty,
                                            state=p.state, ref=p.entry_ref_price, fill=p.fill_price, stop=p.stop_price,
                                            target=p.take_profit, exit=p.exit_price, exit_reason=p.exit_reason, pnl=p.pnl_usd,
                                            notional=p.notional, created=p.created_at, filled=p.filled_at, closed=p.closed_at,
                                            note=p.note) for p in props])
        evals = db.scalars(select(Decision).where(Decision.kind.in_(["evaluated", "lead_dismissed", "proposal_blocked",
                                                                      "thesis_opened", "earnings_predicted", "earnings_scored", "read_twice", "read_missing", "card_read", "card_asked",
                                                                      "diligence_started", "diligence_run", "watch_rechecked", "watch_stale", "thesis_killed", "armed_fired"]),
                                                  Decision.ts >= since).order_by(Decision.id)).all()
        files["decisions.json"] = _j([dict(ts=d.ts, kind=d.kind, ref=d.ref, payload=d.payload) for d in evals])
        files["armed_orders.json"] = _j([dict(id=o.id, thesis=o.thesis_id, ticker=o.ticker, direction=o.direction, kind=o.kind,
                                              op=o.op, level=o.level, keywords=o.keywords, description=o.description,
                                              status=o.status, created=o.created_at, fired=o.fired_at, note=o.note)
                                         for o in db.scalars(select(ArmedOrder).order_by(ArmedOrder.id)).all()])
        missions = db.scalars(select(Mission).where(Mission.finished_at >= utcnow() - dt.timedelta(days=3))
                              .order_by(Mission.id)).all()
        files["missions_3d.json"] = _j([dict(id=m.id, kind=m.kind, angle=m.angle, status=m.status,
                                             interest=(m.dossier or {}).get("interest"), summary=(m.dossier or {}).get("summary"),
                                             why=why(m.notes) if m.status == "failed" else None,
                                             affected=(m.dossier or {}).get("affected"), surprises=(m.dossier or {}).get("surprises"))
                                        for m in missions])
        files["cards.json"] = _cards(db, since)
        files["lookback.json"] = _j(lookback.table())            # why the biggest movers moved, whether it could have been known, and what the desk had
        funnel = {k: db.scalar(select(func.count()).select_from(Lead).where(Lead.created_at >= since, *w)) or 0
                  for k, w in (("haiku_flags", [Lead.signal_kind != "evaluated"]),
                               ("sonnet_shortlist", [Lead.signal_kind == "evaluated"]))}
        funnel["opus_theses"] = sum(t.opened_at >= since for t in theses)
        funnel["trades"] = len([p for p in props if p.role == "main" and p.fill_price])
        spend = db.execute(select(func.date(ApiUsage.ts), ApiUsage.purpose, func.sum(ApiUsage.cost_usd), func.count())
                           .where(ApiUsage.ts >= since).group_by(func.date(ApiUsage.ts), ApiUsage.purpose)).all()
        files["pipeline.json"] = _j({"funnel_30d": funnel,
                                     "spend": [dict(day=d, purpose=p, usd=round(c or 0, 4), calls=n) for d, p, c, n in spend]})
    # lessons the server wrote into the knowledge base since the last export (situation updates from research)
    cutoff = (utcnow() - dt.timedelta(days=2)).timestamp()
    changed = {str(f.relative_to(d)): f.read_text()[-4000:] for d in (get_settings().knowledge_dir, get_settings().notes_dir) for f in Path(d).rglob("*.md")
               if f.stat().st_mtime > cutoff}
    files["knowledge_changes.json"] = _j(changed)
    files["README.md"] = (f"# Desk feed (exported {utcnow():%Y-%m-%d %H:%M} UTC)\n\nRead REPORT.md first, then theses.json, "
                          "trades_bot.json, decisions.json, pipeline.json. Ledger raw files in ledger/. "
                          "Reviewer instructions: REVIEW.md on main.\n")
    from .telegram import redact
    return {k: redact(public(v)) if k.endswith(".md") else v for k, v in files.items()}


def push(files: dict[str, str | bytes], message: str, branch: str = BRANCH, root: str = "feed", fresh: bool = False) -> str:
    """`fresh`: the branch holds these files and one commit, nothing older. Only for the page, whose past nobody needs."""
    if fresh and branch != "desk-page":
        raise ValueError(f"{branch} keeps its history")
    s = get_settings()
    if not s.github_feed_token:
        raise RuntimeError("GITHUB_FEED_TOKEN is not set: /setkey GITHUB_FEED_TOKEN <token>")
    api = f"https://api.github.com/repos/{s.github_feed_repo}"
    token = s.github_feed_token.strip().split()[0]
    h = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    with httpx.Client(headers=h, timeout=60) as c:
        ref = c.get(f"{api}/git/ref/heads/{branch}")
        exists = ref.status_code == 200
        if not exists and ref.status_code != 404:       # GitHub is ill: not the moment to believe that the branch is gone
            ref.raise_for_status()
        parent = ref.json()["object"]["sha"] if exists and not fresh else None
        base_tree = c.get(f"{api}/git/commits/{parent}").json()["tree"]["sha"] if parent else None
        tree = []
        for path, data in files.items():
            if isinstance(data, bytes):
                blob = c.post(f"{api}/git/blobs", json={"content": base64.b64encode(data).decode(), "encoding": "base64"})
                blob.raise_for_status()
                tree.append({"path": f"{root}/{path}".lstrip("/"), "mode": "100644", "type": "blob", "sha": blob.json()["sha"]})
            else:
                tree.append({"path": f"{root}/{path}".lstrip("/"), "mode": "100644", "type": "blob", "content": data})
        t = c.post(f"{api}/git/trees", json={"tree": tree} | ({"base_tree": base_tree} if base_tree else {}))
        t.raise_for_status()
        commit = c.post(f"{api}/git/commits", json={"message": message, "tree": t.json()["sha"], "author": WHO, "committer": WHO,
                                                    "parents": [parent] if parent else []})
        commit.raise_for_status()
        sha = commit.json()["sha"]
        if exists:
            c.patch(f"{api}/git/refs/heads/{branch}", json={"sha": sha, "force": fresh}).raise_for_status()
        else:
            c.post(f"{api}/git/refs", json={"ref": f"refs/heads/{branch}", "sha": sha}).raise_for_status()
    return sha


def export() -> str:
    try:
        sha = push(bundle(), f"Desk export {utcnow():%Y-%m-%d %H:%M} UTC")
    except Exception as e:   # errors can carry request headers: never let the token reach a log or a chat
        from .telegram import redact
        raise RuntimeError(redact(f"{type(e).__name__}: {e}")) from None
    log.info("desk feed exported %s", sha)
    return sha


RAW_BRANCH = "desk-raw"


def export_raw(max_days: int = 12) -> int:
    """Everything the cheap models saw, one gzipped JSONL per day on the desk-raw branch: each item with its triage verdict
    (title, url and a short excerpt, not the article), and every lead with what happened to it. Review shifts use it to
    find what was thrown away. Resumes where it stopped; past days are sent once, today is left for tomorrow."""
    import gzip
    from sqlalchemy import func as f
    from .db import Item, kv_set
    if not get_settings().github_feed_token:
        return 0
    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    with session() as db:
        last = kv_get(db, "raw_export_through")
        first = db.scalar(select(f.min(Item.observed_at)))
    if first is None:
        return 0
    day = dt.datetime.fromisoformat(last) if last else first.replace(hour=0, minute=0, second=0, microsecond=0)
    files: dict[str, str | bytes] = {}
    while day < today and len(files) < max_days * 2:
        end = day + dt.timedelta(days=1)
        with session() as db:
            items = [_line(dict(id=i.id, src=i.source, tier=i.source_tier, title=i.title, url=i.url, pub=i.published_at,
                                     seen=i.observed_at, x=(i.text or "")[:300], triage=i.triage))
                     for i in db.scalars(select(Item).where(Item.observed_at >= day, Item.observed_at < end))]
            leads = [_line(dict(id=l.id, item=l.item_id, tickers=l.tickers, theme=l.theme, kind=l.signal_kind,
                                     prio=l.priority, urg=l.urgency, status=l.status, why=l.summary, created=l.created_at,
                                     resolved=l.resolved_at, notes=(l.notes or "")[:3000]))
                     for l in db.scalars(select(Lead).where(Lead.created_at >= day, Lead.created_at < end))]
        if items:
            files[f"items/{day:%Y-%m-%d}.jsonl.gz"] = gzip.compress("\n".join(items).encode(), 9)
        if leads:
            files[f"leads/{day:%Y-%m-%d}.jsonl.gz"] = gzip.compress("\n".join(leads).encode(), 9)
        day = end
    if files:
        try:
            push(files, f"Raw export through {day:%Y-%m-%d}", RAW_BRANCH, "raw")
        except Exception as e:
            from .telegram import redact
            raise RuntimeError(redact(f"{type(e).__name__}: {e}")) from None
    with session() as db:
        kv_set(db, "raw_export_through", day.isoformat())
    log.info("raw export: %s files, through %s", len(files), day.date())
    return len(files)


def export_borrow() -> int:
    """What it costs to borrow every share, once a day in the evening, when the rules decide: raw/borrow/DATE.txt.gz. Nobody sells the past of these fees to us, and
    without it nobody can say what the short rules would really have earned. One line per share: market, symbol, fee in percent a year, shares available. Those that
    cost under 1% with 100,000 or more to lend stand together in one line per market: a share that is in neither place could not be borrowed."""
    import gzip
    from . import borrow
    from .db import kv_set
    now = utcnow()
    if not get_settings().github_feed_token or now.weekday() > 4 or now.time() < dt.time(21, 30):
        return 0
    with session() as db:
        if kv_get(db, "borrow_day") == now.date().isoformat():
            return 0
    lists = {"US": borrow.table()} | {m: borrow.abroad(m) for m in borrow.ABROAD}
    if not lists["US"]:                                    # asked again half an hour later
        return 0
    lines = []
    for market, rows in lists.items():
        cheap = sorted(s for s, (fee, n) in rows.items() if fee < 1 and n >= 100_000)
        lines += [f"{market} CHEAP " + " ".join(cheap)] if cheap else []
        lines += [f"{market} {s} {fee:g} {n}" for s, (fee, n) in sorted(rows.items()) if fee >= 1 or n < 100_000]
    try:
        push({f"borrow/{now:%Y-%m-%d}.txt.gz": gzip.compress("\n".join(lines).encode(), 9)}, f"Fees for borrowing shares, {now:%Y-%m-%d}", RAW_BRANCH, "raw")
    except Exception as e:
        from .telegram import redact
        raise RuntimeError(redact(f"{type(e).__name__}: {e}")) from None
    with session() as db:
        kv_set(db, "borrow_day", now.date().isoformat())
    return len(lines)


class ErrorTally(logging.Handler):
    """Counts errors by place and exception type. Messages are left out on purpose: the status file is public and an error
    text can contain a URL with a key in it."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.counts: dict[str, int] = {}

    def emit(self, record: logging.LogRecord) -> None:
        kind = record.exc_info[0].__name__ if record.exc_info and record.exc_info[0] else record.levelname
        key = f"{record.name}.{record.funcName}:{record.lineno} {kind}"
        if key in self.counts or len(self.counts) < 200:
            self.counts[key] = self.counts.get(key, 0) + 1


TALLY = ErrorTally()
STARTED = utcnow()


def code_version() -> str:
    """Hash of the running source files, so a review session can tell which version the server is on."""
    import hashlib
    from pathlib import Path
    h = hashlib.sha1()
    for f in sorted(Path(__file__).parent.glob("*.py")):
        h.update(f.read_bytes())
    return h.hexdigest()[:10]


def why(notes: str | None) -> str:
    """An error text made fit for a public file: the API's own message, without links, keys, ids or numbers."""
    text = notes or "no reason kept"
    m = re.search(r"""'message': (?:'(.*?)'|"(.*?)")[,}]""", text)
    text = (m.group(1) or m.group(2)) if m else text
    text = re.sub(r"https?://\S+|\S*(?:sk-ant|wrkspc_|req_|org_|key=|token=)\S*|\S+@\S+|\b[0-9a-f]{8}-[0-9a-f-]{8,}\S*", "..", text)
    return re.sub(r"\d+", "N", text)[:140]


def status() -> dict[str, Any]:
    """Is every stage working? Counts for the last 24 hours and the last hour, spend by stage, errors by place."""
    from sqlalchemy import func as f
    from . import budget, health
    from .db import ApiUsage, Decision, Item, Mission
    now = utcnow()
    out: dict[str, Any] = {"at": now.isoformat(timespec="seconds"), "started": STARTED.isoformat(timespec="seconds"), "code": code_version()}
    with session() as db:
        for name, since in (("24h", now - dt.timedelta(hours=24)), ("1h", now - dt.timedelta(hours=1))):
            seen: Counter[str] = Counter()          # two feeds can have the same name once their queries are gone
            for src, n in db.execute(select(Item.source, f.count()).where(Item.observed_at >= since).group_by(Item.source).order_by(f.count().desc()).limit(25)):
                seen[public(src)] += n
            out[f"items_{name}"] = dict(seen)
            out[f"leads_{name}"] = {f"{k}/{s}": n for k, s, n in db.execute(select(Lead.signal_kind, Lead.status, f.count())
                                    .where(Lead.created_at >= since).group_by(Lead.signal_kind, Lead.status)).all()}
            out[f"decisions_{name}"] = dict(db.execute(select(Decision.kind, f.count()).where(Decision.ts >= since).group_by(Decision.kind)).all())
            out[f"spend_{name}"] = {p: [n, round(float(c or 0), 3)] for p, n, c in db.execute(
                select(ApiUsage.purpose, f.count(), f.sum(ApiUsage.cost_usd)).where(ApiUsage.ts >= since).group_by(ApiUsage.purpose)).all()}
        out["untriaged"] = db.scalar(select(f.count()).select_from(Item).where(Item.triaged.is_(False)))
        done = db.execute(select(Mission.status, Mission.notes).where(Mission.finished_at >= now - dt.timedelta(hours=24))).all()
        out["missions_24h"] = dict(Counter(st if st in ("done", "expired") else f"failed: {why(notes)}" for st, notes in done).most_common(12))
        out["missions_waiting"] = db.scalar(select(f.count()).select_from(Mission).where(Mission.status == "queued"))
        ages = [(now - at).total_seconds() / 3600 for at in db.scalars(select(Lead.created_at).where(Lead.status == "new", Lead.signal_kind.in_(["evaluated", "emergency"])))]
        out["opus_queue"] = {"waiting": len(ages), "oldest_hours": round(max(ages, default=0), 1), "in_work": db.scalar(select(f.count()).select_from(Lead).where(Lead.status == "researching"))}
        out["health"] = json.loads(kv_get(db, "health", "{}"))
        out["sources_that_bring_nothing"] = health.never()
        out["newspaper"] = json.loads(kv_get(db, newspaper.KEY, "{}"))
        out["hunch"] = json.loads(kv_get(db, hunch.KEY, "{}"))
        size = lambda key: len(json.loads(kv_get(db, key, "null")) or [])
        out["scan"] = {"day": kv_get(db, "scan_day"), "tries": json.loads(kv_get(db, "scan_tries", "{}")), "stocks": (json.loads(kv_get(db, "scan_movers", "null")) or {}).get("stocks"),
                       "halted_last_month": size("scan_halts"), "doubled_last_month": size("scan_doubled"), "filings_on_file": size("newshares_seen"),
                       "hk_unlocks_seen": {k: f"{v.get('entry', '')}: {v.get('why') or 'short'}"[:110] for k, v in json.loads(kv_get(db, "hk_unlock_seen", "{}")).items()},
                       "hk_dividends_seen": {k: f"{v.get('pct')}%: {v.get('why') or 'chosen'}"[:110] for k, v in json.loads(kv_get(db, "hk_dividends_seen", "{}")).items()},
                       "orders_to_make": rules_todo(db)}
        out["theses_24h"] = [dict(id=t.id, ticker=t.ticker, dir=t.direction, tier=t.tier, p=t.probability, move=t.expected_move_pct,
                                  source=(t.meta or {}).get("source", "opus")) for t in
                             db.scalars(select(Thesis).where(Thesis.opened_at >= now - dt.timedelta(hours=24)))]
        out["proposals_open"] = [dict(id=p.id, symbol=p.symbol, side=p.side, state=p.state, notional=p.notional, fill=p.fill_price) for p in
                                 db.scalars(select(Proposal).where(Proposal.state.in_(["proposed", "approved", "submitted", "filled"])))]
    out["allowance_usd"] = {"day": round(budget.daily_allowance(), 2), "left": round(budget.left(), 2)} | {g: round(budget.left(g), 2) for g in budget.GROUPS}
    from . import borrow, cards
    out["cards_24h"] = cards.funnel()
    out["borrow_list"] = len(borrow.table())
    out["borrow_lists_abroad"] = borrow.state_abroad()
    out["disk_free_gb"] = health.disk_free_gb()
    out["errors_since_start"] = dict(sorted(TALLY.counts.items(), key=lambda x: -x[1])[:40])
    return out


# The state of the paper account. Only these, by name: nothing else of the KV table may reach a public branch.
BOOK_KEYS = ("sim_cash", "sim_reset_day", "sim_reset_at", "sim_splits", "sim_ex_days", "sim_borrow_date", "sim_borrow_paid", "sim_borrow_closed", "sim_dividend_date", "sim_dividends",
             "sim_last_equity", "sim_last_equity_date", "sim_equity_now", "halted", "research_paused", "rules_todo", "orders_checked_from", "hk_unlock_seen", "hk_dividends_seen")
META_KEYS = ("source", "rule", "exits", "time_stop_days", "out", "first", "enter", "entry_limit", "swing", "thin_short", "max_borrow_fee_pct", "min_available", "armed_fired", "order_checked",
             "claim", "no_prediction", "opened_as", "fast", "full_diligence_done", "earnings_prediction")


def books() -> dict[str, Any]:
    """Everything the paper account is, so that it can be rebuilt when the database is lost (restore_books). Read in one transaction."""
    from .db import KV, Prediction
    from .simbroker import SimOrder, SimPosition
    # What is empty is left out: written back as a null, an idea without an outcome would count as one that has its outcome. Who approved an order goes by a Telegram number.
    row = lambda x: {c.name: v.partition(":")[0] if c.name == "decided_by" else v for c in x.__table__.columns if (v := getattr(x, c.name)) is not None}
    newest = lambda t: t.id == select(func.max(t.id)).scalar_subquery()          # or the next one gets a number that the ledger and old orders already know
    with session() as db:
        db.connection().exec_driver_sql("BEGIN")             # or cash and holdings could be from either side of a sale
        props = db.scalars(select(Proposal).order_by(Proposal.id)).all()
        live = {p.thesis_id for p in props if p.state in ("proposed", "approved", "submitted", "filled")} | {int(k) for k in rules_todo(db)}
        # The rules know by the ideas of the last weeks what they have traded already: without those a trade that is over would be made again.
        theses = db.scalars(select(Thesis).where(Thesis.id.in_(live) | newest(Thesis) | (Thesis.opened_at >= utcnow() - dt.timedelta(days=60)) & Thesis.tier.not_in(("watch", "none")))).all()
        over = lambda x: {} if x.id in live or x.tier == "watch" else {"mechanism": "", "summary": "", "checks": [], "catalysts": [], "kill_criteria": []}
        return {"at": utcnow(), "kv": {x.key: x.value for x in db.scalars(select(KV).where(KV.key.in_(BOOK_KEYS)))},
                "positions": [row(x) for x in db.scalars(select(SimPosition))],
                "orders": [row(x) for x in db.scalars(select(SimOrder))],
                "proposals": [row(x) | {"rationale": ""} for x in props],
                "predictions": [row(x) | {"payload": {k: v for k, v in (x.payload or {}).items() if k != "note"}} for x in db.scalars(select(Prediction).where((Prediction.stage != "scored") | newest(Prediction)))],
                "theses": [row(x) | {"evidence": [], "situation_snapshot": "", "meta": {k: v for k, v in (x.meta or {}).items() if k in META_KEYS}} | over(x) for x in theses]}


def restore_books(data: dict[str, Any]) -> None:
    """Into a new, empty database (the bot stopped): raw/books.json of the desk-raw branch."""
    from .db import KV, Prediction
    from .simbroker import SimOrder, SimPosition
    with session() as db:
        if db.scalar(select(func.count()).select_from(SimOrder)) or db.scalar(select(func.count()).select_from(Proposal)):
            raise RuntimeError("this database has trades of its own: restore only into a new one")
        for key, value in data["kv"].items():
            db.merge(KV(key=key, value=value))
        for name, table in (("theses", Thesis), ("predictions", Prediction), ("proposals", Proposal), ("positions", SimPosition), ("orders", SimOrder)):
            for r in data[name]:
                for c in table.__table__.columns:
                    kind = c.type.python_type if c.name in r and r[c.name] is not None else None
                    if kind in (dt.datetime, dt.date):
                        r = r | {c.name: kind.fromisoformat(r[c.name])}
                db.merge(table(**r))


def export_status() -> None:
    if get_settings().github_feed_token:
        files: dict[str, str | bytes] = {"status.json": _j(status())}
        with session() as db:
            files["waiting.json"] = _cards(db, utcnow() - dt.timedelta(days=5), Card.status == "ready")      # every find nobody has read yet: the bot makes 160 a day and can pay for 24
            if utcnow().hour % 6 == 1 and utcnow().minute < 30:       # the finds of two days, four times a day: whoever reviews them need not wait for the nightly bundle
                files["cards.json"] = _cards(db, utcnow() - dt.timedelta(days=2))
        if get_settings().broker == "sim":
            try:                        # the status must go out all the same
                files["books.json"] = _line(books(), separators=(",", ":")) + "\n"      # it goes out whole 48 times a day: every blank counts
            except Exception:
                log.exception("the books could not be read")
        push(files, f"Status {utcnow():%Y-%m-%d %H:%M} UTC", RAW_BRANCH, "raw")
