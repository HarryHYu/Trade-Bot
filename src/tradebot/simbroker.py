"""Built-in paper broker. No account needed: fills at live market prices (Yahoo) with slippage and
IBKR-style commission, tracks cash and positions in the database, supports longs and shorts.
Same interface as broker.Alpaca, so the rest of the bot does not care which one is active."""
from __future__ import annotations

import datetime as dt
import time
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import Float, String, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from .config import get_settings
from .db import Base, KV, kv_get, kv_set, select, session, utcnow

SLIPPAGE = 0.0005          # 5 bps against you on every fill
COMMISSION_PER_SHARE = 0.005
COMMISSION_MIN = 1.0
NY = ZoneInfo("America/New_York")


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
_traded_at: dict[str, float] = {}      # when each quoted security last traded, as Yahoo reports it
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
    n = (now or dt.datetime.now(dt.UTC)).astimezone(ZoneInfo(ex[0]))
    return n.weekday() < 5 and ex[1] <= n.time() < ex[2]


def _chart(symbol: str) -> dict[str, Any]:
    r = httpx.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
                  params={"range": "1d", "interval": "1m"}, headers={"User-Agent": "Mozilla/5.0"}, timeout=15).json()
    return r["chart"]["result"][0]


def fx_to_usd(symbol: str) -> float:
    """Multiplier from the symbol's quote currency to USD (pence and other minor units handled). Cached for an hour."""
    hit = _fx_cache.get(symbol)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    cur = (_chart(symbol)["meta"].get("currency") or "USD")
    minor = {"GBp": ("GBP", 0.01), "GBX": ("GBP", 0.01), "ZAc": ("ZAR", 0.01), "ILA": ("ILS", 0.01)}
    base, mult = minor.get(cur, (cur.upper(), 1.0))
    rate = 1.0 if base == "USD" else float(_chart(f"{base}USD=X")["meta"]["regularMarketPrice"])
    _fx_cache[symbol] = (time.time(), rate * mult)
    return rate * mult


def quote(symbol: str) -> float:
    """Latest price in USD."""
    hit = _px_cache.get(symbol)
    if hit and time.time() - hit[0] < 20:
        return hit[1]
    res = _chart(symbol)
    closes = [c for c in (res.get("indicators", {}).get("quote", [{}])[0].get("close") or []) if c]
    px = float(closes[-1] if closes else res["meta"]["regularMarketPrice"]) * fx_to_usd(symbol)
    _px_cache[symbol] = (time.time(), px)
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
    return symbol not in _traded_at or time.time() - _traded_at[symbol] < STALE_AFTER


def session_start(symbol: str, now: dt.datetime | None = None) -> dt.datetime | None:
    """Today's opening time on the security's exchange, as naive UTC."""
    ex = _exchange(symbol)
    if ex is None:
        return None
    n = (now or dt.datetime.now(dt.UTC)).astimezone(ZoneInfo(ex[0]))
    return dt.datetime.combine(n.date(), ex[1], ZoneInfo(ex[0])).astimezone(dt.UTC).replace(tzinfo=None)


def us_market_open(now: dt.datetime | None = None) -> bool:
    return market_open("SPY", now)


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
        return self._cash(db) + sum(p.qty * quote(p.symbol) for p in pos)

    def account(self) -> dict[str, Any]:
        with session() as db:
            eq = self._equity(db)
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
            for p in db.scalars(select(SimPosition)).all():
                px = quote(p.symbol)
                out.append({"symbol": p.symbol, "qty": str(p.qty), "avg_entry_price": str(p.avg_price),
                            "current_price": str(px), "market_value": str(p.qty * px),
                            "unrealized_pl": str((px - p.avg_price) * p.qty)})
        return out

    def clock(self, symbol: str | None = None) -> dict[str, Any]:
        return {"is_open": tradable_now(symbol or "SPY")}

    def last_price(self, symbol: str) -> float:
        return quote(symbol)

    def daily_bars(self, symbol: str, limit: int = 120) -> list[dict[str, Any]]:
        from . import market
        k = fx_to_usd(symbol)   # all bot maths runs in USD
        return [{"t": b["t"].isoformat(), "o": b["o"] * k, "h": b["h"] * k, "l": b["l"] * k, "c": b["c"] * k, "v": b["v"]}
                for b in market.bars(symbol, "1y")][-limit:]

    def _fill(self, db, o: SimOrder) -> None:
        px = quote(o.symbol)
        px = px * (1 + SLIPPAGE) if o.side == "buy" else px * (1 - SLIPPAGE)
        fee = min(max(COMMISSION_MIN, COMMISSION_PER_SHARE * abs(o.qty)), 0.01 * abs(o.qty) * px)  # IBKR-style: $1 minimum, 1% maximum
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
        kv_set(db, "sim_cash", str(self._cash(db) - signed * px - fee))
        o.status, o.filled_avg_price, o.commission, o.filled_at = "filled", px, fee, utcnow()

    def order_by_client_id(self, cid: str) -> dict[str, Any] | None:
        with session() as db:
            o = db.get(SimOrder, cid)
            if o is None:
                return None
            if o.status == "new" and tradable_now(o.symbol):
                self._fill(db, o)
            return {"id": o.client_order_id, "status": o.status, "filled_avg_price": o.filled_avg_price,
                    "symbol": o.symbol, "legs": []}

    def submit_bracket(self, symbol: str, side: str, qty: float, stop: float | None, tp: float | None,
                       client_order_id: str) -> dict[str, Any]:
        """Market order. Stops and targets are managed by the bot (execution.manage_exits)."""
        with session() as db:
            o = db.get(SimOrder, client_order_id)
            if o is None:
                o = SimOrder(client_order_id=client_order_id, symbol=symbol.upper(), side=side, qty=float(qty))
                db.add(o)
                db.flush()
                if tradable_now(o.symbol):
                    self._fill(db, o)
            return {"id": o.client_order_id, "status": o.status, "filled_avg_price": o.filled_avg_price}

    def close_position(self, symbol: str) -> Any:
        with session() as db:
            pos = db.get(SimPosition, symbol)
            if pos is None:
                return None
            o = SimOrder(client_order_id=f"close-{symbol}-{time.time_ns()}", symbol=symbol,
                         side="sell" if pos.qty > 0 else "buy", qty=abs(pos.qty))
            db.add(o)
            db.flush()
            self._fill(db, o)
            return {"id": o.client_order_id, "status": o.status}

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
            shorts = [(p.symbol, -p.qty) for p in db.scalars(select(SimPosition)).all() if p.qty < 0]
        fee = 0.0
        for s, q in shorts if last else []:
            known = borrow.look(s)
            try:
                rate = known[0] / 100 if known and known[1] else .5 if swing([x["c"] for x in market.bars(s, "6mo")]) >= 6 else .03
            except Exception:
                rate = .5
            fee += q * quote(s) * rate / 365 * min(7, (today - dt.date.fromisoformat(last)).days)
        with session() as db:
            kv_set(db, "sim_borrow_date", today.isoformat())
            if fee:
                kv_set(db, "sim_cash", str(self._cash(db) - fee))
        return fee

    def close_all(self) -> Any:
        with session() as db:
            syms = [p.symbol for p in db.scalars(select(SimPosition)).all()]
        return [self.close_position(s) for s in syms]

    def reset(self, cash: float | None = None) -> None:
        with session() as db:
            for p in db.scalars(select(SimPosition)).all():
                db.delete(p)
            kv_set(db, "sim_cash", str(cash if cash is not None else get_settings().sim_starting_cash))
            kv_set(db, "sim_last_equity_date", "")
