"""An invented market with the real calendars, and a clock that can be moved. Import before tradebot."""
import bisect, datetime as dt, hashlib, math, os, random, sys, tempfile, time, types, re, json
from pathlib import Path
from zoneinfo import ZoneInfo
HERE = Path(__file__).resolve().parent
sys.path.insert(0, os.environ.get("REHEARSE_SRC") or str(HERE.parent.parent / "src"))
import time_machine          # not one of the bot's own packages: uv run --with time-machine

TMP = Path(os.environ.get("REHEARSE_TMP") or tempfile.mkdtemp(prefix="rehearsal_"))
os.environ.update(DATABASE_URL=f"sqlite:///{TMP}/t.db", LEDGER_DIR=str(TMP / "ledger"), NOTES_DIR=str(TMP / "notes"), ANTHROPIC_API_KEYS="", TELEGRAM_BOT_TOKEN="", TELEGRAM_CHAT_ID="",
                  GITHUB_FEED_TOKEN="x", TRADEBOT_TEST="1")
D = dt.date
# market: tz, open, close, holidays, {half day: close}
XMAS = {D(2026, 12, 25), D(2027, 1, 1)}
CAL = {
    "": ("America/New_York", (9, 30), (16, 0), XMAS | {D(2026, 11, 26), D(2027, 1, 18)}, {D(2026, 11, 27): (13, 0), D(2026, 12, 24): (13, 0)}, "USD"),
    ".HK": ("Asia/Hong_Kong", (9, 30), (16, 0), XMAS, {D(2026, 12, 24): (12, 0), D(2026, 12, 31): (12, 0)}, "HKD"),
    ".T": ("Asia/Tokyo", (9, 0), (15, 30), {D(2026, 12, 31), D(2027, 1, 1), D(2027, 1, 11)}, {}, "JPY"),
    ".KS": ("Asia/Seoul", (9, 0), (15, 30), XMAS | {D(2026, 12, 31)}, {}, "KRW"),
    ".TW": ("Asia/Taipei", (9, 0), (13, 30), XMAS, {}, "TWD"),
    ".L": ("Europe/London", (8, 0), (16, 30), XMAS | {D(2026, 12, 28)}, {D(2026, 12, 24): (12, 30), D(2026, 12, 31): (12, 30)}, "GBp"),
    ".AX": ("Australia/Sydney", (10, 0), (16, 0), XMAS | {D(2026, 12, 28)}, {D(2026, 12, 24): (14, 10), D(2026, 12, 31): (14, 10)}, "AUD"),
    ".PA": ("Europe/Paris", (9, 0), (17, 30), XMAS, {D(2026, 12, 24): (14, 5), D(2026, 12, 31): (14, 5)}, "EUR"),
}
CAL[".TWO"] = CAL[".TW"]
FX = {"TWD": 32.0, "HKD": 7.78, "JPY": 156.0, "KRW": 1440.0, "GBP": .745, "AUD": 1.51, "EUR": .86}
BASE = {"MIDC": 31., "LRGE": 210., "TINY": 3.4, "ODDL": 17., "BRDG": 55., "S.TO": .11, "FLO": 5.08, "CSV": 33.06, "CVI": 26.09, "WULF": 10.35, "ALM": 9.88, "SGRY": 27.89, "IONS": 26.81, "XMPT": 18.68, "USA": 5.72, "PERI": 11.22, "VOO": 625., "SPY": 680., "CCOI": 4.0,
        "2513.HK": 640., "3317.HK": 40.5, "6082.HK": 38., "FNDR": 12.5, "FNDS": 9.5, "SPDV": 25., "NEWS": 14., "7203.T": 3100., "005930.KS": 98000., "BP.L": 440., "BHP.AX": 45., "0700.HK": 610.}
VOL = {"TINY": .07, "ODDL": .19, "MIDC": .045, "NEWS": .16, "XMPT": .004, "PERI": .003, "VOO": .006, "SPY": .006, "USA": .006, "CCOI": .05, "FNDR": .008, "FNDS": .008, "SPDV": .012, "2513.HK": .02, "3317.HK": .02, "6082.HK": .02}
DIVS = {}                 # symbol: [(ex day, amount, first moment Yahoo lists it (utc) or None)]
MOVE = {}                 # (symbol, day): forced return of the day, all of it at the opening
HOLIDAY = os.environ.get("REHEARSE_HOLIDAY", "none")      # what Yahoo does on a closed day: none | null | flat | live (flat, and the time of the last trade moves on)
DOWN = set()              # symbols without an answer
ANCHOR = D(2026, 12, 28)
UTC = dt.UTC

def cal(sym):
    if sym.startswith("^"):
        sym = {"^HSI": "X.HK", "^N225": "X.T", "^KS11": "X.KS", "^FTSE": "X.L", "^AXJO": "X.AX", "^FCHI": "X.PA"}.get(sym, "X")
    m = re.search(r"(\.[A-Z]+)$", sym)
    return CAL.get(m[1] if m else "", CAL[""])

_sess, _path = {}, {}
def sessions(sym):
    c = cal(sym)
    k = id(c)
    if k not in _sess:
        d, out = D(2025, 11, 1), []
        while d < D(2027, 2, 20):
            if d.weekday() < 5 and d not in c[3]:
                z = ZoneInfo(c[0])
                out.append((d, dt.datetime.combine(d, dt.time(*c[1]), z).timestamp(), dt.datetime.combine(d, dt.time(*c[4].get(d, c[2])), z).timestamp()))
            d += dt.timedelta(days=1)
        _sess[k] = out
    return _sess[k]

def path(sym):
    """[(open, close)] of each session; the close of ANCHOR's or the session before is BASE."""
    if sym not in _path:
        ss, r = sessions(sym), random.Random(int(hashlib.md5(sym.encode()).hexdigest()[:8], 16))
        v, px, rows = VOL.get(sym, .015), 1.0, []
        for d, *_ in ss:
            gap, day = r.gauss(0, v / 3), r.gauss(0, v)
            if (sym, d) in MOVE:
                gap, day = MOVE[sym, d], 0.0
            for ex, a, *_ in DIVS.get(sym, []):
                if ex == d:
                    gap -= a / BASE.get(sym, 50.)
            o = px * math.exp(gap); px = o * math.exp(day)
            rows.append((o, px))
        i = max(i for i, s in enumerate(ss) if s[0] <= ANCHOR)
        k = BASE.get(sym, 50.) / rows[i][1]
        _path[sym] = [(o * k, c * k) for o, c in rows]
    return _path[sym]

def price_at(sym, i, t):
    d, a, z = sessions(sym)[i]
    o, c = path(sym)[i]
    f = min(max((t - a) / (z - a), 0), 1)
    return o + (c - o) * f

VOLUME = {"PERI": 3e5, "FLO": 6e6}
calls = {}
def chart(symbol, timeout=15, **p):
    from tradebot import market
    now = time.time()
    calls[symbol] = calls.get(symbol, 0) + 1
    if symbol in DOWN:
        raise LookupError(f"no prices for {symbol}: test")
    if symbol.endswith("=X"):
        cur = symbol[:-2]
        if cur in FX:
            return {"meta": {"regularMarketPrice": FX[cur], "currency": cur, "regularMarketTime": now}, "timestamp": [int(now)], "indicators": {"quote": [{"close": [FX[cur]]}]}}
        raise market.Unknown(symbol)
    c = cal(symbol); ss = sessions(symbol); z = ZoneInfo(c[0])
    n = bisect.bisect_right([s[1] for s in ss], now) - 1          # the last session that has begun
    if n < 0: raise market.Unknown(symbol)
    last_t = min(now, ss[n][2]); px = price_at(symbol, n, last_t)
    today = dt.datetime.fromtimestamp(now, z).date()
    closed_day = today.weekday() < 5 and today in c[3]
    if closed_day and HOLIDAY == "live":
        op = dt.datetime.combine(today, dt.time(*c[1]), z).timestamp()
        if now >= op: last_t = min(now, dt.datetime.combine(today, dt.time(*c[2]), z).timestamp())
    meta = {"symbol": symbol, "currency": c[5], "regularMarketPrice": px, "regularMarketTime": int(last_t), "gmtoffset": int(dt.datetime.fromtimestamp(now, z).utcoffset().total_seconds()),
            "instrumentType": "ETF" if symbol in ("SPY", "VOO", "XMPT", "FNDR") else "EQUITY", "shortName": f"{symbol} Inc", "longName": f"{symbol} Inc"}
    rng, itv = p.get("range", "1d"), p.get("interval", "1d")
    if itv == "1m":
        return {"meta": meta, "timestamp": [int(last_t)], "indicators": {"quote": [{"open": [px], "high": [px], "low": [px], "close": [px], "volume": [1]}]}}
    days = {"1d": 1, "5d": 7, "1mo": 31, "3mo": 92, "6mo": 183, "1y": 366, "2y": 800}[rng]
    rows = []
    for i in range(n + 1):
        d, a, e = ss[i]
        if a < now - days * 86400 and i < n: continue
        o, cl = path(symbol)[i]
        if i == n: cl = px
        hi, lo = max(o, cl) * (1 + VOL.get(symbol, .015) / 2), min(o, cl) * (1 - VOL.get(symbol, .015) / 2)
        if symbol.endswith('.HK') and d in c[4]:               # as Yahoo really shows Hong Kong's half days: 24.12.2025, 31.12.2025, 24.12.2026
            rows.append((int(a), cl, cl, cl, cl, 0)); continue
        rows.append((int(a), o, hi, lo, cl, VOLUME.get(symbol, 6e7 / BASE.get(symbol, 50.) * FX.get(c[5].upper()[:3], 1) * (100 if c[5] == "GBp" else 1))))
    if HOLIDAY in ("null", "flat", "live"):
        for h in sorted(c[3]):
            a = dt.datetime.combine(h, dt.time(*c[1]), z).timestamp()
            if h.weekday() < 5 and now - days * 86400 <= a <= now:
                rows.sort(); prev = [r for r in rows if r[0] < a]
                if prev:
                    q = prev[-1][4]
                    rows.append((int(a), None, None, None, None, None) if HOLIDAY == "null" else (int(a), q, q, q, q, 0))
        rows.sort()
    if itv == "1h":
        rows = [r for r in rows if r[4] is not None]
    ev = {}
    if "div" in p.get("events", ""):
        for ex, amt, seen in DIVS.get(symbol, []):
            a = dt.datetime.combine(ex, dt.time(*c[1]), z).timestamp()
            if a <= now and a >= now - days * 86400 and (seen is None or now >= seen.replace(tzinfo=UTC).timestamp()):
                ev.setdefault("dividends", {})[str(int(a))] = {"amount": amt, "date": int(a)}
    return {"meta": meta, "timestamp": [r[0] for r in rows], "events": ev,
            "indicators": {"quote": [dict(zip(("open", "high", "low", "close", "volume"), map(list, zip(*[r[1:] for r in rows]))))] if rows else [{"open": [], "high": [], "low": [], "close": [], "volume": []}]}}
