"""The ten odd days, with the bot's own job table. Usage: run.py [start] [end]; REHEARSE_HOLIDAY = none|null|flat|live"""
import world as W
import datetime as dt, json, logging, os, shutil, sys, threading, time, traceback, types, collections
from zoneinfo import ZoneInfo
UTC = dt.UTC
START = dt.datetime.fromisoformat(os.environ.get("REHEARSE_START", "2026-12-28T22:30")).replace(tzinfo=UTC)
END = dt.datetime.fromisoformat(sys.argv[1]).replace(tzinfo=UTC) if len(sys.argv) > 1 else dt.datetime(2027, 1, 8, 23, 0, tzinfo=UTC)
ONLY_TRADES = os.environ.get("ONLY_TRADES")
D = W.D
W.DIVS.update({"XMPT": [(D(2026, 12, 29), .085, None), (D(2027, 1, 4), .085, dt.datetime(2027, 1, 4, 20))], "FLO": [(D(2026, 12, 31), .06, None)], "VOO": [(D(2026, 12, 31), 1.9, None)], "SPY": [(D(2026, 12, 18), 1.9, None)],
               "FNDS": [(D(2027, 1, 4), .08, None)], "FNDR": [(D(2026, 12, 31), .09, None)], "SPDV": [(D(2027, 1, 6), 2.0, dt.datetime(2027, 1, 6, 14, 30))], "2513.HK": [(D(2027, 1, 4), 2.0, None)], "BP.L": [(D(2026, 12, 31), 6., None)]})
W.MOVE.update({("CSV", D(2027, 1, 4)): -.14, ("WULF", D(2026, 12, 31)): .03})
tm = W.time_machine.travel(START, tick=False); T = tm.start()
import httpx
def no_net(*a, **k): raise httpx.ConnectError("no network in the rehearsal")
for n in ("get", "post", "request", "stream", "put"): setattr(httpx, n, no_net)
httpx.Client.send = no_net
time.sleep = lambda s: None
from tradebot import (armed, borrow, brain, cards, cash, config, datatools, db, diary, execution, explore, feed, fundrights, health, hedge, hkdividends, hkunlock, inbox, insiders, ledger, llm, lookback, main, market,
                      newshares, notices, filings, collectors, page, payouts, pulse, readers, recorder, review, scan, simbroker, specials, telegram, selftest, earnings)
from tradebot import newspaper
from tradebot.db import Proposal, Thesis, Item, Decision, Mission, select, session
newspaper.LEAST = 5
now = lambda: dt.datetime.now(UTC)
stamp = lambda: f"{now():%a %d %b %H:%M}"
OUT = open(W.TMP / "log.txt", "w")
def say(*a):
    s = " ".join(map(str, a)); print(s, file=OUT, flush=True)
logging.basicConfig(level=logging.INFO, handlers=[logging.StreamHandler(OUT)], format="%(message)s")
errs = collections.Counter()
class H(logging.Handler):
    def emit(self, r):
        if r.levelno >= logging.WARNING:
            e = f" {r.exc_info[0].__name__}: {str(r.exc_info[1])[:150]}" if r.exc_info else ""
            k = (r.name, r.getMessage()[:140] + e); errs[k] += 1
            if errs[k] == 1:
                say("  !!", stamp(), r.levelname, *k)
                if r.exc_info: say("".join(traceback.format_tb(r.exc_info[2])[-3:]))
logging.getLogger().handlers = [H()]
market.chart = W.chart
import models
fake = types.SimpleNamespace(parse=models.parse, agent=models.agent, text=models.text, research=models.research, _call=lambda *a, **k: 1 / 0)
for m in list(sys.modules.values()):
    if getattr(m, "__name__", "").startswith("tradebot") and hasattr(m, "claude"): m.claude = lambda: fake
sent = []
def tell(text, buttons=None, topic="Alerts", thread_id=None):
    sent.append((stamp(), topic, text))
    if topic in ("Alerts", "Brief") : say(f"--- {stamp()} [{topic}] {text}")
    return True
telegram.send = tell; telegram.send_later = lambda t, topic="Alerts": tell(t, topic=topic); telegram.send_file = lambda *a, **k: None; telegram.start_listener = lambda: None
def ib(file="usa.txt"):
    syms = {"usa.txt": [s for s in W.BASE if "." not in s] + ["ZZA", "ZZB", "RBLX", "TTWO", "EA", "U", "APP", "XOM", "OXY"], "hongkong.txt": ["700", "2513", "3317", "6082"], "japan.txt": ["7203"], "australia.txt": ["BHP"]}[file]
    fee = {"CCOI": 6.0, "NEWS": 30., "2513": 8., "3317": 12., "6082": 9., "FNDR": 2., "FNDS": 2.}
    rows = [f"{s}|USD|x|1|x|1.0|{fee.get(s, .4)}|500000|" for s in syms] + [f"Q{i}|USD|x|1|x|1.0|0.4|500000|" for i in range(1200)]
    return "#BOF|2026\n#SYM|CUR|NAME|CON|ISIN|REBATERATE|FEERATE|AVAILABLE|\n" + "\n".join(rows) + "\n#EOF|1\n"
borrow._download = lambda file="usa.txt": ib(file)
borrow.allowed_hk = lambda s: True
cash.look = lambda tk: {"left": 1.0, "cash": 1e7, "loss": 1e7, "end": "2026-09-30"} if tk == "NEWS" else {}
def get(url, **p):
    if "1823.gov.hk" in url:
        ev = [f"{y}{x}" for y in (2025, 2026, 2027) for x in ("0101", "0217", "0218", "0219", "0403", "0406", "0501", "0525", "0619", "0701", "0926", "1001", "1019", "1225")]
        return types.SimpleNamespace(content=("\ufeff" + json.dumps({"vcalendar": [{"vevent": [{"dtstart": [e, {}]} for e in ev]}]})).encode())
    raise httpx.ConnectError("no network in the rehearsal")
pulse._get = get
LIST = [("3317.HK", "Xunce", D(2025, 12, 30)), ("6082.HK", "Biren", D(2026, 1, 2)), ("2513.HK", "Zhipu", D(2026, 1, 8))]
hkunlock.listings = lambda y: [dict(code=c, name=n, listed=d) for c, n, d in LIST if d.year == y]
hkunlock.also_mainland = lambda c: False
hkdividends.coming = lambda: [{"code": "0700.HK", "name": "Tencent", "ex": D(2027, 1, 8), "cash": {"HKD": 25.}}]
offers = {"FNDR": {"record": "2026-12-28", "last": "2027-01-07", "url": "u", "day": "2026-12-20"}, "FNDS": {"record": "2026-12-28", "last": "2027-01-22", "url": "u", "day": "2026-12-20"}}
fundrights.offers = lambda: offers
UNI = ["ZZA", "ZZB", "WULF", "IONS", "CCOI", "NEWS", "SPDV", "FLO"]
scan.universe = lambda: list(UNI)
def closes(symbols, day, pause=0):
    scan._refused.clear(); out = {}
    for s in symbols:
        r = [(b["t"].replace(tzinfo=UTC).astimezone(scan.NY).date(), b["c"]) for b in market.bars(s, "1mo")]
        if r and r[-1][0] == day: out[s] = [c for _, c in r]
    return out
scan.closes = closes
def halts(day):
    if day.weekday() > 4 or day in W.CAL[""][3]: raise LookupError("the list was empty")
    return {"ZZQ"}
scan.halts = halts
pages = []
feed.push = lambda files, msg, branch="b", root="feed", fresh=False: ((say(f"  push {stamp()} {msg}: {[f for f in files if '20' in f][:4]}") if not msg.startswith(("Status", "Page")) else pages.append((stamp(), files)) if msg.startswith("Page") else None), "sha")[1]
health._behind = lambda: []
collectors.run_all = filings.collect = notices.collect = lambda: None
for n in ("run_all",): getattr(collectors, n).__name__ = n
# Company reports: seven days round New Year, or from the third day of the rehearsal on. This step was switched off here until 29 December 2026, and so nobody saw that it bought a week early.
_first = max(START.date() + dt.timedelta(days=1), D(2026, 12, 30))
REPORTS = {tk: {"date": str(_first + dt.timedelta(days=k)), "time": hour, "eps_forecast": "1.0", "n_estimates": "9", "quarter": "Dec/2026", "last_year_eps": "0.9"} for tk, k, hour in (
    ("U", 0, "time-not-supplied"), ("RBLX", 1, "time-after-hours"), ("XOM", 1, "time-pre-market"), ("EA", 5, "time-pre-market"), ("APP", 5, "time-after-hours"), ("OXY", 6, "time-pre-market"), ("TTWO", 7, None))}
earnings.calendar = lambda days=30: {k: v for k, v in REPORTS.items() if v["date"] >= str(now().date())}
earnings.implied_move = lambda symbol, event: None                   # as since December 2026

db.init_db()
if os.environ.get("REHEARSE_ALLOWANCE"):      # dollars a day, as in a normal month: an empty database would hand the whole month's money to its last days
    from tradebot.db import ApiUsage
    left_days = ((START.replace(day=1) + dt.timedelta(days=32)).replace(day=1).date() - START.date()).days
    with session() as s: s.add(ApiUsage(key_index=0, ts=START.replace(day=1, hour=1, tzinfo=None), model="invented", purpose="chat", cost_usd=config.get_settings().pipeline_budget - float(os.environ["REHEARSE_ALLOWANCE"]) * left_days))
# ---- what is held
exits_r = config.load_yaml("strategy.yaml")["readers"]["exits"]
plan = json.loads(open("inbox/20261227-0300-PERI.json").read()), json.loads(open("inbox/20261227-0500-XMPT.json").read())
HELD = [("FLO", 5, "2026-12-28T14:31"), ("CSV", 5, "2026-12-24T14:31"), ("CVI", 6, "2026-12-28T16:12"), ("WULF", 5, "2026-12-23T14:35"), ("ALM", 10, "2026-12-22T14:31"), ("SGRY", 5, "2026-12-28T14:32"), ("IONS", 7, "2026-12-28T14:33"),
        ("XMPT", 19, "2026-12-28T14:34"), ("USA", 20, "2026-12-28T14:35"), ("PERI", 27, "2026-12-28T14:36")]
from tradebot.risk import size
def put(sym, days, at, side="buy", notional=400., src="readers", exits=None, order=None):
    fx = simbroker.fx_to_usd(sym); px = W.BASE[sym] * fx; q = round(notional / px, 4); at = dt.datetime.fromisoformat(at)
    with session() as s:
        th = Thesis(ticker=sym, driver=f"test {sym}", mechanism="m", direction="long" if side == "buy" else "short", probability=.6, expected_move_pct=5, horizon_days=9, tier="small", opened_at=at - dt.timedelta(hours=8), summary=f"{sym} summary",
                    meta={"source": src, "time_stop_days": days, "exits": exits or exits_r, "announced": True, "no_prediction": True, "enter": "next_open", "order_checked": True})
        s.add(th); s.flush()
        sg = 1 if side == "buy" else -1
        stop = px * (1 - sg * .12)
        s.add(Proposal(thesis_id=th.id, symbol=sym, side=side, qty=q, entry_ref_price=px, stop_price=stop, take_profit=px * (1 + sg * .6), notional=notional, risk_usd=q * px * .12, state="filled", client_order_id=f"tb-{sym}", fill_price=px, filled_at=at,
                       created_at=at, peak_price=px, hold_until=execution._hold_until(sym, at, days)))
        s.add(simbroker.SimOrder(client_order_id=f"tb-{sym}", symbol=sym, side=side, qty=q, status="filled", filled_avg_price=px, commission=simbroker.fee(sym, q, px), created_at=at, filled_at=at))
        s.add(simbroker.SimPosition(symbol=sym, qty=sg * q, avg_price=px))
        s.flush(); return th.id, q * px * sg
total = 0
for x in HELD: total += put(*x, src="readers" if x[0] in ("FLO", "CSV", "WULF", "SGRY") else "claude_code")[1]
with session() as s:
    vq = round(total / W.BASE["VOO"], 4)
    s.add(simbroker.SimOrder(client_order_id="hedge-1", symbol="VOO", side="sell", qty=vq, status="filled", filled_avg_price=W.BASE["VOO"], commission=.35, created_at=dt.datetime(2026, 12, 28, 14, 40), filled_at=dt.datetime(2026, 12, 28, 14, 40)))
    s.add(simbroker.SimPosition(symbol="VOO", qty=-vq, avg_price=W.BASE["VOO"]))
    db.kv_set(s, "sim_cash", str(10000 - total + vq * W.BASE["VOO"])); db.kv_set(s, "sim_borrow_date", "2026-12-28"); db.kv_set(s, "sim_dividend_date", "2026-12-28"); db.kv_set(s, "orders_checked_from", "2026-12-28T00:00:00")
    db.kv_set(s, "readers_done", db.utcnow().isoformat())
# ---- what waits: 2513 as the rule makes it (forced in), 3317 and CCOI from their own files; other markets through the readers
for f in os.listdir("inbox"):        # everything else in the inbox is history
    if f.endswith(".json") and f not in ("20261228-2245-CCOI.json", "20261228-1751-3317.HK.json", *os.environ.get("LIVE_INBOX", "").split()):
        with session() as s: db.log_decision(s, "inbox_imported", f)
def waiting(sym, days, way="short", src="hk_unlock", exits=None, **meta):
    with session() as s:
        th = Thesis(ticker=sym, driver=f"waiting {sym}", mechanism="m", direction=way, probability=.7, expected_move_pct=9, horizon_days=9, tier="small", summary=f"{sym}", opened_at=db.utcnow(),
                    meta={"source": src, "time_stop_days": days, "exits": exits or config.load_yaml("strategy.yaml")[src]["exits"], "enter": "next_open", "no_prediction": True, "full_diligence_done": True, **meta})
        s.add(th); s.flush(); tid = th.id
    recorder.on_thesis(tid); execution.propose(tid); return tid
if not os.environ.get("NO_EXTRA"):
    waiting("2513.HK", 6, max_borrow_fee_pct=100)
    for x in ("7203.T", "005930.KS", "BP.L", "BHP.AX"): waiting(x, 5, "long", "readers")
def item(source, tk, form, text, at, **m):
    with session() as s:
        s.add(Item(source=source, external_id=f"{tk}{at}", title=f"{tk} {form}", text=text, published_at=dt.datetime.fromisoformat(at), observed_at=dt.datetime.fromisoformat(at), url="https://sec.gov/x", meta={"ticker": tk, "form": form, **m}, triaged=True, triage={}))
events = [(dt.datetime(2026, 12, 29, 21, 30), lambda: (item("sec/8-K", "SPDV", "8-K", "The board declared a special cash dividend of $2.00 per share, payable on January 15, 2027 to holders of record on January 6, 2027.", "2026-12-29T21:29:00", items=["8.01"]),
                                                      item("sec/S-1", "NEWS", "S-1", "registration", "2026-12-29T21:20:00")))]
# ---- the bot's own table of jobs
jobs = []
class Sch:
    def __init__(self, **k):
        from apscheduler.schedulers.background import BackgroundScheduler
        self.s = BackgroundScheduler(**k); self.tz = k["timezone"]
    def add_job(self, fn, trigger, max_instances=1, next_run_time=None, executor=None, **a):
        a = {k: v for k, v in a.items()}
        t = self.s._create_trigger(trigger, dict(a, timezone=a.pop("timezone")) if "timezone" in a else a)
        if trigger == "interval" and getattr(t, "timezone", None) is None: pass
        jobs.append({"fn": fn, "t": t, "kind": trigger, "next": next_run_time or t.get_next_fire_time(None, dt.datetime.now(UTC))})
    def start(self): pass
main.BlockingScheduler = Sch
telegram_names = None
inbox_poll = inbox.import_inbox
main.run(); logging.getLogger().handlers = [H()]
import apscheduler
SKIP = {"after_start", "startup_selftest"}
import random as _r
q = _r.Random(int(os.environ.get("SEED", 3)))
def news():
    """every quarter of an hour a few items, some of them to be sorted by the small model"""
    if now().minute % 15: return
    for _ in range(q.randint(0, 3)):
        tk = q.choice(models.UNI[:13]); at = (db.utcnow() - dt.timedelta(minutes=q.randint(1, 300)))
        src, form = q.choice([("sec/8-K", "8-K"), ("sec/8-K", "8-K"), ("news/reuters", ""), ("fda", ""), ("sec/424B5", "424B5"), ("sec/S-1", "S-1"), ("exchange/asx", ""), ("news/x", "")])
        with session() as s:
            s.add(Item(source=src, source_tier=q.choice([1, 2, 3]), external_id=f"n{q.random()}", title=f"{tk} {q.choice(models.WHAT)}", text="It said so on 2026-12-28. " * 20, published_at=at if q.random() < .9 else None, observed_at=db.utcnow(),
                       url=f"https://www.example.com/{q.randint(1, 9999)}", meta={"ticker": tk, **({"form": form, "items": [q.choice(["8.01", "3.02", "2.02", "1.01"])]} if form else {})}))
say("jobs:", [j["fn"].__name__ for j in jobs])
def snapshot_state():
    with session() as s:
        return {(p.id, p.symbol): p.state for p in s.scalars(select(Proposal))}
before, cashlog = {}, []
hm = lambda x: x and f"{x:%a %d %b %H:%M}"
def changes():
    global before
    after = snapshot_state()
    for k, v in after.items():
        if before.get(k) != v:
            with session() as s: p = s.get(Proposal, k[0]); th = s.get(Thesis, p.thesis_id) if p.thesis_id else None
            say(f"* {stamp()} {k[1]} {p.side} {before.get(k)} -> {v}" + (f" fill {p.fill_price:.4g}, leaves {hm(p.hold_until)}" if v == "filled" else f" {p.exit_reason} exit {p.exit_price} pnl {p.pnl_usd:.2f}" if v == "closed" else f" {p.note}"))
    before = after
_kv = {}
def money():
    with session() as s:
        for k in ("sim_borrow_date", "sim_dividend_date", "sim_dividends", "sim_borrow_paid", "scan_day", "lookback_day", "borrow_day", "earnings_cal"):
            v = db.kv_get(s, k)
            if _kv.get(k) != v and k not in ("earnings_cal",):
                say(f"  kv {stamp()} {k} = {v[:260]}  (cash {float(db.kv_get(s, 'sim_cash')):.2f})")
                _kv[k] = v
def open_any(t):
    return any(simbroker.market_open(x, t) or simbroker.market_open(x, t + dt.timedelta(minutes=10)) for x in ("SPY", "X.HK", "X.T", "X.L", "X.AX"))
t = START; real = time.perf_counter(); n = 0
money(); before = snapshot_state()
while t <= END:
    T.move_to(t)
    for at, f in list(events):
        if now().replace(tzinfo=None) >= at: f(); events.remove((at, f))
    for j in jobs:
        name = j["fn"].__name__
        if j["next"] is None or j["next"] > now(): continue
        if name not in SKIP and not (ONLY_TRADES and name not in ("trade_cycle", "rules_cycle", "inbox_cycle", "send_daily", "run_protocol")):
            j["fn"]()
        j["next"] = j["t"].get_next_fire_time(j["next"], now() + dt.timedelta(seconds=1)) if j["kind"] != "date" else None
        while j["next"] and j["next"] <= now(): j["next"] = j["t"].get_next_fire_time(j["next"], now() + dt.timedelta(seconds=1))
    news(); changes(); money(); n += 1
    m = t.minute % 60
    t += dt.timedelta(minutes=5 if open_any(t) else 15) if not os.environ.get("STEP") else dt.timedelta(minutes=int(os.environ["STEP"]))
say(f"done: {n} steps, {time.perf_counter() - real:.0f} s")
with session() as s:
    for p in s.scalars(select(Proposal).order_by(Proposal.id)): say(p.symbol, p.side, p.state, "filled", hm(p.filled_at), "until", hm(p.hold_until), "closed", hm(p.closed_at), p.exit_reason, round(p.pnl_usd or 0, 2), p.note)
    for o in s.scalars(select(simbroker.SimOrder).order_by(simbroker.SimOrder.filled_at)): say("  order", o.symbol, o.side, round(o.qty, 3), o.filled_avg_price and round(o.filled_avg_price, 4), hm(o.filled_at), round(o.commission, 2))
for k, v in errs.most_common(): say(v, k)
json.dump([(a, {k: (v if isinstance(v, str) else "") for k, v in f.items()}) for a, f in pages[::16]], open(W.TMP / "pages.json", "w"), indent=1)
say("ASKED", dict(models.asked))
from tradebot.db import Card
with session() as s:
    say("CARDS", collections.Counter(c.status for c in s.scalars(select(Card))), "THESES", collections.Counter(((t.meta or {}).get("source"), t.tier, t.status) for t in s.scalars(select(Thesis))))
    say("LEADS", collections.Counter((l.status, l.signal_kind) for l in s.scalars(select(db.Lead))))
    say("DECISIONS", collections.Counter(d.kind for d in s.scalars(select(Decision))))
json.dump({k: v for k, v in models.seen.items()}, open(W.TMP / "prompts.json", "w"), indent=1)
json.dump(sent, open(W.TMP / "sent.json", "w"), indent=1)
print(W.TMP)
