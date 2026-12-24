"""Can a share be borrowed, and at what fee? Interactive Brokers publishes its list of US shares available to short for anyone to read.
Without this a simulated short is a guess: the stocks that fall hardest are often the ones nobody can borrow."""
from __future__ import annotations

import ftplib
import io
import logging
import time
from typing import Any

log = logging.getLogger(__name__)
HOST, FILE = "ftp2.interactivebrokers.com", "usa.txt"
NO_SHORTS = ("TW", "TWO", "KS", "KQ", "NS", "BO")     # Taiwan, Korea, India: Interactive Brokers' page on shares to borrow offers none there (December 2026),
#                                 and Taiwan allows no short sale below the last close since 23 November 2026, with the daily quota of borrowed shares used up
_cache: dict[str, Any] = {"at": 0.0, "tried": 0.0, "rows": {}}


def _download() -> str:
    buf = io.BytesIO()
    with ftplib.FTP(HOST, timeout=30) as f:
        f.login("shortstock", "")            # the public login IBKR documents for this file
        f.retrbinary(f"RETR {FILE}", buf.write)
    return buf.getvalue().decode("latin1")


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
    now = time.time()
    if now - _cache["at"] > max_age and now - _cache["tried"] > 600:
        _cache["tried"] = now
        try:
            text = _download()
            rows = parse(text)
            if len(rows) > 1000 and ("#EOF" in text or "#BOF" not in text):      # a cut-off file would make every stock that is missing look unborrowable
                _cache.update(at=now, rows=rows)
            else:
                log.warning("borrow list breaks off after %s rows", len(rows))
        except Exception as e:
            log.warning("borrow list unavailable: %s", type(e).__name__)
    return _cache["rows"] if now - _cache["at"] < 86400 else {}


def look(symbol: str) -> tuple[float, int] | None:
    """(yearly fee in percent, shares available); (0, 0) when the list does not have the stock; None when nothing is known. Crypto, futures and
    currencies are not shares: nothing is borrowed for them."""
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
    if b is None or b[1] >= max(qty, 100):
        return None
    return f"cannot be borrowed: {b[1]:,} shares available at Interactive Brokers"
