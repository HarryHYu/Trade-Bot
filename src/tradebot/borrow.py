"""Can a share be borrowed, and at what fee? Interactive Brokers publishes its lists of shares available to short for anyone to read, one per country.
Without this a simulated short is a guess: the stocks that fall hardest are often the ones nobody can borrow. For Hong Kong the exchange also says which
shares may be sold short at all."""
from __future__ import annotations

import ftplib
import io
import logging
import threading
import time
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)
HOST, FILE = "ftp2.interactivebrokers.com", "usa.txt"
NO_SHORTS = ("TW", "TWO", "KS", "KQ", "NS", "BO")     # Taiwan, Korea, India: Interactive Brokers' page on shares to borrow offers none there (December 2026),
#                                 and Taiwan allows no short sale below the last close since 23 November 2026, with the daily quota of borrowed shares used up
# Other countries whose symbols are plain enough to be sure that a missing one is really missing: Yahoo's ending -> file, and a share that must be in it.
# If that one is not there, the file is not what we take it for and nothing is concluded from it.
ABROAD = {"HK": ("hongkong.txt", ("700",)), "T": ("japan.txt", ("7203",)), "AX": ("australia.txt", ("BHP", "CBA", "CSL", "WBC", "NAB", "RIO", "WES"))}     # one of these must be on it: written as we expect
ELIGIBLE = "https://www.hkex.com.hk/eng/services/trading/securities/securitieslists/ListOfSecurities.xlsx"
_cache: dict[str, Any] = {"at": 0.0, "tried": 0.0, "rows": {}}
_abroad: dict[str, dict[str, Any]] = {}
_hk: dict[str, Any] = {"at": 0.0, "tried": 0.0, "codes": {}}
_loading: dict[str, tuple[threading.Thread, float]] = {}
_door = threading.Lock()
WAIT, LONGEST = 20.0, 120.0


def _download(file: str = FILE) -> str:
    buf, start = io.BytesIO(), time.monotonic()

    def take(part: bytes) -> None:
        if time.monotonic() - start > LONGEST:
            raise TimeoutError("the list comes in drops")
        buf.write(part)
    with ftplib.FTP(HOST, timeout=30) as f:
        f.login("shortstock", "")            # the public login IBKR documents for this file
        f.retrbinary(f"RETR {file}", take)
    return buf.getvalue().decode("latin1")


def _renew(what: str, kept: dict[str, Any], max_age: float, load: Callable[[], None]) -> None:
    """Fetch a list that is too old, beside the caller: the pass that watches the stops asks here too, and all who ask wait 20 seconds in all. Whoever asks while it is being fetched waits as well,
    or a short would go through for want of a list. A list that did not come is asked for again after ten minutes."""
    with _door:
        t, begun = _loading.get(what, (None, 0.0))
        if t is None or not t.is_alive() or time.monotonic() - begun > 600:       # one that hangs for good is given up
            now = time.time()
            if now - kept["at"] <= max_age or now - kept["tried"] <= 600:
                return
            kept["tried"] = now
            t, begun = threading.Thread(target=load, name=f"list-{what}", daemon=True), time.monotonic()
            t.start()
            _loading[what] = t, begun
    t.join(max(0.0, begun + WAIT - time.monotonic()))


def _coming(symbol: str) -> bool:
    """Is the list this share would be on being fetched right now?"""
    name, _, market = symbol.upper().rpartition(".")
    jobs = [_loading[k] for k in ((market, "HK shares") if market == "HK" else (market if name else "US",)) if k in _loading]
    return any(t.is_alive() and time.monotonic() - begun < LONGEST for t, begun in jobs)


def parse(text: str) -> dict[str, tuple[float, int]]:
    """{symbol: (yearly fee in percent, shares available)}. Columns are found by name: the file has gained columns before."""
    head, out = [], {}
    for line in text.splitlines():
        c = line.rstrip("|").split("|")
        if line.startswith("#SYM"):
            head = [x.strip("# ").upper() for x in c]
        elif head and not line.startswith("#") and len(c) >= len(head):
            r = dict(zip(head, c))
            try:
                out[r["SYM"].strip().replace(" ", "-")] = (float(r["FEERATE"]), int(r["AVAILABLE"].lstrip(">").replace(",", "")))
            except (KeyError, ValueError):
                continue
    return out


def table(max_age: float = 3600) -> dict[str, tuple[float, int]]:
    """The list, at most an hour old; empty when it cannot be read (tried again after ten minutes)."""
    def load() -> None:
        try:
            text = _download()
            rows = parse(text)
            if len(rows) > 1000 and ("#EOF" in text or "#BOF" not in text):      # a cut-off file would make every stock that is missing look unborrowable
                _cache.update(at=time.time(), rows=rows)
            else:
                log.warning("borrow list breaks off after %s rows", len(rows))
        except Exception as e:
            log.warning("borrow list unavailable: %s", type(e).__name__)
    _renew("US", _cache, max_age, load)
    return _cache["rows"] if time.time() - _cache["at"] < 86400 else {}


def abroad(market: str, max_age: float = 3600) -> dict[str, tuple[float, int]]:
    """The same list for Hong Kong, Japan or Australia. Kept and asked again like the American one."""
    file, sure = ABROAD[market]
    c = _abroad.setdefault(market, {"at": 0.0, "tried": 0.0, "rows": {}})

    def load() -> None:
        try:
            text = _download(file)
            rows = parse(text)
            there = [x for x in sure if x in rows]
            if there and "#EOF" in text:
                c.update(at=time.time(), rows=rows, why="")
            else:
                c["why"] = f"{len(rows)} rows, {'whole' if '#EOF' in text else 'cut off'}, {'/'.join(sure)} {'there' if there else 'missing'}"
                log.warning("borrow list %s breaks off or is written differently: %s rows, %s", file, len(rows), "looked for " + "/".join(sure))
        except Exception as e:
            c["why"] = type(e).__name__
            log.warning("borrow list %s unavailable: %s", file, type(e).__name__)
    _renew(market, c, max_age, load)
    return c["rows"] if time.time() - c["at"] < 86400 else {}


def state_abroad() -> dict[str, int | str]:
    """For the status report: how many shares each list has, or why there is none (our own words, no text from outside)."""
    return {m: len(abroad(m)) or _abroad[m].get("why") or "not loaded yet" for m in ABROAD}


def allowed_hk(symbol: str) -> bool | None:
    """Does the Hong Kong exchange let this share be sold short (its list of all securities, put out every day)? None when the list cannot be read."""
    from . import pulse, sheets

    def load() -> None:
        try:
            rows = sheets.rows(pulse._get(ELIGIBLE).content)
            head = next(i for i, r in enumerate(rows) if "Stock Code" in r and "Shortsell Eligible" in r)
            code, yes = rows[head].index("Stock Code"), rows[head].index("Shortsell Eligible")
            codes = {r[code].zfill(5): r[yes].strip().upper() == "Y" for r in rows[head + 1:] if len(r) > yes and r[code].strip().isdigit()}
            many = rows[head].index("Board Lot") if "Board Lot" in rows[head] else None
            lots = {r[code].zfill(5): int(r[many].replace(",", "")) for r in rows[head + 1:]
                    if many is not None and len(r) > max(code, many) and r[code].strip().isdigit() and r[many].replace(",", "").strip().isdigit()}
            if codes.get("00700") and len(codes) > 2000:
                _hk.update(at=time.time(), codes=codes, lots=lots)
            else:
                log.warning("Hong Kong's list of securities is written differently: %s rows", len(codes))
        except Exception as e:
            log.warning("Hong Kong's list of securities unavailable: %s", type(e).__name__)
    _renew("HK shares", _hk, 43200, load)
    codes = _hk["codes"] if time.time() - _hk["at"] < 5 * 86400 else {}
    return codes.get(symbol.upper().removesuffix(".HK").zfill(5), False) if codes else None


LOTS = {"T": 100, "SS": 100, "SZ": 100, "SI": 100, "KL": 100, "JK": 100, "BK": 100}      # an ordinary order there is a multiple of this many shares; in Hong Kong each company sets its own


def paper_only(symbol: str, qty: float, px: float) -> str:
    """The paper account trades parts of a lot, a real one cannot: says so, or nothing. One lot of Z.AI cost $11,400 on 28 December 2026, more than the whole account."""
    name, _, market = symbol.upper().rpartition(".")
    if market == "HK" and name:
        lot = (_hk.get("lots") or {}).get(name.zfill(5), 0) if allowed_hk(symbol) is not None else 0
    else:
        lot = LOTS.get(market, 0) if name else 0
    return f"only on paper: the smallest order there is {lot:,} shares, ${lot * px:,.0f}" if abs(qty) < lot else ""


def look(symbol: str) -> tuple[float, int] | None:
    """(yearly fee in percent, shares available); (0, 0) when the list does not have the stock; None when nothing is known. Crypto, futures and
    currencies are not shares: nothing is borrowed for them."""
    name, _, market = symbol.upper().rpartition(".")
    if name and market in ABROAD:
        if t := abroad(market):
            return t.get(name.lstrip("0") if market == "HK" else name, (0.0, 0))
        return (0.0, 0) if market == "HK" and allowed_hk(symbol) is False else None
    t = table() if "." not in symbol and "-USD" not in symbol and "=" not in symbol else {}
    return t.get(symbol.upper().replace(".", "-"), (0.0, 0)) if t else None


def problem(symbol: str, max_fee_pct: float) -> str:
    """Why a rule that needs a cheap enough borrow should not trade this stock; empty when it may."""
    b = look(symbol)
    if b is None:
        return "no list of shares to borrow"
    return f"only {b[1]:,} shares to borrow" if b[1] < 100 else f"borrowing costs {b[0]:.0f}% a year" if b[0] > max_fee_pct else ""


def refusal(symbol: str, qty: float) -> str | None:
    """Why this short cannot be done, or None. Without a list the short goes ahead, with an assumed fee."""
    if symbol.upper().rpartition(".")[2] in NO_SHORTS and "." in symbol:
        return "cannot be sold short: we know of no way to borrow shares in that country"
    b = look(symbol)
    if b is None and _coming(symbol):
        raise TimeoutError(f"the list of shares to borrow for {symbol} is still coming")       # the order is looked at again on the next pass, a minute later
    if b is None or b[1] >= max(qty, 100):
        return None
    if symbol.upper().endswith(".HK") and not abroad("HK"):
        return "cannot be sold short: not on the Hong Kong exchange's list of shares that may be"
    return f"cannot be borrowed: {b[1]:,} shares available at Interactive Brokers"
