"""Faults in the bookkeeping found by rebuilding the paper account from its fills on 29 December 2026."""
import datetime as dt

import pytest

from tradebot import borrow, db, execution, ledger, market, page, review, simbroker
from test_orders import _one, _open
from test_pipeline import _thesis, world  # noqa: F401


def _sell_hedge(br, qty=10):
    br.submit_bracket("VOO", "sell", qty, None, None, "hedge-1")


def test_the_page_does_not_call_the_hedge_a_bet(world, monkeypatch):  # noqa: F811
    """$41 lost on open bets, said the page; $31 were the shares and $10 the bet against the market. With the hedge ahead the shares would look good."""
    _, prices = world
    monkeypatch.setattr(review, "_spy_change", lambda since: 0.0)
    prices["VOO"] = 500.0
    _open("XYZ")
    br = simbroker.SimBroker()
    _sell_hedge(br)
    prices.update(XYZ=99.0, VOO=450.0)
    money = {p["symbol"]: float(p["unrealized_pl"]) for p in br.positions()}
    assert money["XYZ"] < 0 < money["VOO"] > 400
    line = next(x for x in page._now() if "Pretend money" in x)
    assert f"open bets {review._usd(money['XYZ'])}," in line and f"bet against the market {review._usd(money['VOO'])}," in line


def test_what_the_market_paid_out_counts_for_the_market(monkeypatch):
    """SPY paid $2.34 on 18 December: +5.3% since 10 December, not the +5.0% on the page."""
    monkeypatch.setattr(ledger, "history", lambda s: (("2026-12-10", 0, 0, 0, 703.5), ("2026-12-18", 0, 0, 0, 727.39), ("2026-12-28", 0, 0, 0, 738.58)))
    monkeypatch.setitem(ledger._dividends, "SPY", (("2026-09-18", 1.9), ("2026-12-18", 2.337)))
    monkeypatch.setattr(ledger, "stale", lambda s: False)
    assert review._spy_change("2026-12-10") == pytest.approx((738.58 + 2.337) / 703.5 - 1)
    assert review._spy_change("2026-12-18") == pytest.approx(738.58 / 727.39 - 1)


def test_the_page_starts_anew_with_the_account(world, monkeypatch):  # noqa: F811
    """After /resetpaper the page went on counting trades from before it, against the market since the very first one."""
    since = []
    monkeypatch.setattr(review, "_spy_change", lambda day: since.append(day) or 0.0)
    _open("XYZ")
    br = simbroker.SimBroker()
    execution._close(br, _one(), "stop", 100.0)
    with db.session() as s:
        row = s.scalars(db.select(db.Proposal)).one()
        row.filled_at -= dt.timedelta(days=100)
        row.closed_at -= dt.timedelta(days=90)
        db.kv_set(s, "sim_reset_at", "")            # the account began before all this
    assert len(page._closed_trades()) == 1
    br.reset(10000)
    assert page._closed_trades() == []
    line = next(x for x in page._now() if "Pretend money" in x)
    assert "0 finished $0, fees and the rest $0" in line and not since


def test_a_short_owes_the_whole_dividend_in_hong_kong(monkeypatch):
    """The account takes all of it from a short seller; the scorecard took nine tenths."""
    monkeypatch.setitem(ledger._dividends, "1111.HK", (("2027-01-07", 1.0),))
    t = dict(ticker="1111.HK", side="long", opened="2027-01-04", closed=None, entry=10.0)
    assert ledger._ret(t, 9.0, "2027-01-08") == pytest.approx(-.01)
    assert ledger._ret(t | {"side": "short"}, 9.0, "2027-01-08") == pytest.approx(0)


def test_a_listed_fee_counts_when_the_last_share_is_lent(world, monkeypatch):  # noqa: F811
    """120% a year and nothing left to lend: the dearest of all, and it paid the 3% of a share about which nothing is known."""
    br = simbroker.SimBroker()
    br.submit_bracket("XYZ", "sell", 10, None, None, "a")
    monkeypatch.setattr(market, "bars", lambda *a, **k: [{"c": 100.0 + i % 2} for i in range(80)])
    monkeypatch.setattr(borrow, "look", lambda s: (120.0, 0))
    with db.session() as s:
        db.kv_set(s, "sim_borrow_date", (dt.datetime.now(simbroker.NY).date() - dt.timedelta(days=1)).isoformat())
    assert br.charge_borrowing() == pytest.approx(1000 * 1.2 / 365)


def test_nothing_is_filled_while_the_exchange_is_at_lunch(monkeypatch):
    """Hong Kong shuts from 12 to 1, Tokyo from 11:30 to 12:30, Shanghai from 11:30 to 1: the price on hand is the last one of the morning, and nobody can trade at it."""
    monkeypatch.setattr(simbroker, "quote", lambda s: 1.0)
    for sym, zone, (h, m), free in (("2513.HK", "Asia/Hong_Kong", (12, 10), False), ("2513.HK", "Asia/Hong_Kong", (13, 5), True), ("7203.T", "Asia/Tokyo", (11, 40), False), ("7203.T", "Asia/Tokyo", (12, 31), True),
                                    ("600519.SS", "Asia/Shanghai", (12, 59), False), ("BHP.AX", "Australia/Sydney", (12, 10), True), ("XYZ", "America/New_York", (12, 10), True)):
        at = dt.datetime(2027, 1, 13, h, m, tzinfo=simbroker.ZoneInfo(zone))

        class Now(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return at.astimezone(tz)
        monkeypatch.setattr(simbroker.dt, "datetime", Now)
        monkeypatch.setitem(simbroker._traded_at, sym, simbroker.time.time() - 600)
        assert simbroker.market_open(sym) and simbroker.tradable_now(sym) is free, (sym, h, m)


def test_flatten_sells_nothing_while_the_market_is_shut(world, monkeypatch):  # noqa: F811
    """At night /flatten sold at yesterday's close. Nobody gets that price: the news of the night is the reason why somebody types it."""
    _, prices = world
    prices["SHUT"] = 100.0
    _open("XYZ"), _open("SHUT")
    monkeypatch.setattr(simbroker, "tradable_now", lambda s: s != "SHUT")
    said = execution.halt(flatten=True)
    assert _one("XYZ").state == "closed" and _one("SHUT").state == "filled" and "SHUT" in said.split("NOT closed")[1]


def test_a_dividend_is_part_of_what_a_holding_made(world, monkeypatch):  # noqa: F811
    """A fund that pays 2.5% falls by as much that day. The account had the money, the page called the holding a loser, a short a winner."""
    _, prices = world
    prices["SHT"] = 100.0
    _open("XYZ"), _open("SHT", direction="short")
    br = simbroker.SimBroker()
    before = {p["symbol"]: float(p["unrealized_pl"]) for p in br.positions()}
    a, b = _one("XYZ"), _one("SHT")
    with db.session() as s:
        db.kv_set(s, "sim_borrow_paid", simbroker.json.dumps({"XYZ": -2 * a.qty, "SHT": 2 * b.qty}))     # as book_dividends leaves it
    prices.update(XYZ=98.0, SHT=98.0)
    after = {p["symbol"]: float(p["unrealized_pl"]) + p["paid"] for p in br.positions()}
    assert after == pytest.approx(before, abs=.01)


def test_a_trade_booked_after_a_restart_pays_its_borrowing_too(world):  # noqa: F811
    _, prices = world
    prices["SHT"] = 100.0
    _open("SHT", direction="short")
    br, p = simbroker.SimBroker(), _one("SHT")
    with db.session() as s:
        db.kv_set(s, "sim_borrow_paid", simbroker.json.dumps({"SHT": 7.0}))
    out = br.close_position("SHT")                  # and here the program stops
    execution.sync_fills()
    fees = out["commission"] + br.order_by_client_id(p.client_order_id)["commission"]
    assert _one("SHT").pnl_usd == pytest.approx((p.fill_price - out["filled_avg_price"]) * p.qty - fees - 7)


def test_a_share_that_hong_kong_has_stopped_is_not_sold_at_its_last_price(world, monkeypatch):  # noqa: F811
    """There a share may stand still for months. Two weeks after the last trade the account sold it at that price: a long that is worth nothing got out for free."""
    _, prices = world
    br = simbroker.SimBroker()
    for s in ("XYZ", "9999.HK"):
        prices[s] = 100.0
        br.submit_bracket(s, "buy", 1, None, None, s)
        monkeypatch.setitem(simbroker._traded_at, s, simbroker.time.time() - 15 * 86400)
    assert list(br.lost()) == ["XYZ"]
    monkeypatch.setitem(simbroker._traded_at, "9999.HK", simbroker.time.time() - 130 * 86400)
    assert set(br.lost()) == {"XYZ", "9999.HK"}


def test_an_order_is_not_filled_at_a_price_from_before_it_was_given(world, monkeypatch):  # noqa: F811
    """At 4:05 UTC on 29 December 2026 the newest price of 2513.HK at Yahoo was that of 3:50."""
    execution.propose_for_thesis(_thesis("XYZ"))
    given = _one().created_at.replace(tzinfo=dt.UTC).timestamp()
    monkeypatch.setitem(simbroker._traded_at, "XYZ", given - 900)
    assert execution.execute_approved() == 0 and _one().state == "approved"
    monkeypatch.setitem(simbroker._traded_at, "XYZ", given + 1)
    assert execution.execute_approved() == 1
