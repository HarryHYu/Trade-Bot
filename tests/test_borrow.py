import pytest

from tradebot import borrow

FILE = """#BOF|2026.12.23|18:45:03
#SYM|CUR|NAME|CON|ISIN|REBATERATE|FEERATE|AVAILABLE|FIGI|
A|USD|AGILENT|1|XX|3.4|0.25|>10000000|BBG1|
BRK B|USD|BERKSHIRE|2|XX|3.4|0.30|900000|BBG2|
WILD|USD|WILD INC|3|XX|-180.1|184.5|2500|BBG3|
GONE|USD|GONE INC|4|XX|-300|320|0|BBG4|
BAD|USD|BAD|5|XX|NA|NA|NA|BBG5|
#EOF|5
"""


@pytest.fixture
def listed(monkeypatch):
    rows = borrow.parse(FILE)
    monkeypatch.setattr(borrow, "table", lambda: rows)
    return rows


def test_the_public_list_is_read_by_column_name():
    r = borrow.parse(FILE)
    assert r == {"A": (.25, 10_000_000), "BRK-B": (.30, 900_000), "WILD": (184.5, 2500), "GONE": (320.0, 0)}
    assert borrow.parse("garbage\n") == {}


def test_a_short_needs_shares_to_borrow(listed):
    assert borrow.refusal("WILD", 50) is None and borrow.look("WILD") == (184.5, 2500)
    assert "cannot be borrowed" in borrow.refusal("WILD", 5000)
    assert "cannot be borrowed" in borrow.refusal("GONE", 1) and "cannot be borrowed" in borrow.refusal("NOTLISTED", 1)
    assert borrow.refusal("CBA.AX", 1) is None                         # the list covers US shares only


def test_no_shorts_where_nobody_lends_and_no_list_for_what_is_not_a_share(listed):
    assert all("cannot be sold short" in borrow.refusal(s, 1) for s in ("2451.TW", "3260.TWO", "005930.KS", "TCS.NS"))
    assert all(borrow.refusal(s, 1) is None and borrow.look(s) is None for s in ("BTC-USD", "CL=F", "AUDUSD=X", "BP.L"))
    assert "cannot be borrowed" in borrow.refusal("KS", 1)                 # a ticker, not a country


def test_without_a_list_nothing_is_claimed(monkeypatch):
    monkeypatch.setattr(borrow, "_cache", {"at": 0.0, "tried": 0.0, "rows": {}})
    calls = []
    monkeypatch.setattr(borrow, "_download", lambda: calls.append(1) or FILE)       # five rows: a cut-off file
    assert borrow.look("GONE") is None and borrow.refusal("GONE", 1) is None and len(calls) == 1      # and it is not asked again at once
    monkeypatch.setattr(borrow, "_cache", {"at": 0.0, "tried": 0.0, "rows": {}})
    monkeypatch.setattr(borrow, "_download", lambda: 1 / 0)
    assert borrow.look("A") is None
