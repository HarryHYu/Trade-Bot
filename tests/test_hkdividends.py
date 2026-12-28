import datetime as dt
import types

import pytest
from test_hkunlock import FREE, HK, bars, desk, theses  # noqa: F401

from tradebot import db, hkdividends, hkunlock, market, pulse, simbroker

TD = "<td width='30' valign=top><font style='font-size: 12'>"


def row(who, what, ex, closing, star="&nbsp;"):
    return f"<tr><td>{star}</font></td><td valign=top width='125'><font>{who}{TD}</font></td>{TD}{what}<br/></font></td>{TD}{ex}</font></td>{TD}{closing}</font></td></tr><tr><td colspan=5 height=3></td></tr>"


PAGE = "Dividends & Other Entitlements<br/>Date : 28/12/2026<table>" + "".join((
    row("STEADY PAY<br/>(1234)", "INTERIM (SEMI-ANNUAL) DIVIDEND<br/>HKD1.00 PER SHARE<br/>(Y.E. 31/12/2026)", "14/01", "18/01/2027 - 19/01/2027", "*"),
    row("CHINA MOTOR BUS<br/>(26)", "FINAL DIVIDEND<br/>HKD0.10 PER SHARE", "06/01", "08/01/2027 - 11/01/2027"),
    row("", "SPECIAL DIVIDEND<br/>HKD1.70 PER SHARE<br/>(Y.E. 30/06/2026)", "06/01", "08/01/2027 - 11/01/2027"),
    row("CQRC BANK<br/>(3618)", "INTERIM DIVIDEND<br/>RMB2.1575 PER 10 SHARES<br/>(WITH OPTION TO ELECT TO RECEIVE IN<br/>RMB OR HKD)", "29/12", "31/12/2026 - 04/01/2027"),
    row("ZERO STAR<br/>(777)", "DIVIDEND<br/>USD0.5 PER SHARE", "31/12", "RECORD DATE: AT CLS OF<br/>BUSINESS ON 04/01/2027"),
    row("ZERO STAR-R<br/>(80777)", "DIVIDEND<br/>USD0.5 PER SHARE", "31/12", "RECORD DATE:<br />04/01/2027"),
    row("AMGEN-T<br/>(4332)", "DIVIDEND <br/>USD2.64 PER SHARE", "15/02", "RECORD DATE:<br />16/02/2027"),
    row("SOME FUND<br/>(3006)", "MONTHLY DISTRIBUTION<br/>HKD0.61 PER UNIT", "05/01", "RECORD DATE:<br />06/01/2027"),
    row("SELLER<br/>(1109)", "RIGHTS ISSUE: 15 RIGHTS SHARES FOR<br/>EVERY 100 SHARES<br/>AT HKD21.82 PER RIGHTS SHARE", "30/12", "05/01/2027 - 07/01/2027"),
    row("NOTHING<br/>(2324)", "NIL DIVIDEND<br/>(Y.E. 30/09/2026)", "", "NO B/C DATE"),
    row("LATER<br/>(2223)", "SPECIAL DIVIDEND<br/>HKD0.31 PER SHARE", "", "TO BE ANNOUNCED"),
    row("WRONG<br/>(2224)", "DIVIDEND<br/>HKD0.31 PER SHARE", "05/01", "05/05/2027 - 07/05/2027"),
    *(row(f"FILLER {i}<br/>({5000 + i})", "DIVIDEND<br/>HKD0.01 PER SHARE", "14/01", "18/01/2027") for i in range(12)))) + "</table>"


def test_the_exchange_list_is_read_row_by_row():
    got = {(x["code"], x["ex"].isoformat()): x["cash"] for x in hkdividends.parse(PAGE) if not x["name"].startswith("FILLER")}
    assert got == {("1234.HK", "2027-01-14"): {"HKD": 1.0}, ("0026.HK", "2027-01-06"): {"HKD": 1.8}, ("3618.HK", "2026-12-29"): {"CNY": .21575}, ("0777.HK", "2026-12-31"): {"USD": .5}}
    assert hkdividends.parse("") == [] and hkdividends.parse(row("X", "DIVIDEND<br/>HKD1 PER SHARE", "14/01", "18/01/2027")) == []


@pytest.fixture
def shop(desk, monkeypatch):  # noqa: F811
    old = pulse._get
    desk.page = PAGE

    def get(url, **k):
        if "hkexnews.hk/reports" in url:
            desk.asked.append(url)
            if "eentgem" in url or desk.page is None:
                raise OSError("down")
            return types.SimpleNamespace(text=desk.page)
        return old(url, **k)
    monkeypatch.setattr(pulse, "_get", get)
    monkeypatch.setattr(hkdividends, "_read", {"at": None, "rows": []})
    monkeypatch.setattr(hkdividends.ledger, "reject", lambda *a, **k: desk.rejected.append(a) or {"id": 1})
    monkeypatch.setattr(market, "dollars_for", lambda cur, ask: {"HKD": .128, "CNY": .14}[cur])
    monkeypatch.setattr(hkdividends, "_cfg", lambda: dict(enabled=True, trade=True, min_pct=3, max_pct=25, min_turnover_hkd=1e7, sessions=10, at_least=6, max_open=8, exits={"stop_pct": 20}))
    return desk


def test_ten_sessions_before_the_day_it_is_bought_and_sold_at_that_opening(shop):
    shop.now = dt.datetime(2026, 12, 29, 20, 0, tzinfo=HK)                   # the next opening is the 30th: 31, 4 to 8, 11 to 14 January are ten more
    assert hkunlock.session_from(dt.date(2026, 12, 30), 10) == dt.date(2027, 1, 14)
    assert len(hkdividends.run()) == 1 and theses() == [("1234.HK", "long", "hk_dividend", "next_open", 11)]          # New Year's Day is a weekday to the desk
    assert hkdividends.run() == [] and shop.rejected == []
    with db.session() as s:
        t = s.scalars(db.select(db.Thesis)).one()
        assert t.meta["dividend_pct"] == 5 and "14 January 2027" in t.driver and t.meta["exits"] == {"stop_pct": 20}


@pytest.mark.parametrize("now, n", [((2026, 12, 28, 20), 0), ((2027, 1, 5, 20), 1), ((2027, 1, 6, 20), 0), ((2027, 1, 5, 11), 0), ((2027, 1, 6, 8), 1), ((2027, 1, 2, 12), 0)])
def test_not_earlier_not_too_late_not_while_they_trade(shop, now, n):
    shop.now = dt.datetime(*now, tzinfo=HK)
    assert len(hkdividends.run()) == n


def test_small_thin_huge_and_held_ones_are_left(shop, monkeypatch):
    shop.now = dt.datetime(2026, 12, 29, 20, 0, tzinfo=HK)
    for b in (bars(price=40.0), bars(turn_hkd=5e6), bars(price=3.0)):
        shop.bars["1234.HK"] = b
        assert hkdividends.run() == [] and shop.rejected == []
        with db.session() as s:
            db.kv_set(s, hkdividends.KEY, "{}")
    shop.bars["1234.HK"] = bars()
    with db.session() as s:
        s.add(db.Thesis(id=77, ticker="1234.HK", driver="d", mechanism="", direction="short", probability=.5, expected_move_pct=5, horizon_days=10, tier="small", status="open"))
        s.add(db.Proposal(thesis_id=77, symbol="1234.HK", side="sell", qty=1, entry_ref_price=1, notional=1, state="filled", client_order_id="held"))
    assert hkdividends.run() == [] and shop.rejected[-1][:4] == ("1234.HK", "long", "hk_dividend", "we hold it")


def test_a_list_that_does_not_come_or_looks_different_is_no_empty_list(shop):
    shop.now = dt.datetime(2026, 12, 29, 20, 0, tzinfo=HK)
    shop.page = None
    with pytest.raises(OSError):
        hkdividends.run()
    shop.page = "<html>We are moving</html>"
    with pytest.raises(ValueError):
        hkdividends.run()
    shop.page = PAGE
    assert len(hkdividends.run()) == 1


def test_a_price_that_does_not_come_is_asked_for_again(shop, monkeypatch):
    shop.now = dt.datetime(2026, 12, 29, 20, 0, tzinfo=HK)
    good = market.bars
    monkeypatch.setattr(market, "bars", lambda *a, **k: (_ for _ in ()).throw(LookupError("no answer")))
    assert hkdividends.run() == []
    monkeypatch.setattr(market, "bars", good)
    assert len(hkdividends.run()) == 1


def test_a_tenth_of_a_hong_kong_dividend_stays_with_the_state(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/t.db")
    day = dt.datetime.now(simbroker.NY).date()
    with db.session() as s:
        for tk, q in (("1234.HK", 100.0), ("0005.HK", -100.0), ("XYZ", 100.0)):
            s.add(simbroker.SimPosition(symbol=tk, qty=q, avg_price=20))
    monkeypatch.setattr(market, "dividends", lambda s: [(day, 1.0)])
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.0)

    class Noon(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return dt.datetime.combine(day, dt.time(13), tz)
    monkeypatch.setattr(simbroker.dt, "datetime", Noon)
    assert simbroker.SimBroker().book_dividends() == pytest.approx(90 - 100 + 100)


def test_an_amount_that_grows_on_the_list_is_looked_at_again(shop):
    shop.now = dt.datetime(2026, 12, 29, 20, 0, tzinfo=HK)
    shop.page = PAGE.replace("HKD1.00 PER SHARE", "HKD0.10 PER SHARE")
    assert hkdividends.run() == []
    shop.page = PAGE
    hkdividends._read.update(at=None)
    assert len(hkdividends.run()) == 1 and hkdividends.run() == []
    with db.session() as s:
        assert s.scalars(db.select(db.Thesis)).one().meta["out"] == "2027-01-14"


def test_only_written_down_while_it_does_not_trade(shop, monkeypatch):
    shop.now = dt.datetime(2026, 12, 29, 20, 0, tzinfo=HK)
    cfg = hkdividends._cfg() | {"trade": False}
    monkeypatch.setattr(hkdividends, "_cfg", lambda: cfg)
    good = hkdividends.ledger.reject
    monkeypatch.setattr(hkdividends.ledger, "reject", lambda *a, **k: None)                 # no price just now
    assert hkdividends.run() == [] and shop.rejected == []
    monkeypatch.setattr(hkdividends.ledger, "reject", good)
    assert hkdividends.run() == [] and hkdividends.run() == [] and theses() == []
    assert len(shop.rejected) == 1 and shop.rejected[0][0] == "1234.HK" and shop.rejected[0][3].startswith("only written down")
