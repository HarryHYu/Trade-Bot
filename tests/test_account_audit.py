"""Faults in the bookkeeping found by rebuilding the paper account from its fills on 29 December 2026."""
import datetime as dt

import pytest

from tradebot import borrow, db, execution, hedge, ledger, main, market, page, review, simbroker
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


# ---------- a share that trades without its dividend ----------
@pytest.fixture
def exday(world, monkeypatch):  # noqa: F811
    """`w.hold(symbol, ...)`: a trade opened at 100 three days ago. `w.off[symbol]`: what the list of dividends says; None is no answer. `w.clock`: the hour in New York."""
    class W:
        prices, off, clock, said = world[1], {}, dt.time(10), []
        today = dt.datetime.now(simbroker.NY).date()

        def hold(self, symbol="XYZ", days=3, **k):
            self.prices.setdefault(symbol, 100.0)
            _open(symbol, **k)
            with db.session() as s:
                p = s.scalars(db.select(db.Proposal).where(db.Proposal.symbol == symbol)).one()
                p.filled_at -= dt.timedelta(days=days)
                s.get(simbroker.SimOrder, p.client_order_id).filled_at -= dt.timedelta(days=days)
            return _one(symbol)

        def restart(self):
            monkeypatch.setattr(simbroker, "_div_asked", {})
            monkeypatch.setattr(simbroker, "_unsure", set())
            monkeypatch.setattr(simbroker, "_fell", {})

        def night(self):
            """The last look was yesterday's."""
            self.restart()
            with db.session() as s:
                for key in ("sim_splits", "sim_ex_days"):
                    st = simbroker.json.loads(db.kv_get(s, key, "{}"))
                    db.kv_set(s, key, simbroker.json.dumps({k: v | {"day": "2000-01-01"} for k, v in st.items()}))

        def logged(self, kind="dividend"):
            with db.session() as s:
                return [d.payload for d in s.scalars(db.select(db.Decision).where(db.Decision.kind == kind))]
    w = W()

    class Now(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return dt.datetime.combine(w.today, w.clock, simbroker.NY).astimezone(tz)

    def listed(s):
        if w.off.get(s, ()) is None:
            raise LookupError("no answer")
        return w.off.get(s, [])
    monkeypatch.setattr(simbroker.dt, "datetime", Now)
    monkeypatch.setattr(market, "dividends", listed)
    monkeypatch.setattr(hedge, "rebalance", lambda: 0)
    monkeypatch.setattr("tradebot.health.stops", {})                # the trading pass leaves its time there, for good
    monkeypatch.setattr("tradebot.telegram.send", lambda text, **k: w.said.append(text))
    return w


@pytest.mark.parametrize("direction", ("long", "short"))
def test_a_dividend_fires_no_stop_and_no_target(exday, direction):
    """Short at 100, dividend 10.5, price 89.5: closed as "target" though nothing was earned; a long was stopped out though nothing was lost."""
    was = exday.hold(direction=direction)
    exday.prices["XYZ"], exday.off["XYZ"] = 89.5, [(exday.today - dt.timedelta(days=20), 9.0), (exday.today, 10.5)]
    for _ in range(3):
        main.trade_cycle()
        exday.restart()                             # once, however often the program starts anew
    p = _one()
    assert p.state == "filled" and p.fill_price == was.fill_price
    assert (p.stop_price, p.take_profit) == pytest.approx((was.stop_price - 10.5, was.take_profit - 10.5)) and p.peak_price == pytest.approx(was.peak_price - 10.5, abs=.1)
    (said,) = exday.logged()
    assert (said["day"], said["per_share"], said["before"]["stop"], said["after"]["stop"]) == (exday.today.isoformat(), 10.5, was.stop_price, p.stop_price)
    exday.prices["XYZ"] = p.stop_price - .01 if direction == "long" else p.stop_price + .01
    main.trade_cycle()
    assert _one().exit_reason == "stop"             # and from there on it works as before


def test_a_dividend_abroad_is_taken_off_in_dollars_and_only_from_that_share(exday, monkeypatch):
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: .128)
    a, b = exday.hold("1111.HK"), exday.hold("XYZ")
    exday.clock, exday.off["1111.HK"] = dt.time(21), [(exday.today + dt.timedelta(days=1), 50.0)]           # the next morning in Hong Kong
    exday.prices["1111.HK"] = 93.6
    main.trade_cycle()
    assert _one("1111.HK").stop_price == pytest.approx(a.stop_price - 6.4) and _one("XYZ").stop_price == b.stop_price


def test_the_dividend_of_the_day_it_was_bought_changes_nothing(exday):
    was = exday.hold(days=0)
    exday.off["XYZ"] = [(exday.today, 5.0)]
    exday.clock = dt.time(23, 59)
    main.trade_cycle()
    assert _one().stop_price == was.stop_price and not exday.logged()


def test_a_day_that_could_not_be_written_down_is_taken_on_the_next_pass(exday, monkeypatch):
    was, br, real = exday.hold(), simbroker.SimBroker(), simbroker.kv_set
    exday.off["XYZ"] = [(exday.today, 5.0)]
    monkeypatch.setattr(simbroker, "kv_set", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        br.adjust_dividends()
    assert _one().stop_price == was.stop_price and not exday.logged()       # neither half of it
    monkeypatch.setattr(simbroker, "kv_set", real)
    br.adjust_dividends(), br.adjust_dividends()
    assert _one().stop_price == pytest.approx(was.stop_price - 5) and len(exday.logged()) == 1


def test_a_dividend_makes_no_winner_of_a_short_and_no_loser_of_a_long(exday, monkeypatch):
    """Down by the dividend, a short counted as ahead by it and got a tight trailing stop; a long that was ahead by more than its risk was thrown out as dead money on its last day."""
    s, l = exday.hold("SHT", direction="short"), exday.hold("XYZ")
    exday.prices["XYZ"] = 105.0
    main.trade_cycle()
    with db.session() as x:
        for p in x.scalars(db.select(db.Proposal)):
            p.hold_until = db.utcnow() + dt.timedelta(days=1 if p.symbol == "SHT" else -1)
    exday.night()
    exday.off = {k: [(exday.today, 6.0)] for k in ("SHT", "XYZ")}
    exday.prices.update(SHT=94.0, XYZ=99.0)
    before = _one("XYZ").stop_price
    main.trade_cycle()
    assert _one("SHT").stop_price == pytest.approx(s.stop_price - 6)
    assert _one("XYZ").state == "filled" and before > l.fill_price and _one("XYZ").stop_price == pytest.approx(before - 6)
    monkeypatch.setattr(market, "splits", lambda k: [(exday.today, 2.0)] if k == "SHT" else [])                 # a split after it changes nothing in that
    exday.prices["SHT"] = 47 - .8 * (s.stop_price - s.fill_price) / 2           # ahead by 0.8 of its risk: now the stop comes to where nothing is lost, the dividend counted
    main.trade_cycle()
    assert _one("SHT").stop_price == pytest.approx((s.fill_price - 6) / 2)


@pytest.mark.parametrize("direction, paid", (("long", 2.5), ("short", 5.0)))
def test_a_dividend_that_is_listed_late_undoes_what_the_exits_did_meanwhile(exday, direction, paid):
    was = exday.hold(direction=direction)
    exday.prices["XYZ"] = 100 - paid
    main.trade_cycle()
    if direction == "short":
        assert _one().stop_price < was.stop_price                   # drawn closer behind a price that fell by the dividend alone
    exday.off["XYZ"] = [(exday.today, paid)]
    exday.clock = dt.time(10, 10)
    main.trade_cycle()
    assert not exday.logged()                                       # not asked every minute
    exday.clock = dt.time(10, 16)
    main.trade_cycle()
    p = _one()
    assert p.state == "filled" and p.stop_price == pytest.approx(was.stop_price - paid) and p.peak_price == pytest.approx(was.peak_price - paid, abs=.1)


def test_a_stop_waits_a_little_when_nobody_says_whether_it_is_a_dividend(exday, monkeypatch):
    was = exday.hold(), exday.hold("ABC")
    since = [5]
    monkeypatch.setattr(simbroker, "session_start", lambda s, now=None: db.utcnow() - dt.timedelta(minutes=since[0]))
    due = exday.hold("DUE")
    with db.session() as s:
        s.get(db.Proposal, due.id).hold_until = db.utcnow()
    exday.off = {"XYZ": None, "ABC": None, "DUE": None}
    exday.prices.update(XYZ=93.0, ABC=93.0)
    main.trade_cycle()
    assert _one().state == _one("ABC").state == "filled" and _one("DUE").exit_reason == "time_stop"
    exday.off["XYZ"] = [(exday.today, 7.0)]
    main.trade_cycle()
    assert _one().stop_price == pytest.approx(was[0].stop_price - 7)
    since[0] = 21                                                   # not for ever
    main.trade_cycle()
    assert _one().state == "filled" and _one("ABC").exit_reason == "stop"


def test_a_dividend_of_half_the_price_is_not_believed(exday):
    """Pence taken for pounds: a stop far below zero would never sell the share."""
    was = exday.hold()
    exday.off["XYZ"] = [(exday.today, 400.0)]
    main.trade_cycle(), main.trade_cycle()
    assert _one().stop_price == was.stop_price and "400" in _one().note
    assert len([x for x in exday.said if "LOOK AT XYZ" in x]) == 1


def test_a_share_held_for_its_special_dividend_leaves_on_its_day_and_not_by_its_stop(exday):
    was = exday.hold(source="special_dividend", exits={"stop_atr_mult": 7, "breakeven_at_r": 99, "trail_activate_r": 99}, time_stop_days=3)
    with db.session() as s:
        s.get(db.Proposal, was.id).hold_until = db.utcnow() - dt.timedelta(minutes=1)
    exday.off["XYZ"], exday.prices["XYZ"] = [(exday.today, 22.0)], 78.0
    main.trade_cycle()
    assert was.stop_price > 78 and _one().exit_reason == "time_stop" and len(exday.logged()) == 1


@pytest.mark.parametrize("px, paid, asks", ((78.0, 0, True), (78.0, 20.0, False), (78.0, 5.0, True), (92.0, 0, False), (55.0, 0, True)))
def test_the_owner_hears_of_a_fall_overnight_that_nothing_explains(exday, monkeypatch, px, paid, asks):
    """A company that hands out shares of a daughter: 20% of the value took $160 off an $800 position. Yahoo mostly lists it as an odd split; when it does not, nobody can know, so somebody has to look."""
    exday.hold(exits={"stop_atr_mult": 40, "breakeven_at_r": 99, "trail_activate_r": 99})
    main.trade_cycle()
    exday.said.clear()
    exday.night()
    exday.prices["XYZ"], exday.off["XYZ"] = px, [(exday.today, paid)] if paid else []
    main.trade_cycle()
    if px < 70:                                                     # first it waits for a split to be listed
        assert not exday.said
        now = simbroker.time.time()
        monkeypatch.setattr(simbroker.time, "time", lambda: now + simbroker.SPLIT_WAIT + 1)
    main.trade_cycle(), main.trade_cycle()
    assert len([x for x in exday.said if x.startswith("LOOK AT XYZ")]) == asks and ("daughter" in _one().note) == asks == bool(exday.logged("odd_price"))


def test_a_daughter_listed_as_an_odd_split_costs_a_holder_nothing(exday, monkeypatch):
    """General Electric on 2 April 2024: 1253 for 1000 at Yahoo."""
    was = exday.hold()
    main.trade_cycle()
    exday.night()
    exday.prices["XYZ"] = 80.0
    monkeypatch.setattr(market, "splits", lambda s: [(exday.today, 1.25)])
    main.trade_cycle()
    p = _one()
    assert p.state == "filled" and p.qty * 80 == pytest.approx(was.qty * 100) and p.stop_price == pytest.approx(was.stop_price / 1.25) and not [x for x in exday.said if "LOOK" in x]


def test_a_dividend_is_looked_up_before_the_first_look_at_the_stop_after_an_outage(exday, monkeypatch):
    """No prices from before the bell until ten past: `clock` still counted the share as without a price when the dividends were looked up, and as open a second later, when the stops were."""
    was, real = exday.hold(), simbroker.quote
    main.trade_cycle()
    exday.night()
    monkeypatch.setattr(simbroker, "quote", lambda s: 1 / 0)
    main.trade_cycle()
    assert "XYZ" in simbroker._no_price
    monkeypatch.setattr(simbroker, "quote", real)
    exday.prices["XYZ"], exday.off["XYZ"] = 89.5, [(exday.today, 10.5)]
    main.trade_cycle()
    assert _one().state == "filled" and _one().stop_price == pytest.approx(was.stop_price - 10.5)


def test_no_stop_is_looked_at_when_the_price_failed_while_the_dividends_were_looked_up(exday, monkeypatch):
    was, real, step = exday.hold(), simbroker.quote, simbroker.SimBroker.adjust_dividends
    exday.prices["XYZ"], exday.off["XYZ"] = 89.5, [(exday.today, 10.5)]

    def without_prices(self):
        with monkeypatch.context() as m:
            m.setattr(simbroker, "quote", lambda s: 1 / 0)
            step(self)
    monkeypatch.setattr(simbroker.SimBroker, "adjust_dividends", without_prices)
    main.trade_cycle()
    assert _one().state == "filled" and _one().stop_price == was.stop_price
    monkeypatch.setattr(simbroker.SimBroker, "adjust_dividends", step)
    main.trade_cycle()
    assert _one().state == "filled" and _one().stop_price == pytest.approx(was.stop_price - 10.5)


@pytest.mark.parametrize("direction, field, reason", (("short", "stop_price", "stop"), ("long", "take_profit", "target")))
def test_a_silent_list_holds_up_no_exit_that_a_dividend_cannot_explain(exday, monkeypatch, direction, field, reason):
    """No dividend lifts a price: a short that runs away must not wait twenty minutes for the list."""
    was = exday.hold(direction=direction)
    monkeypatch.setattr(simbroker, "session_start", lambda s, now=None: db.utcnow() - dt.timedelta(minutes=2))
    exday.off["XYZ"], exday.prices["XYZ"] = None, getattr(was, field) * 1.02
    main.trade_cycle()
    assert _one().exit_reason == reason


def test_a_silent_list_is_not_asked_every_minute_all_day(exday, monkeypatch):
    exday.hold()
    asked, real = [], market.dividends
    monkeypatch.setattr(market, "dividends", lambda s: asked.append(s) or real(s))
    exday.off["XYZ"] = None
    for exday.clock in (dt.time(10, m) for m in range(20)):
        simbroker.SimBroker().adjust_dividends()
    assert len(asked) == 2


def test_a_short_is_not_closed_by_a_dividend_listed_a_day_late(exday):
    """Its stop and best price had followed the lower price already; lowered a second time, the stop lay on the price."""
    was = exday.hold(direction="short")
    paid = round(.8 * (was.stop_price - was.fill_price), 2)
    exday.prices["XYZ"] = 100 - paid
    main.trade_cycle()
    late = _one()
    exday.night()
    exday.off["XYZ"] = [(exday.today - dt.timedelta(days=1), paid)]
    main.trade_cycle()
    p = _one()
    assert p.state == "filled" and (p.stop_price, p.peak_price) == (late.stop_price, late.peak_price) and p.take_profit == pytest.approx(was.take_profit - paid)
    assert len(exday.logged()) == 1
