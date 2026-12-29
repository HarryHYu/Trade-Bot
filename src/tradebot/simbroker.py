"""Built-in paper broker. No account needed: fills at live market prices (Yahoo) with slippage and
IBKR-style commission, tracks cash and positions in the database, supports longs and shorts.
Same interface as broker.Alpaca, so the rest of the bot does not care which one is active."""
from __future__ import annotations

import datetime as dt
import json
import logging
import math
import threading
import time
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import DateTime, Float, String, delete, func
from sqlalchemy.orm import Mapped, mapped_column

from .config import get_settings
from .db import Base, KV, is_halted, kv_get, kv_set, select, session, utcnow

SLIPPAGE = 0.0005          # the least you lose on every fill: 5 bps
SLIP_OF_SWING = 0.05       # wild stocks have wide spreads: 5% of a normal day's move, so 0.1% in a stock that moves 2% a day and 0.5% at 10%
SLIPPAGE_MAX = 0.01
# What a small account pays for one order, in dollars: the price list of Interactive Brokers on 28 December 2026 (the cheaper of its two plans) and about what the exchange takes on top. (part of the value, least
# amount). Until then a flat $1 stood here: three times too much in New York, less than half the truth in Hong Kong, a third of it in Sydney.
_EURO = (.0006, 1.33)
FEES = {".HK": (.0006, 2.30), ".SI": (.0012, 1.92), ".AX": (.0009, 3.26), ".T": (.0006, .49), ".KS": (.0007, 2.80), ".KQ": (.0007, 2.80), ".TW": (.0009, 2.42), ".TWO": (.0009, 2.42), ".KL": (.0012, 2.88),
        ".SS": (.0006, 2.25), ".SZ": (.0006, 2.25), ".NS": (.0002, .06), ".BO": (.0002, .06), ".L": (.0006, 1.28), ".IL": (.0006, 1.70), ".ST": (.0006, .95), ".OL": (.0006, 1.01), ".CO": (.0006, 1.43),
        ".SW": (.0006, 1.73), ".WA": (.0006, 1.20), ".TO": (.002, .70), ".V": (.002, .70), ".CN": (.002, .70), ".NE": (.002, .70)} | dict.fromkeys((".PA", ".AS", ".BR", ".MC", ".MI", ".VI", ".DE", ".HE", ".LS", ".IR"), _EURO)
ELSEWHERE = (.0015, 2.0)    # exchanges that are not in that list
TAXES = {".L": (.005, 0), ".IR": (.01, 0), ".TW": (0, .003), ".TWO": (0, .003), ".HK": (.001, .001), ".NS": (.001, .001), ".BO": (.001, .001)}   # the state's share of a purchase and of a sale
log = logging.getLogger(__name__)
NY = ZoneInfo("America/New_York")
ACTING = threading.RLock()  # one thing at a time touches cash and holdings: the trading pass and /flatten run in different threads
_splitting = threading.Lock()


class SimOrder(Base):
    __tablename__ = "sim_orders"
    client_order_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32))
    side: Mapped[str] = mapped_column(String(8))
    qty: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16), default="new")
    filled_avg_price: Mapped[float | None] = mapped_column(Float)
    commission: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    filled_at: Mapped[dt.datetime | None] = mapped_column(DateTime)


class SimPosition(Base):
    __tablename__ = "sim_positions"
    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    qty: Mapped[float] = mapped_column(Float)        # negative = short
    avg_price: Mapped[float] = mapped_column(Float)


_px_cache: dict[str, tuple[float, float]] = {}
_own_px: dict[str, float] = {}                       # the same price in the share's own currency
_fx_odd: dict[str, tuple[float, float]] = {}         # a rate nobody believes yet, and when it was first seen
FX_AGAIN = 600                         # so long it must stay before it is believed: the same wrong answer comes twice within one trading pass
_traded_at: dict[str, float] = {}      # when each quoted security last traded, as Yahoo reports it
_unsure: set[str] = set()              # holdings whose price may still hide a split (adjust_splits) or a dividend (adjust_dividends)
_no_price: set[str] = set()            # holdings valued at their last known price because Yahoo did not answer; not traded meanwhile
SPLIT_WAIT = 20 * 60                   # how long an unexplained jump waits for the split to be listed
_div_asked: dict[str, dt.datetime] = {}  # when the list of dividends last answered for a holding, in its exchange's time
_fell: dict[str, float] = {}           # holdings that came back from the night more than 10% lower, with the price before (adjust_splits); nobody has looked yet why
FROZEN_AFTER = 14 * 86400              # a holding that has not traded for this long is closed at its last price
FROZEN_LONGER = {".HK": 120 * 86400}   # Hong Kong lets a share stand still for up to 18 months before it takes it off the exchange: after two weeks nobody gets the last price for it, up or down
STALE_AFTER = 45 * 60                  # Yahoo runs up to 20 minutes late on some exchanges
_fx_cache: dict[str, tuple[float, float]] = {}

# Exchange hours by Yahoo suffix: (timezone, open, close). Everything else trades on New York hours.
def _hours(tz: str, o: tuple[int, int], c: tuple[int, int], *suffixes: str) -> dict[str, tuple[str, dt.time, dt.time]]:
    return {s: (tz, dt.time(*o), dt.time(*c)) for s in suffixes}


EXCHANGES = {
    **_hours("Australia/Sydney", (10, 0), (16, 0), ".AX"), **_hours("Pacific/Auckland", (10, 0), (16, 45), ".NZ"),
    **_hours("Asia/Tokyo", (9, 0), (15, 30), ".T"), **_hours("Asia/Seoul", (9, 0), (15, 30), ".KS", ".KQ"),
    **_hours("Asia/Taipei", (9, 0), (13, 30), ".TW", ".TWO"), **_hours("Asia/Hong_Kong", (9, 30), (16, 0), ".HK"),
    **_hours("Asia/Shanghai", (9, 30), (15, 0), ".SS", ".SZ"), **_hours("Asia/Kolkata", (9, 15), (15, 30), ".NS", ".BO"),
    **_hours("Asia/Singapore", (9, 0), (17, 0), ".SI"), **_hours("Asia/Kuala_Lumpur", (9, 0), (17, 0), ".KL"),
    **_hours("Asia/Jakarta", (9, 0), (16, 0), ".JK"), **_hours("Asia/Bangkok", (10, 0), (16, 30), ".BK"),
    **_hours("Europe/London", (8, 0), (16, 30), ".L", ".IL"), **_hours("Europe/Dublin", (8, 0), (16, 30), ".IR"),
    **_hours("Europe/Lisbon", (8, 0), (16, 30), ".LS"), **_hours("Europe/Paris", (9, 0), (17, 30), ".PA", ".AS", ".BR", ".MC", ".MI", ".VI", ".SW"),
    **_hours("Europe/Berlin", (9, 0), (17, 30), ".DE"), **_hours("Europe/Stockholm", (9, 0), (17, 30), ".ST"),
    **_hours("Europe/Oslo", (9, 0), (16, 20), ".OL"), **_hours("Europe/Copenhagen", (9, 0), (17, 0), ".CO"),
    **_hours("Europe/Helsinki", (10, 0), (18, 30), ".HE"), **_hours("Europe/Warsaw", (9, 0), (17, 0), ".WA"),
    **_hours("Europe/Istanbul", (10, 0), (18, 0), ".IS"), **_hours("Africa/Johannesburg", (9, 0), (17, 0), ".JO"),
    **_hours("America/Toronto", (9, 30), (16, 0), ".TO", ".V", ".NE", ".CN"), **_hours("America/Sao_Paulo", (10, 0), (17, 0), ".SA"),
    **_hours("America/Mexico_City", (8, 30), (15, 0), ".MX"), **_hours("Europe/Athens", (10, 15), (17, 20), ".AT"),
    **_hours("Asia/Riyadh", (10, 0), (15, 0), ".SR"),   # trades Sunday to Thursday; Fridays are caught by tradable_now
}


# Weekdays on which exchanges abroad stay closed (None) or stop early (local time). The days round New Year as Yahoo's prices of a year before show them; 4, 11 and 26 January from the public holidays.
# New York follows market._holidays.
_EVE, _NEW_YEAR, _EPIPHANY = dt.date(2026, 12, 31), dt.date(2027, 1, 1), dt.date(2027, 1, 6)
OFF: dict[str, dict[dt.date, dt.time | None]] = {s: {_NEW_YEAR: None} for s in EXCHANGES if s not in (".NS", ".BO", ".SR")}
for _days, _at, _suffixes in (((_EVE,), None, ".T .KS .KQ .BK .JK .DE .MI .VI .SW .ST .OL .CO .HE .WA .SA"), ((_EPIPHANY,), None, ".ST .HE .WA .AT"), ((dt.date(2027, 1, 4),), None, ".NZ"),
                              ((dt.date(2027, 1, 11),), None, ".T"), ((dt.date(2027, 1, 26),), None, ".AX .NS .BO"), ((_EVE,), dt.time(12, 0), ".HK .SI .JO"), ((_EVE,), dt.time(12, 30), ".L .IL .IR"),
                              ((_EVE,), dt.time(12, 45), ".NZ"), ((_EVE,), dt.time(13, 5), ".LS"), ((_EVE,), dt.time(14, 5), ".PA .AS .BR .MC"), ((_EVE,), dt.time(14, 10), ".AX"),
                              ((dt.date(2026, 12, 30),), dt.time(14, 5), ".DE .VI")):        # Deutsche Boerse's calendar for the end of 2026
    for _s in _suffixes.split():
        OFF.setdefault(_s, {}).update(dict.fromkeys(_days, _at))
# February to December 2027 from the exchanges' own lists, read on 29 December 2026 (Hong Kong: circular CT/077/26; Taiwan with the two days on which it only settles; Sydney, London, Toronto, Euronext),
# for Singapore, Tokyo, Korea, New Zealand, Malaysia, Indonesia and Helsinki from the public holidays; Shanghai, Frankfurt and Madrid from the exchange; Euronext's hour on the half days is last year's.
# Missing: Switzerland, the eves in Stockholm and Copenhagen, India, Thailand, Brazil and every market not named here: there an order on a holiday finds no fresh price and waits (tradable_now), but a time stop
# may come a day early.
OFF_2027 = {
    ".HK": "0208 0209 0326 0329 0405 0513 0609 0701 0916 1001 1008 1227", ".TW .TWO": "0202 0203 0204 0205 0208 0209 0210 0301 0405 0406 0430 0609 0915 0928 1011 1025 1224 1231",
    ".KS .KQ": "0208 0209 0301 0503 0505 0513 0719 0816 0914 0915 0916 1004 1011 1227 1231", ".T": "0211 0223 0322 0429 0503 0504 0505 0719 0811 0920 0923 1011 1103 1123 1231",
    ".SI": "0208 0310 0326 0517 0520 0809 1028", ".AX": "0326 0329 0614 1227 1228", ".L .IL": "0326 0329 0503 0531 0830 1227 1228", ".IR": "0326 0329 0503 1227 1228",
    ".PA .AS .BR .LS .MI .MC": "0326 0329", ".OL": "0325 0326 0329 0506 0517 1224", ".ST .CO": "0326 0329 0506", ".HE": "0326 0329 0506 0625 1206 1224 1231",
    ".SS .SZ": "0205 0208 0209 0210 0211 0212 0405 0503 0504 0505 0609 0915 1001 1004 1005 1006 1007", ".NZ": "0208 0326 0329 0426 0607 0625 1025 1227 1228",
    ".KL": "0122 0201 0208 0224 0310 0311 0517 0520 0607 0608 0816 0831 0916 1028", ".JK": "0105 0205 0308 0309 0310 0311 0312 0315 0325 0326 0506 0517 0518 0519 0520 0601 0817 1224", ".DE": "0326 0329 1224 1231", ".TO .V .NE .CN": "0215 0326 0524 0701 0802 0906 1011 1227 1228"}
EARLY_2027 = {".HK": ("0205 1224 1231", dt.time(12, 0)), ".AX": ("1224 1231", dt.time(14, 10)), ".L .IL": ("1224 1231", dt.time(12, 30)),
              ".IR": ("1224 1231", dt.time(12, 35)), ".PA .AS .BR": ("1224 1231", dt.time(14, 5)), ".MC": ("1224 1231", dt.time(14, 0)), ".LS": ("1224 1231", dt.time(13, 5)), ".TO .V .NE .CN": ("1224", dt.time(13, 0)), ".OL": ("0324", dt.time(13, 10))}
for _suffixes, _list, _at in [(k, v, None) for k, v in OFF_2027.items()] + [(k, v, at) for k, (v, at) in EARLY_2027.items()]:
    for _s in _suffixes.split():
        OFF.setdefault(_s, {}).update({dt.date(2027, int(x[:2]), int(x[2:])): _at for x in _list.split()})


def closed_days(symbol: str) -> set[dt.date]:
    """The weekdays abroad on which this share does not trade."""
    return {d for d, at in OFF.get(_suffix(symbol), {}).items() if at is None}


# The hour or so at noon in which these exchanges are shut. The day goes on (market_open), but the price on hand is the last one of the morning and nobody can trade at it.
LUNCH = {".HK": (dt.time(12), dt.time(13)), ".T": (dt.time(11, 30), dt.time(12, 30)), ".SS": (dt.time(11, 30), dt.time(13)), ".SZ": (dt.time(11, 30), dt.time(13))}


def _at_lunch(symbol: str) -> bool:
    ex, noon = _exchange(symbol), LUNCH.get(_suffix(symbol))
    return bool(ex and noon and noon[0] <= dt.datetime.now(ZoneInfo(ex[0])).time() < noon[1])


def _exchange(symbol: str) -> tuple[str, dt.time, dt.time] | None:
    if "-USD" in symbol or symbol.endswith("=F") or symbol.endswith("=X"):
        return None   # crypto, futures and FX: treated as always open
    for suffix, ex in EXCHANGES.items():
        if symbol.upper().endswith(suffix):
            return ex
    return ("America/New_York", dt.time(9, 30), dt.time(16, 0))   # US tickers, and any exchange not listed (tradable_now stops stale fills)


def market_open(symbol: str, now: dt.datetime | None = None) -> bool:
    ex = _exchange(symbol)
    if ex is None:
        return True
    from . import market
    n = (now or dt.datetime.now(dt.UTC)).astimezone(ZoneInfo(ex[0]))
    if n.weekday() > 4 or n.date() in closed_days(symbol) or ex[0] == "America/New_York" and n.date() in market._holidays(n.year):
        return False
    return ex[1] <= n.time() < (OFF.get(_suffix(symbol), {}).get(n.date()) or ex[2])


def _chart(symbol: str) -> dict[str, Any]:
    from . import market
    return market.chart(symbol, range="1d", interval="1m")


def fx_to_usd(symbol: str) -> float:
    """Multiplier from the symbol's quote currency to USD (pence and other minor units handled). Cached for an hour."""
    hit = _fx_cache.get(symbol)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    try:
        rate = _fx(symbol)
    except Exception:
        if not hit:
            raise
        return hit[1]                       # an hour-old rate is better than none
    if hit and not .5 < rate / hit[1] < 2:      # no currency does that: one answer took pence for pounds, and $500 in London became $50,000
        first, odd = _fx_odd.get(symbol, (0.0, rate))
        if not .9 < rate / odd < 1.1 or time.time() - first > 86400:
            _fx_odd[symbol] = first, _ = time.time(), rate
        if time.time() - first < FX_AGAIN:      # the same ten minutes later: then the old one was wrong
            raise LookupError(f"the currency of {symbol} changed from one hour to the next: {hit[1]:.4g} to {rate:.4g} dollars")
    _fx_odd.pop(symbol, None)
    _fx_cache[symbol] = (time.time(), rate)
    return rate


def _fx(symbol: str) -> float:
    from . import market
    cur = _chart(symbol)["meta"].get("currency")
    if not cur:                             # never "then dollars": a Korean price taken for dollars once made $10,000 into $700,000 in a test
        raise LookupError(f"no currency for {symbol}")
    minor = {"GBp": ("GBP", 0.01), "GBX": ("GBP", 0.01), "ZAc": ("ZAR", 0.01), "ILA": ("ILS", 0.01)}
    base, mult = minor.get(cur, (cur.upper(), 1.0))
    rate = 1.0 if base == "USD" else market.dollars_for(base, _chart)
    return rate * mult


def quote(symbol: str) -> float:
    """Latest price in USD."""
    hit = _px_cache.get(symbol)
    if hit and time.time() - hit[0] < 20:
        return hit[1]
    res = _chart(symbol)
    closes = [c for c in (res.get("indicators", {}).get("quote", [{}])[0].get("close") or []) if c]
    own = float(closes[-1] if closes else res["meta"]["regularMarketPrice"])
    px = own * fx_to_usd(symbol)
    if not px > 0:
        raise LookupError(f"no price for {symbol}")
    _px_cache[symbol], _own_px[symbol] = (time.time(), px), own
    _traded_at[symbol] = float(res["meta"].get("regularMarketTime") or 0)
    return px


def tradable_now(symbol: str) -> bool:
    """Inside exchange hours AND the security has traded in the last while. The second half catches public holidays, early closes,
    halts and the first moments after an open, when the latest price is still yesterday's."""
    if not market_open(symbol):
        return False
    if _exchange(symbol) is None:
        return True
    try:
        quote(symbol)
    except Exception:
        return False
    return symbol not in _traded_at or time.time() - _traded_at[symbol] < STALE_AFTER and not _at_lunch(symbol)


def price_is_older(symbol: str, than: dt.datetime | None) -> bool:
    """Was the price on hand made before that moment (naive UTC)? Yahoo shows Hong Kong 15 minutes late and other exchanges up to 20: an order given on news of 10:00 was filled at the price of 9:45, from before the news."""
    return bool(than and 0 < _traded_at.get(symbol, 0) < than.replace(tzinfo=dt.UTC).timestamp())


def session_start(symbol: str, now: dt.datetime | None = None) -> dt.datetime | None:
    """Today's opening time on the security's exchange, as naive UTC."""
    ex = _exchange(symbol)
    if ex is None:
        return None
    n = (now or dt.datetime.now(dt.UTC)).astimezone(ZoneInfo(ex[0]))
    return dt.datetime.combine(n.date(), ex[1], ZoneInfo(ex[0])).astimezone(dt.UTC).replace(tzinfo=None)


def next_start(symbol: str, now: dt.datetime | None = None) -> dt.datetime | None:
    """The next opening of the security's exchange, as naive UTC; None for what trades round the clock."""
    now = now or dt.datetime.now(dt.UTC)
    for k in range(20) if _exchange(symbol) else ():
        at = session_start(symbol, now + dt.timedelta(days=k)).replace(tzinfo=dt.UTC)
        if at > now and market_open(symbol, at):
            return at.replace(tzinfo=None)
    return None


def us_market_open(now: dt.datetime | None = None) -> bool:
    return market_open("SPY", now)


_banned: dict[str, dt.date] = {}                     # shares that may not be sold short at the bid, and the day for which that was found
_uptick: dict[str, list[float]] = {}                 # a short waiting for a higher price: first look, last look, price at the last look


def bid_ban(symbol: str) -> bool:
    """May this share not be sold short at the best bid today? In New York that holds when it has fallen 10% below the last close, for the rest of the day and all of the next (SEC rule 201),
    in Tokyo in the same way; in Hong Kong always (no short below the best offer). Half of the very wild shares that sell new shares open under it, and the paper account did not know."""
    where = _suffix(symbol)
    if where == ".HK":
        return True
    if where not in ("", ".T") or _exchange(symbol) is None:
        return False
    from . import ledger, market
    today = ledger.session_day(symbol, utcnow())
    if _banned.get(symbol) == today:
        return True
    try:
        rows = [(ledger.session_day(symbol, b["t"]), b["l"], b["c"]) for b in market.bars(symbol, "1mo")]
    except Exception:
        return False                    # nothing known: the order goes as before
    before = [r for r in rows if r[0] < today]
    fell = lambda low, close: bool(low and close and low <= .9 * close)
    try:                                # in the first minute today's row may still be missing: then the price itself shows the gap
        quote(symbol)
        rows.append((today, _own_px.get(symbol), None))
    except Exception:
        log.warning("no price of %s to see whether it may be sold short", symbol)
    if before and (any(fell(r[1], before[-1][2]) for r in rows if r[0] == today) or len(before) > 1 and fell(before[-1][1], before[-2][2])):
        _banned[symbol] = today
        return True
    return False


def short_may_fill(symbol: str) -> bool:
    """Under such a ban a short can only be offered above the bid: it is filled when somebody comes up to it. Here that is when the price is higher than at the last look, a minute or so ago."""
    if not bid_ban(symbol):
        _uptick.pop(symbol, None)
        return True
    now, px = time.time(), quote(symbol)
    px = _own_px.get(symbol, px)                    # a new exchange rate is no uptick
    seen = _uptick.get(symbol)
    if seen is None or now - seen[1] > 1800:        # looked at for the first time, or on another day: last night's price starts no uptick, but the order has waited since then (over a weekend too)
        _uptick[symbol] = [seen[0] if seen and now - seen[1] < 4 * 86400 else now, now, px]
        return False
    if px > seen[2]:
        return True
    _uptick[symbol] = [seen[0], now, px]
    return False


def waited_for_uptick(symbol: str) -> float | None:
    """Minutes a short had to wait for its price, once; None when it was free to go."""
    seen = _uptick.pop(symbol, None)
    return round((time.time() - seen[0]) / 60, 1) if seen else None


_slip_cache: dict[str, tuple[float, float]] = {}


def _spread(closes: list[float]) -> float:
    from .newshares import swing
    return min(max(SLIPPAGE, SLIP_OF_SWING * swing(closes, max(min(60, len(closes) - 1), 1)) / 100), SLIPPAGE_MAX)


def _slippage(symbol: str) -> float:
    """What a market order loses to the spread, as a fraction of the price: the same costs the rules were tested with."""
    if _exchange(symbol) is None:
        return SLIPPAGE
    hit = _slip_cache.get(symbol)
    if hit and time.time() - hit[0] < 6 * 3600:
        return hit[1]
    from . import market
    try:
        s = _spread([b["c"] for b in market.bars(symbol, "6mo")])
    except Exception:
        return .003
    _slip_cache[symbol] = (time.time(), s)
    return s


def _suffix(symbol: str) -> str:
    """".HK" of 0700.HK and nothing of a New York symbol: Deere is DE, and no share in Frankfurt."""
    return "." + symbol.upper().rpartition(".")[2] if "." in symbol else ""


def fee(symbol: str, qty: float, px: float) -> float:
    """What the broker and the exchange take for one order, in dollars, without the state's share (TAXES)."""
    n, value = abs(qty), abs(qty) * px
    if _exchange(symbol) is None:                      # coins
        return min(max(1.0, .005 * n), .01 * value)
    suffix = _suffix(symbol)
    if not suffix:                                     # New York: 0.35 cents a share, at least 35 cents, at most 1% of the value; 0.3 cents a share to the exchange
        return min(max(.35, .0035 * n), .01 * value) + .003 * n
    part, least = FEES.get(suffix, ELSEWHERE)
    return max(part * value, least)


def round_trip(symbol: str, notional: float, px: float) -> float:
    """What getting in and out again costs, as a part of the money in the trade: fees, taxes and the spread. A small trade pays the least amount twice, and that is often more than the idea can bring."""
    if not notional or not px:
        return 0.0
    return 2 * fee(symbol, notional / px, px) / abs(notional) + sum(TAXES.get(_suffix(symbol), (0, 0))) + 2 * _slippage(symbol)


def _terms(symbol: str) -> tuple[float, float] | None:
    """Price and spread for a fill now; None while the market is closed. Asked for before the database is written to: it stays locked for
    everybody else until the answer is there."""
    if not tradable_now(symbol):
        return None
    slip = _slippage(symbol)
    return quote(symbol), slip


def _last_known(db) -> dict[str, float]:
    state = json.loads(kv_get(db, "sim_splits", "{}"))
    return {p.symbol: (state.get(p.symbol) or {}).get("px") or p.avg_price for p in db.scalars(select(SimPosition))}


class SimBroker:
    name = "sim"

    def _cash(self, db) -> float:
        v = kv_get(db, "sim_cash")
        if not v:
            v = str(get_settings().sim_starting_cash)
            kv_set(db, "sim_cash", v)
        return float(v)

    def _equity(self, db) -> float:
        pos = db.scalars(select(SimPosition)).all()
        marks = self._marks(db)
        return self._cash(db) + sum(p.qty * marks(p.symbol) for p in pos)

    def _marks(self, db):
        """Prices to value holdings at. One that is not cleared of a split yet keeps the last price that was, and so does one without an answer
        from Yahoo: the account and the other holdings must not wait for it."""
        state = json.loads(kv_get(db, "sim_splits", "{}"))
        known = _last_known(db)
        _no_price.intersection_update(known)

        def mark(s: str) -> float:
            last = (state.get(s) or {}).get("px")
            try:
                px = quote(s)
            except Exception:
                _no_price.add(s)
                return known[s]
            _no_price.discard(s)
            return last if last and s in _unsure and not .7 < px / last < 1.43 else px
        return mark

    def account(self) -> dict[str, Any]:
        with session() as db:
            eq = self._equity(db)
            since = json.loads(kv_get(db, "sim_no_price", "{}"))
            held = {p.symbol for p in db.scalars(select(SimPosition))}
            now = {s: since.get(s) or utcnow().isoformat() for s in _no_price & held}
            if now != since:
                kv_set(db, "sim_no_price", json.dumps(now))
                for s in now.keys() - since.keys():
                    log.warning("no price for %s, which we hold: valued at the last known one", s)
            today = dt.datetime.now(NY).date().isoformat()
            if kv_get(db, "sim_last_equity_date") != today:   # yesterday's close = first reading of a new day
                kv_set(db, "sim_last_equity", kv_get(db, "sim_equity_now", str(eq)))
                kv_set(db, "sim_last_equity_date", today)
            kv_set(db, "sim_equity_now", str(eq))
            return {"equity": str(eq), "last_equity": kv_get(db, "sim_last_equity", str(eq)),
                    "cash": str(self._cash(db)), "broker": "sim"}

    def positions(self) -> list[dict[str, Any]]:
        out = []
        with session() as db:
            marks = self._marks(db)
            paid = json.loads(kv_get(db, "sim_borrow_paid", "{}"))          # borrowing fees less dividends, since it was bought
            for p in db.scalars(select(SimPosition)).all():
                px = marks(p.symbol)
                out.append({"symbol": p.symbol, "qty": str(p.qty), "avg_entry_price": str(p.avg_price),
                            "current_price": str(px), "market_value": str(p.qty * px),
                            "unrealized_pl": str((px - p.avg_price) * p.qty), "paid": -paid.get(p.symbol, 0.0)})
        return out

    def symbols(self) -> set[str]:
        """What is held, without asking for prices."""
        with session() as db:
            return set(db.scalars(select(SimPosition.symbol)))

    def clock(self, symbol: str | None = None) -> dict[str, Any]:
        return {"is_open": symbol not in _unsure and symbol not in _no_price and tradable_now(symbol or "SPY")}

    def last_price(self, symbol: str) -> float:
        return quote(symbol)

    def daily_bars(self, symbol: str, limit: int = 120) -> list[dict[str, Any]]:
        from . import market
        k = fx_to_usd(symbol)   # all bot maths runs in USD
        return [{"t": b["t"].isoformat(), "o": b["o"] * k, "h": b["h"] * k, "l": b["l"] * k, "c": b["c"] * k, "v": b["v"]}
                for b in market.bars(symbol, "1y")][-limit:]

    def _fill(self, db, o: SimOrder, px: float, slip: float) -> None:
        px = px * (1 + slip) if o.side == "buy" else px * (1 - slip)
        cost = fee(o.symbol, o.qty, px)
        cost += abs(o.qty) * px * TAXES.get(_suffix(o.symbol), (0, 0))[o.side != "buy"]
        signed = o.qty if o.side == "buy" else -o.qty
        pos = db.get(SimPosition, o.symbol)
        if pos is None:
            db.add(SimPosition(symbol=o.symbol, qty=signed, avg_price=px))
        else:
            new_qty = pos.qty + signed
            if pos.qty == 0 or (pos.qty > 0) == (signed > 0):          # adding to the same side
                pos.avg_price = (pos.avg_price * abs(pos.qty) + px * abs(signed)) / abs(new_qty)
            elif (new_qty > 0) != (pos.qty > 0) and new_qty != 0:       # flipped through zero
                pos.avg_price = px
            pos.qty = new_qty
            if abs(pos.qty) < 1e-9:
                db.delete(pos)
        kv_set(db, "sim_cash", str(self._cash(db) - signed * px - cost))
        o.status, o.filled_avg_price, o.commission, o.filled_at = "filled", px, cost, utcnow()

    def order_by_client_id(self, cid: str) -> dict[str, Any] | None:
        with session() as db:
            o = db.get(SimOrder, cid)
            if o is None:
                return None
            waiting = o.symbol if o.status == "new" and not is_halted(db) else None
        terms = _terms(waiting) if waiting else None
        with ACTING, session() as db:
            o = db.get(SimOrder, cid)
            if terms and o.status == "new":
                self._fill(db, o, *terms)
            return {"id": o.client_order_id, "status": o.status, "filled_avg_price": o.filled_avg_price, "commission": o.commission,
                    "symbol": o.symbol, "legs": []}

    def closing(self, symbol: str, since: dt.datetime | None) -> dict[str, Any] | None:
        """The last order that ended a holding of this share since then."""
        with session() as db:
            o = db.scalar(select(SimOrder).where(SimOrder.symbol == symbol, SimOrder.status == "filled", SimOrder.client_order_id.startswith(f"close-{symbol}-"),
                                                 SimOrder.filled_at >= (since or dt.datetime.min)).order_by(SimOrder.filled_at.desc()).limit(1))
            fees = json.loads(kv_get(db, "sim_borrow_closed", "{}"))
            return {"filled_avg_price": o.filled_avg_price, "commission": o.commission, "borrowing": fees.get(o.client_order_id, 0.0)} if o else None

    def submit_bracket(self, symbol: str, side: str, qty: float, stop: float | None, tp: float | None,
                       client_order_id: str) -> dict[str, Any]:
        """Market order. Stops and targets are managed by the bot (execution.manage_exits)."""
        terms = _terms(symbol.upper())
        with ACTING, session() as db:
            o = db.get(SimOrder, client_order_id)
            if o is None:
                o = SimOrder(client_order_id=client_order_id, symbol=symbol.upper(), side=side, qty=float(qty))
                db.add(o)
                db.flush()
                if terms:
                    self._fill(db, o, *terms)
            return {"id": o.client_order_id, "status": o.status, "filled_avg_price": o.filled_avg_price}

    def lost(self, days: int = 5) -> dict[str, float]:
        """Holdings without any price for days (taken over, delisted, renamed), with the last known price. Without this they stay for good."""
        with session() as db:
            gone = [s for s, since in json.loads(kv_get(db, "sim_no_price", "{}")).items()
                    if s in _no_price and utcnow() - dt.datetime.fromisoformat(since) > dt.timedelta(days=days)]
            marks = _last_known(db)
        # Yahoo may go on answering with the last price of a stock that was taken over; a halt by the authorities rarely lasts this long
        gone += [s for s in marks if s not in gone and 0 < _traded_at.get(s, 0) < time.time() - FROZEN_LONGER.get(_suffix(s), FROZEN_AFTER)]
        if gone:
            try:
                quote("SPY")
            except Exception:                   # Yahoo is away altogether: that says nothing about these stocks
                return {}
            if 0 < _traded_at.get("SPY", 0) < time.time() - 7 * 86400:      # the whole market looks frozen: it is our clock that is wrong
                return {}
        return {s: marks[s] for s in gone if s in marks}

    def close_position(self, symbol: str, at: float | None = None) -> Any:
        """At the market, or at the given price when there is no market any more."""
        terms = (at, 0.0) if at else (quote(symbol), _slippage(symbol))
        with ACTING, session() as db:
            pos = db.get(SimPosition, symbol)
            if pos is None:
                return None
            o = SimOrder(client_order_id=f"close-{symbol}-{time.time_ns()}", symbol=symbol,
                         side="sell" if pos.qty > 0 else "buy", qty=abs(pos.qty))
            db.add(o)
            db.flush()
            self._fill(db, o, *terms)
            paid = json.loads(kv_get(db, "sim_borrow_paid", "{}"))
            fee = paid.pop(symbol, 0.0)
            if fee:
                kv_set(db, "sim_borrow_paid", json.dumps(paid))
                kept = json.loads(kv_get(db, "sim_borrow_closed", "{}")) | {o.client_order_id: fee}          # for `closing`, should the program stop before the trade is booked
                kv_set(db, "sim_borrow_closed", json.dumps(dict(list(kept.items())[-50:])))
            return {"id": o.client_order_id, "status": o.status, "filled_avg_price": o.filled_avg_price, "commission": o.commission, "borrowing": fee}

    def adjust_splits(self) -> list[tuple[str, float]]:
        """A split changes the price without changing what a position is worth. Without this a 1-for-10 reverse split is a 900% loss on a short.
        Looked up for every holding at its first trade of the day, and again when the price has moved by more than 40% since the last pass. Until a
        holding is cleared it counts as closed (clock), so no stop can fire on it: at the open, and for up to 20 minutes after an unexplained jump."""
        with _splitting:                # the trading pass and /flatten at once would each apply the same split
            return self._adjust_splits()

    def _adjust_splits(self) -> list[tuple[str, float]]:
        global _unsure
        from . import market
        from .db import log_decision
        with session() as db:
            state = json.loads(kv_get(db, "sim_splits", "{}"))
            held = {p.symbol: p.avg_price for p in db.scalars(select(SimPosition)).all()}
            filled = {s: db.scalar(select(func.max(SimOrder.filled_at)).where(SimOrder.symbol == s)) for s in held if s not in state}
        done, new, unsure = [], {}, set()
        for s in held:
            old = state.get(s)
            try:
                px = quote(s) if tradable_now(s) else None      # until it trades today, the quote is still from before the split
            except Exception:                                   # one holding without a price must not keep the stops of all the others from being looked at
                px = None
            if px is None:
                unsure.add(s)
                if old:
                    new[s] = old
                continue
            ex, now = _exchange(s), time.time()
            tz = ZoneInfo(ex[0]) if ex else dt.UTC
            today = dt.datetime.now(tz).date().isoformat()
            if old is None:                                     # splits up to the day it was last filled are already in its price
                at = (filled[s] or utcnow()).replace(tzinfo=dt.UTC).astimezone(tz).date().isoformat()
                old = {"day": "", "px": held[s], "split": at}
            jumped = not .7 < px / old["px"] < 1.43
            if old["day"] == today and not jumped:
                new[s] = {"day": today, "px": px, "split": old["split"]}
                continue
            try:
                found = [(d.isoformat(), k) for d, k in market.splits(s) if old["split"] < d.isoformat() <= today]
            except Exception:
                found = None
            k, was = math.prod(x for _, x in found or []), old["px"]
            fits = .4 < px * k / was < 2.5 and (old["day"] == "" or .67 < k < 1.5 or abs(math.log(px * k / was)) < abs(math.log(px / was)))
            if found and fits:                                   # the price really did move that way
                with ACTING, session() as db:
                    if self._apply_split(db, s, k):
                        log_decision(db, "split", s, day=found[-1][0], new_per_old=k)
                    state[s] = new[s] = {"day": today, "px": px, "split": found[-1][0]}
                    kv_set(db, "sim_splits", json.dumps(state))  # in the same write as the position, so that it can never count twice
                done.append((s, k))
            elif jumped or found:                                # a jump without a split, or a split the price does not show: wait a little
                since = old.get("since") or now
                if dt.datetime.fromtimestamp(since, tz).date().isoformat() != today:      # that was another day's jump
                    since = now
                if now - since < (SPLIT_WAIT if found is not None and .2 < px / old["px"] < 5 else 6 * SPLIT_WAIT):   # longer when Yahoo does not answer at all, or for a price five times off: far more often an error than a trade
                    unsure.add(s)
                    new[s] = old | {"since": since}
                else:                                            # then the price is real
                    new[s] = {"day": today, "px": px, "split": today if found else old["split"]}
            else:                                                # nothing found, or no answer: ask again next time if there was no answer
                new[s] = {"day": old["day"] if found is None else today, "px": px, "split": old["split"]}
            if s not in unsure and not (found and fits) and old["day"] not in ("", today) and px < .9 * old["px"]:
                _fell[s] = old["px"]
        _unsure = unsure
        if new != state:
            with session() as db:
                kv_set(db, "sim_splits", json.dumps(new))
        for s, k in done:
            self._split_ledger(s, k)
        return done

    def _apply_split(self, db, symbol: str, k: float) -> bool:
        from .db import Proposal
        p = db.get(SimPosition, symbol)
        if p is None:
            return False
        p.qty, p.avg_price = p.qty * k, p.avg_price / k
        for r in db.scalars(select(Proposal).where(Proposal.symbol == symbol, Proposal.state.in_(["submitted", "filled"]))):
            r.qty *= k
            for f in ("entry_ref_price", "fill_price", "stop_price", "take_profit", "peak_price"):
                if getattr(r, f):
                    setattr(r, f, getattr(r, f) / k)
        return True

    def _split_ledger(self, symbol: str, k: float) -> None:
        from . import ledger
        try:
            for t in ledger.load("trades"):
                if t["ticker"] == symbol and t["status"] == "open" and t.get("managed_by") == "bot":
                    ledger.update("trades", {"id": t["id"]}, **{f: t[f] / k for f in ("entry", "stop", "target") if t.get(f)})
        except Exception:
            log.exception("could not adjust the ledger for the split in %s", symbol)

    def adjust_dividends(self) -> None:
        """On its first day without the dividend a share is worth less by just that, and nobody has lost or earned anything. Stop, target and best price go down with it, for longs and shorts,
        or a large dividend fires the stop of a holder and the target of a short seller. The entry price stays, for the money is booked by itself (book_dividends); `paid` tells manage_exits how much of it is gone.
        Looked up at the first look of the day and every quarter of an hour until noon: the list may lack it at the open. What the exits did to stop and best price until then is undone."""
        from . import market
        from .db import Proposal
        from .telegram import send_later
        with session() as db:
            rows = db.execute(select(Proposal, SimOrder.filled_at).outerjoin(SimOrder, SimOrder.client_order_id == Proposal.client_order_id)
                              .where(Proposal.state == "filled", Proposal.role == "main", Proposal.fill_price > 0)).all()
            state = json.loads(kv_get(db, "sim_ex_days", "{}"))
        new = {k: dict(v) for p, _ in rows if (v := state.get(k := str(p.id)))}
        for s in _fell.keys() - {p.symbol for p, _ in rows}:
            del _fell[s]
        listed, asked, cuts, odd, silent = {}, {}, {}, {}, set()
        for p, at in rows:
            s, ex = p.symbol, _exchange(p.symbol)
            if ex is None or s in _unsure:                       # no exit is looked at either
                continue
            try:                                                 # not `clock`: it still counts a share as without a price that had none a minute ago, and manage_exits would look at its stop all the same
                if not tradable_now(s):
                    raise LookupError(f"{s} does not trade")
                px = quote(s)
            except Exception:
                _unsure.add(s)                                   # until the next pass: the price may be back in a second, and the dividend not looked up
                continue
            now = dt.datetime.now(ZoneInfo(ex[0]))
            today = now.date().isoformat()
            x = new.get(str(p.id)) or {"until": (at or p.filled_at or utcnow()).replace(tzinfo=dt.UTC).astimezone(now.tzinfo).date().isoformat(), "paid": 0.0}      # bought on that day, it was bought without the dividend
            if x.get("day") != today:                            # as parts of the entry price, so that a split changes nothing in them
                x = x | {"day": today, "stop": p.stop_price and p.stop_price / p.fill_price, "peak": (p.peak_price or p.fill_price) / p.fill_price}
            new[str(p.id)] = x
            if s not in listed:
                last = _div_asked.get(s)
                fresh = last is None or last.date() != now.date()
                listed[s] = []
                if fresh or last.hour < 12 and now - last >= dt.timedelta(minutes=15):
                    try:
                        listed[s] = [(d.isoformat(), a, a * fx_to_usd(s)) for d, a in market.dividends(s) if d <= now.date()]
                        asked[s] = now
                    except Exception as e:
                        log.info("no dividends looked up for the stop of %s: %s", s, type(e).__name__)
                        if utcnow() - (session_start(s) or dt.datetime.min) >= dt.timedelta(seconds=SPLIT_WAIT):
                            asked[s] = now                       # nobody waits for it any more: again in a quarter of an hour, not every minute
                        elif fresh:
                            silent.add(s)
            if s in silent and px <= (p.stop_price or p.fill_price) and not (p.hold_until and utcnow() >= p.hold_until):
                _unsure.add(s)                                   # it may be one: the exits wait a little, as for a split. Not a short above its stop: no dividend lifts a price. A trade that is due leaves with the bell all the same
                continue
            due = [r for r in listed[s] if r[0] > x["until"]]
            if due:
                x["until"] = due[-1][0]
                if sum(r[2] for r in due) < px / 2:
                    cuts[p.id] = due
                else:                                            # pence taken for pounds would push the stop below zero, and nothing would ever sell the share
                    odd[p.id] = f"a dividend of {sum(r[1] for r in due):g} is listed, half of the price or more: stop and target were left as they are"
            if (was := _fell.get(s)) and s not in silent and p.id not in odd and px + sum(r[2] for r in due) < .9 * was:
                odd[p.id] = (f"{1 - px / was:.0%} lower than at the last look before, and no dividend or split is listed so far that explains it. If the company handed out shares of a daughter, or rights, "
                             "the loss (for a short: the gain) is not real and has to be put right by hand")
        if new != state or odd:
            self._lower(new, cuts, odd)
        _div_asked.update(asked)                                 # only now: a write that failed is tried again on the next pass
        for s in listed.keys() - _unsure - silent:
            _fell.pop(s, None)
        for s, why in {p.symbol: odd[p.id] for p, _ in rows if p.id in odd}.items():
            send_later(f"LOOK AT {s}: {why}. The stop works on as usual.", topic="Alerts")

    def _lower(self, new: dict[str, Any], cuts: dict[int, list[tuple[str, float, float]]], odd: dict[int, str]) -> None:
        from .db import Proposal, log_decision
        with ACTING, session() as db:
            for pid, due in cuts.items():
                r, x, less = db.get(Proposal, pid), new[str(pid)], sum(d[2] for d in due)
                if r.state != "filled":                          # /flatten was faster
                    continue
                best = max if r.side == "buy" else min
                peak, since = x["peak"] * r.fill_price, r.peak_price or r.fill_price
                old = {"stop": r.stop_price, "target": r.take_profit, "best": r.peak_price}
                r.take_profit = r.take_profit and r.take_profit - less
                x["paid"] += less / r.fill_price
                if r.side != "buy" and due[-1][0] < x["day"]:    # heard of a day or more too late: stop and best price followed the lower price already, and lowered once more the stop would lie on the price
                    log_decision(db, "dividend", pid, day=due[-1][0], per_share=sum(d[1] for d in due), usd=less, before=old, after=old | {"target": r.take_profit})
                    continue
                r.stop_price = x["stop"] and x["stop"] * r.fill_price - less
                r.peak_price = peak - less if abs(since - peak) < 1e-9 * peak else best(peak - less, since)      # a best price of today was paid without the dividend
                x |= {"stop": r.stop_price and r.stop_price / r.fill_price, "peak": (peak - less) / r.fill_price}
                log_decision(db, "dividend", pid, day=due[-1][0], per_share=sum(d[1] for d in due), usd=less, before=old, after={"stop": r.stop_price, "target": r.take_profit, "best": r.peak_price})
            for pid, why in odd.items():
                r = db.get(Proposal, pid)
                r.note = why
                log_decision(db, "odd_price", pid, symbol=r.symbol, why=why)
            kv_set(db, "sim_ex_days", json.dumps(new))           # in the same write as the stops, so that no day can count twice

    def charge_borrowing(self) -> float:
        """Once a day, the fee for borrowed shares as Interactive Brokers lists it. Without a list: 3% a year, 50% for stocks that swing
        6% or more a day (those are scarce)."""
        from . import borrow, market
        from .newshares import swing
        today = dt.datetime.now(NY).date()
        with session() as db:
            last = kv_get(db, "sim_borrow_date")
            if last == today.isoformat():
                return 0.0
            held = db.scalars(select(SimPosition)).all()
            shorts = [(p.symbol, -p.qty) for p in held if p.qty < 0]
            known_px = _last_known(db)
        fees = {}
        for s, q in shorts if last else []:
            known = borrow.look(s)
            try:
                rate = known[0] / 100 if known and (known[0] or known[1]) else .5 if swing([x["c"] for x in market.bars(s, "6mo")]) >= 6 else .03
            except Exception:
                rate = .5
            try:
                px = quote(s)
            except Exception:
                px = known_px[s]            # one without a price must not spare the others the fee
            fees[s] = q * px * rate / 365 * min(7, (today - dt.date.fromisoformat(last)).days)
        with ACTING, session() as db:
            kv_set(db, "sim_borrow_date", today.isoformat())
            if fees:
                kv_set(db, "sim_cash", str(self._cash(db) - sum(fees.values())))
                paid = json.loads(kv_get(db, "sim_borrow_paid", "{}"))         # per stock, so that each trade can be charged for it when it closes
                kv_set(db, "sim_borrow_paid", json.dumps({s: v for s, v in paid.items() if s in {p.symbol for p in held}} | {s: paid.get(s, 0.0) + v for s, v in fees.items()}))
        return sum(fees.values())

    def book_dividends(self) -> float:
        """Once a day after noon: a holder gets the dividend, a short seller pays it. Without this every dividend is a gift to the shorts."""
        from . import market
        from .db import Proposal
        now = dt.datetime.now(NY)
        today = now.date().isoformat()
        with session() as db:
            if now.hour < 12 or kv_get(db, "sim_dividend_date") == today:
                return 0.0
            done = json.loads(kv_get(db, "sim_dividends", "{}"))
            held = {p.symbol: p.qty for p in db.scalars(select(SimPosition))}
            fills = db.execute(select(SimOrder.symbol, SimOrder.filled_at, SimOrder.side, SimOrder.qty).where(SimOrder.filled_at >= utcnow() - dt.timedelta(days=12))).all()
            oldest = max((now.date() - dt.timedelta(days=10)).isoformat(), kv_get(db, "sim_reset_day"))
        new, since = {}, {}
        for s in held.keys() | {f.symbol for f in fills}:           # also what was sold this morning: it was held when it was cut off the price
            ex = _exchange(s)
            try:
                for day, amount in market.dividends(s):
                    if max(done.get(s, ""), oldest) < day.isoformat() <= today:
                        morning = dt.datetime.combine(day, dt.time(0), ZoneInfo(ex[0]) if ex else dt.UTC).astimezone(dt.UTC).replace(tzinfo=None)
                        had = held.get(s, 0.0) - sum(f.qty if f.side == "buy" else -f.qty for f in fills if f.symbol == s and f.filled_at >= morning)
                        if abs(had) > 1e-6:
                            since[s] = morning
                            kept = .9 if had > 0 and s.endswith(".HK") else 1       # companies from mainland China keep back 10% for the state; most large payers are such, so all are taken for one
                            new[s] = (day.isoformat(), new.get(s, ("", 0.0))[1] + had * amount * kept * fx_to_usd(s))
            except Exception as e:
                log.info("no dividends looked up for %s: %s", s, type(e).__name__)
        with ACTING, session() as db:
            kv_set(db, "sim_dividend_date", today)
            kv_set(db, "sim_dividends", json.dumps({s: d for s, d in done.items() if d > oldest} | {s: d for s, (d, _) in new.items()}))
            if new:
                kv_set(db, "sim_cash", str(self._cash(db) + sum(x for _, x in new.values())))
                paid = json.loads(kv_get(db, "sim_borrow_paid", "{}"))          # counted in the trade's profit when it closes, like the borrowing fee
                for s, (_, x) in new.items():
                    gone = db.scalars(select(Proposal).where(Proposal.symbol == s, Proposal.role == "main", Proposal.state == "closed", Proposal.filled_at < since[s],
                                                             Proposal.closed_at >= since[s]).order_by(Proposal.id.desc())).first()
                    if gone:            # closed since that morning
                        gone.pnl_usd = (gone.pnl_usd or 0.0) + x
                    elif s in held:
                        paid[s] = paid.get(s, 0.0) - x
                kv_set(db, "sim_borrow_paid", json.dumps(paid))
                log.info("dividends booked: %s", {s: round(x, 2) for s, (_, x) in new.items()})
        return sum(x for _, x in new.values())

    def reset(self, cash: float | None = None) -> None:
        from .db import Proposal
        with ACTING, session() as db:
            traded = db.scalars(select(Proposal.id).where(Proposal.state == "filled", Proposal.role == "main")).all()
            for o in db.scalars(select(SimOrder).where(SimOrder.status == "new")):
                o.status = "canceled"
            for p in db.scalars(select(SimPosition)).all():
                db.delete(p)
            kv_set(db, "sim_cash", str(cash if cash is not None else get_settings().sim_starting_cash))
            kv_set(db, "sim_reset_day", dt.datetime.now(NY).date().isoformat())
            kv_set(db, "sim_reset_at", utcnow().isoformat())
            for r in db.scalars(select(Proposal).where(Proposal.state.in_(["proposed", "approved", "submitted", "filled"]))):
                r.state, r.closed_at, r.exit_reason = "closed" if r.state == "filled" else "canceled", utcnow(), "account reset"
            for k in ("sim_last_equity_date", "sim_equity_now", "sim_last_equity", "sim_splits", "sim_borrow_paid", "sim_no_price"):     # or the day would show the difference as a loss
                db.execute(delete(KV).where(KV.key == k))
        from . import ledger, recorder
        for pid in traded:                      # or they stay open in the ledger for good
            recorder.on_close(pid)
        ledger.save("equity", [{"day": ledger._today(), "equity": cash if cash is not None else get_settings().sim_starting_cash}])       # the curve starts anew
