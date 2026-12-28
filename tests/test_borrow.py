import pytest

from tradebot import borrow

REAL_DOWNLOAD = borrow._download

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


ABROAD = "#BOF|x\n#SYM|CUR|NAME|CON|ISIN|REBATERATE|FEERATE|AVAILABLE|\n700|HKD|TENCENT|1|x|3.0|0.25|>10000000|\n3317|HKD|XUNCE|2|x|-20|22.5|4000|\n#EOF|2\n"


@pytest.fixture
def lists(monkeypatch):
    monkeypatch.setattr(borrow, "_abroad", {})
    monkeypatch.setattr(borrow, "_hk", {"at": 0.0, "tried": 0.0, "codes": {}})
    monkeypatch.setattr(borrow, "table", lambda: {"A": (1.0, 5)})


def test_hong_kong_has_a_list_of_its_own(lists, monkeypatch):
    asked = []
    monkeypatch.setattr(borrow, "_download", lambda f="usa.txt": asked.append(f) or ABROAD)
    assert borrow.look("3317.HK") == (22.5, 4000) and borrow.look("0700.HK") == (.25, 10_000_000) and borrow.look("6651.HK") == (0.0, 0) and asked == ["hongkong.txt"]
    assert borrow.refusal("3317.HK", 50) is None and "0 shares available" in borrow.refusal("6651.HK", 50) and "4,000" in borrow.refusal("3317.HK", 5000)


def test_a_foreign_list_that_looks_wrong_proves_nothing(lists, monkeypatch):
    for text in (ABROAD.replace("#EOF|2\n", ""), ABROAD.replace("700|HKD", "0700|HKD"), "", "<html>sorry</html>"):
        monkeypatch.setattr(borrow, "_abroad", {})
        monkeypatch.setattr(borrow, "_download", lambda f="usa.txt", t=text: t)
        monkeypatch.setattr(borrow, "allowed_hk", lambda s: None)
        assert borrow.look("3317.HK") is None and borrow.look("7203.T") is None and borrow.refusal("BHP.AX", 10) is None


def test_the_exchange_says_which_shares_may_be_sold_short(lists, monkeypatch):
    from test_hkunlock import book

    from tradebot import pulse
    rows = [["List of Securities"], ["Updated as at 28/12/2026"], ["Stock Code", "Name of Securities", "Category", "Shortsell Eligible"], ["00700", "TENCENT", "Equity", "Y"], ["03317", "XUNCE", "Equity", "Y"], ["02396", "B&amp;K", "Equity", None]]
    many = [[f"{i:05d}", "X", "Equity", "N"] for i in range(10000, 12100)]
    import types
    monkeypatch.setattr(borrow, "_download", lambda f="usa.txt": 1 / 0)
    monkeypatch.setattr(pulse, "_get", lambda url: types.SimpleNamespace(content=book(rows + many)))
    assert borrow.allowed_hk("3317.HK") is True and borrow.allowed_hk("0700.HK") is True and borrow.allowed_hk("2396.HK") is False and borrow.allowed_hk("8888.HK") is False
    assert borrow.refusal("3317.HK", 10) is None and "may be" in borrow.refusal("2396.HK", 10)
    monkeypatch.setattr(borrow, "_hk", {"at": 0.0, "tried": 0.0, "codes": {}})
    monkeypatch.setattr(pulse, "_get", lambda url: types.SimpleNamespace(content=book(rows)))        # cut off: nothing is concluded
    assert borrow.allowed_hk("2396.HK") is None and borrow.refusal("2396.HK", 10) is None


def test_an_order_smaller_than_one_lot_is_only_possible_on_paper(lists, monkeypatch):
    import types

    from test_hkunlock import book

    from tradebot import pulse
    head = ["Stock Code", "Name of Securities", "Board Lot", "Shortsell Eligible"]
    rows = [head, ["00700", "TENCENT", "100", "Y"], ["02513", "Z.AI", "100", "Y"], ["01398", "ICBC", "1,000", "Y"], *[[f"{i:05d}", "X", "2,000", "N"] for i in range(10000, 12100)]]
    monkeypatch.setattr(borrow, "_download", lambda f="usa.txt": 1 / 0)
    monkeypatch.setattr(pulse, "_get", lambda url: types.SimpleNamespace(content=book(rows)))
    assert borrow.paper_only("2513.HK", -1.3, 113.95) == "only on paper: the smallest order there is 100 shares, $11,395"
    assert borrow.paper_only("1398.HK", 999, 1) and not borrow.paper_only("1398.HK", -1000, 1) and not borrow.paper_only("8888.HK", 1, 1)       # not on the list: nothing is claimed
    assert "100 shares" in borrow.paper_only("7203.T", 20, 18) and not borrow.paper_only("7203.T", 100, 18)
    assert not borrow.paper_only("SPY", .5, 600) and not borrow.paper_only("BP.L", 1, 5) and not borrow.paper_only("BTC-USD", .001, 90000)
    monkeypatch.setattr(borrow, "_hk", {"at": 0.0, "tried": 0.0, "codes": {}})
    monkeypatch.setattr(pulse, "_get", lambda url: 1 / 0)
    assert borrow.paper_only("2513.HK", 1, 113.95) == ""


def test_a_list_that_does_not_come_holds_nobody_up_for_long(lists, monkeypatch):
    import threading
    import time
    gate, asked = threading.Event(), []
    monkeypatch.setattr(borrow, "WAIT", .3)
    monkeypatch.setattr(borrow, "_download", lambda f="usa.txt": asked.append(f) or gate.wait(5) and ABROAD)
    monkeypatch.setattr(borrow, "allowed_hk", lambda s: None)
    t = time.monotonic()
    assert [borrow.look("3317.HK") for _ in range(20)] == [None] * 20 and time.monotonic() - t < 1 and asked == ["hongkong.txt"]      # all of them together wait once
    gate.set()
    borrow._loading["HK"][0].join(5)
    assert borrow.look("3317.HK") == (22.5, 4000) and asked == ["hongkong.txt"]


def test_who_asks_while_it_is_being_fetched_waits_for_the_answer(lists, monkeypatch):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    monkeypatch.setattr(borrow, "_download", lambda f="usa.txt": time.sleep(.2) or ABROAD)
    with ThreadPoolExecutor(8) as ex:
        assert list(ex.map(borrow.look, ["3317.HK"] * 8)) == [(22.5, 4000)] * 8
    assert threading.active_count() < 20


def test_a_dripping_server_is_left(monkeypatch):
    class Drip:
        def __init__(self, *a, **k): ...
        def __enter__(self): return self
        def __exit__(self, *a): ...
        def login(self, *a): ...
        def retrbinary(self, what, take):
            for _ in range(1000):
                take(b"x")
    monkeypatch.setattr(borrow.ftplib, "FTP", Drip)
    monkeypatch.setattr(borrow, "LONGEST", -1.0)
    with pytest.raises(TimeoutError):
        REAL_DOWNLOAD()


def test_a_short_waits_for_a_list_that_is_on_its_way(lists, monkeypatch):
    import threading
    gate = threading.Event()
    monkeypatch.setattr(borrow, "WAIT", .1)
    monkeypatch.setattr(borrow, "_download", lambda f="usa.txt": gate.wait(5) and ABROAD)
    monkeypatch.setattr(borrow, "allowed_hk", lambda s: None)
    with pytest.raises(TimeoutError):
        borrow.refusal("6651.HK", 10)
    assert borrow.refusal("AAPL", 10) == "cannot be borrowed: 0 shares available at Interactive Brokers"      # another country's list does not matter
    t, begun = borrow._loading["HK"]
    borrow._loading["HK"] = (t, begun - 200)                                    # it hangs: after two minutes the short goes ahead without a list, as before
    assert borrow.refusal("6651.HK", 10) is None
    borrow._loading["HK"], borrow._abroad["HK"]["tried"] = (t, begun - 700), 0.0      # after ten it is given up and asked for anew
    borrow.look("6651.HK")
    assert borrow._loading["HK"][0] is not t
    gate.set()
    borrow._loading["HK"][0].join(5)
    assert "0 shares available" in borrow.refusal("6651.HK", 10)


def test_the_status_says_why_a_list_is_missing(lists, monkeypatch):
    def load(f="usa.txt"):
        if f == "japan.txt":
            raise ConnectionResetError
        return ABROAD if f == "hongkong.txt" else ABROAD.replace("#EOF", "")
    monkeypatch.setattr(borrow, "_download", load)
    st = borrow.state_abroad()
    assert st["HK"] > 0 and st["T"] == "ConnectionResetError" and "rows, cut off, BHP" in st["AX"]


def test_one_big_name_is_enough_for_the_australian_list(monkeypatch):
    """28 December 2026: the list came whole with 199 shares, but BHP was not among them, so every Australian short counted as 'nothing known'."""
    au = ABROAD.replace("700|HKD|TENCENT", "CBA|AUD|COMMBANK")
    monkeypatch.setattr(borrow, "_abroad", {})
    monkeypatch.setattr(borrow, "_loading", {})
    monkeypatch.setattr(borrow, "_download", lambda f="usa.txt": au)
    assert borrow.look("CBA.AX") == (0.25, 10000000) and borrow.look("BHP.AX") == (0.0, 0) and borrow.look("700.HK") is None
