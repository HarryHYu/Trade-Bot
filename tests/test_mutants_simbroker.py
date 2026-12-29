"""Mistakes in simbroker.py that no test noticed (mutation testing, 29 December 2026). Each test says what would have gone wrong."""
import datetime as dt
import json

import pytest
from test_orders import _open
from test_pipeline import world  # noqa: F401  (world is the fixture)
from test_simbroker import proposal, sim, split  # noqa: F401

from tradebot import borrow, db, market, simbroker

REAL_SLIPPAGE = simbroker._slippage                                    # conftest puts a fixed one in its place


def test_the_first_and_the_last_minute_of_the_exchanges_the_desk_trades_on():
    """Half an hour too early, and an order fills at last night's price before the auction; an hour too long, and a stop fires after the close."""
    day = dt.date(2026, 12, 22)                                        # a Tuesday
    for sym, zone, opens, shuts in (("XYZ", "America/New_York", (9, 30), (16, 0)), ("2513.HK", "Asia/Hong_Kong", (9, 30), (16, 0)), ("7203.T", "Asia/Tokyo", (9, 0), (15, 30)),
                                    ("BHP.AX", "Australia/Sydney", (10, 0), (16, 0)), ("ABC.L", "Europe/London", (8, 0), (16, 30))):
        at = lambda hm, d=day: dt.datetime.combine(d, dt.time(*hm), simbroker.ZoneInfo(zone))
        minute = dt.timedelta(minutes=1)
        assert [simbroker.market_open(sym, t) for t in (at(opens) - minute, at(opens), at(shuts) - minute, at(shuts))] == [False, True, True, False], sym
        assert not simbroker.market_open(sym, at(opens, day + dt.timedelta(days=4)) + minute), f"{sym} on a Saturday"
    noon = lambda d: dt.datetime.combine(d, dt.time(12), simbroker.NY)
    assert not simbroker.market_open("XYZ", noon(dt.date(2026, 12, 25))) and simbroker.market_open("XYZ", noon(dt.date(2026, 12, 28)))
    assert all(simbroker.market_open(s, at((3, 0), day + dt.timedelta(days=5))) for s in ("BTC-USD", "GC=F", "EURUSD=X"))


@pytest.fixture
def feed(monkeypatch):
    """Yahoo's answers by hand: {symbol: (last close in the share's own money, currency)}."""
    w = {"rows": {"XYZ": (100.0, "USD"), "ABC.L": (250.0, "GBp"), "NPN.JO": (3000.0, "ZAc"), "2513.HK": (50.0, "HKD")}, "down": False, "asked": []}

    def chart(s):
        w["asked"].append(s)
        if w["down"]:
            raise OSError("429")
        px, cur = w["rows"][s]
        return {"meta": {"currency": cur, "regularMarketPrice": px, "regularMarketTime": 1}, "indicators": {"quote": [{"close": [px]}]}}
    monkeypatch.setattr(simbroker, "_chart", chart)
    monkeypatch.setattr(simbroker, "_px_cache", {}), monkeypatch.setattr(simbroker, "_fx_cache", {}), monkeypatch.setattr(simbroker, "_traded_at", {})
    monkeypatch.setattr(market, "dollars_for", lambda cur, ask: {"GBP": 1.25, "ZAR": .05, "HKD": .128}[cur])
    w["clock"] = 1e9
    monkeypatch.setattr(simbroker.time, "time", lambda: w["clock"])
    return w


def test_a_price_abroad_becomes_dollars_and_a_penny_is_no_pound(feed):
    """Pence taken for pounds, or cents for rand, make a position a hundred times too small or a holding a hundred times too dear."""
    assert [simbroker.quote(s) for s in feed["rows"]] == [100.0, pytest.approx(3.125), pytest.approx(1.5), pytest.approx(6.4)]
    feed["rows"]["ODD.KS"] = (70000.0, None)
    with pytest.raises(LookupError):                                   # never taken for dollars
        simbroker.quote("ODD.KS")
    feed["rows"]["XYZ"] = (-1.0, "USD")
    feed["clock"] += 60
    with pytest.raises(LookupError):
        simbroker.quote("XYZ")


def test_a_price_is_twenty_seconds_old_at_most_and_an_exchange_rate_an_hour(feed, monkeypatch):
    """A price kept for half an hour is a stop that fires half an hour late."""
    assert simbroker.quote("2513.HK") == pytest.approx(6.4)
    feed["rows"]["2513.HK"], feed["clock"] = (40.0, "HKD"), feed["clock"] + 25
    monkeypatch.setattr(market, "dollars_for", lambda cur, ask: .130)
    assert simbroker.quote("2513.HK") == pytest.approx(5.12)           # the new price at the kept rate
    feed["clock"] += 3700
    assert simbroker.quote("2513.HK") == pytest.approx(5.2)
    feed["down"], feed["clock"] = True, feed["clock"] + 3700
    assert simbroker.fx_to_usd("2513.HK") == .130                      # an old rate is better than none
    with pytest.raises(OSError):
        simbroker.fx_to_usd("XYZ")


def test_a_large_order_pays_its_share_and_a_small_one_the_least_amount():
    """Ten times the fee in Sydney would go unseen, and with it every sum that says whether an idea there is worth its costs."""
    for sym, small, large in (("BHP.AX", 3.26, 9.0), ("2513.HK", 2.30, 6.0), ("7203.T", .49, 6.0), ("ABC.L", 1.28, 6.0), ("ABC.TO", .70, 20.0), ("SAP.DE", 1.33, 6.0)):
        assert (simbroker.fee(sym, 10, 10), simbroker.fee(sym, 1000, 10)) == (small, pytest.approx(large)), sym


def test_a_ban_ends_when_the_day_does_and_begins_at_exactly_ten_per_cent(monkeypatch):
    """SEC rule 201: "10% or more". And in Tokyo the same rule holds: a short there would be booked at a price nobody can get."""
    from test_bid_ban import bars
    now = db.utcnow().replace(hour=16, minute=0)
    monkeypatch.setattr(simbroker, "utcnow", lambda: now)
    rows = [(3, 99, 100), (2, 98, 100), (1, 97, 100), (0, 90, 95)]
    monkeypatch.setattr(market, "bars", lambda *a, **k: bars(*rows))
    monkeypatch.setattr(simbroker, "quote", lambda s: 95.0)
    assert simbroker.bid_ban("XYZ") is True
    from tradebot import ledger
    monkeypatch.setattr(ledger, "session_day", lambda s, t: t.date())
    assert simbroker.bid_ban("7203.T") is True
    rows[-1] = (0, 90.1, 95)
    assert simbroker.bid_ban("ABC") is False
    rows[-2:] = [(1, 90, 99), (0, 98, 99)]                             # yesterday's fall counts all of today, also once today has its own row
    assert simbroker.bid_ban("DEF") is True


@pytest.fixture
def book(sim, monkeypatch):  # noqa: F811
    """The paper account with orders that always fill, at the price and without a spread."""
    b, prices = sim
    monkeypatch.setattr(simbroker, "tradable_now", lambda s: True)
    monkeypatch.setattr(simbroker, "_slippage", lambda s: 0.0)
    monkeypatch.setattr(simbroker, "fee", lambda *a: 0.0)
    monkeypatch.setattr(simbroker, "_traded_at", {})
    return b, prices


def test_adding_to_and_turning_round_a_position_keeps_the_right_entry_price(book):
    """The hedge is changed a few times a week and may turn round: with a wrong average its profit on the page would be made up."""
    b, prices = book
    entry = lambda: next(float(p["avg_entry_price"]) for p in b.positions())
    b.submit_bracket("XYZ", "buy", 10, None, None, "a1")
    prices["XYZ"] = 130.0
    b.submit_bracket("XYZ", "buy", 20, None, None, "a2")
    assert entry() == pytest.approx(120)
    prices["XYZ"] = 150.0
    b.submit_bracket("XYZ", "sell", 10, None, None, "a3")
    assert entry() == pytest.approx(120)                               # selling a part changes nothing
    b.submit_bracket("XYZ", "sell", 50, None, None, "a4")
    assert entry() == pytest.approx(150) and float(b.positions()[0]["qty"]) == -30


def test_a_new_day_is_measured_from_the_last_evening(book, monkeypatch):
    """The brake after a loss of 3% needs last night's account, not this moment's: a fall over night would never count."""
    b, prices = book
    b.submit_bracket("XYZ", "buy", 50, None, None, "a1")
    b.account()
    prices["XYZ"] = 90.0
    with db.session() as s:
        db.kv_set(s, "sim_last_equity_date", "2000-01-01")
    a = b.account()
    assert (float(a["last_equity"]), float(a["equity"])) == (10000, 9500)
    prices["XYZ"] = 80.0
    a = b.account()
    assert (float(a["last_equity"]), float(a["equity"])) == (10000, 9000)


def test_only_what_has_had_no_price_for_days_is_given_up(book, monkeypatch):
    """A holding is closed at its last price once Yahoo has had none for five days, or the same old one for two weeks. Hours without an answer, or a trading halt of a week, are no reason."""
    b, prices = book
    for tk in ("GONE", "BUSY", "HALT", "OLD"):
        prices[tk] = 10.0
        b.submit_bracket(tk, "sell", 1, None, None, tk)
    ago = lambda **k: (db.utcnow() - dt.timedelta(**k)).isoformat()
    with db.session() as s:
        db.kv_set(s, "sim_no_price", json.dumps({"GONE": ago(days=6), "BUSY": ago(days=3), "XYZ": ago(days=9)}))
    monkeypatch.setattr(simbroker, "_no_price", {"GONE", "BUSY"})
    now = simbroker.time.time()
    monkeypatch.setattr(simbroker, "_traded_at", {"HALT": now - 7 * 86400, "OLD": now - 15 * 86400})
    assert b.lost() == {"GONE": 10.0, "OLD": 10.0}
    monkeypatch.setattr(simbroker, "_no_price", set())                 # its price has come back since
    assert b.lost() == {"OLD": 10.0}
    del prices["SPY"]                                                  # Yahoo is away altogether
    assert b.lost() == {}


def test_the_price_at_last_nights_look_starts_no_uptick(monkeypatch):
    """Looked at yesterday at 40, today at 50: that is a gap, not somebody who comes up to our offer. The wait begins anew."""
    monkeypatch.setattr(simbroker, "bid_ban", lambda s: True)
    monkeypatch.setattr(simbroker, "quote", lambda s: 50.0)
    now = simbroker.time.time()
    simbroker._uptick["XYZ"] = [now - 18 * 3600, now - 17.5 * 3600, 40.0]
    assert simbroker.short_may_fill("XYZ") is False


def test_without_prices_the_spread_is_guessed_and_not_free(monkeypatch):
    """0.3% when nothing is known: with nothing at all, every fill of such a share is too good, and so is the sum that says whether an idea is worth its costs."""
    monkeypatch.setattr(simbroker, "_slip_cache", {})
    monkeypatch.setattr(market, "bars", lambda *a, **k: 1 / 0)
    assert REAL_SLIPPAGE("XYZ") == .003 and REAL_SLIPPAGE("BTC-USD") == simbroker.SLIPPAGE and simbroker._slip_cache == {}
    monkeypatch.setattr(market, "bars", lambda *a, **k: [{"c": 100 * 1.1 ** (i % 2)} for i in range(80)])
    assert REAL_SLIPPAGE("XYZ") == pytest.approx(.0048, abs=.0003)


def test_a_holding_valued_at_an_old_price_is_not_traded_on_it(world, monkeypatch):
    """Yahoo misses one answer and gives the next: the stop would be judged by the old price of the same pass."""
    _open("XYZ")
    monkeypatch.setattr(simbroker, "_no_price", {"XYZ"})
    assert simbroker.SimBroker().clock("XYZ") == {"is_open": False} and simbroker.SimBroker().clock("SPY") == {"is_open": True}


def test_the_bars_of_a_share_abroad_are_in_dollars_like_its_price(sim, monkeypatch):  # noqa: F811
    """A price of $15 beside closes of HK$100: "up 17% since yesterday" becomes "down 85%", and outside New York nothing would count as a jump any more."""
    b, prices = sim
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: .128)
    monkeypatch.setattr(market, "bars", lambda s, r="6mo", i="1d": [dict(t=dt.datetime(2026, 12, 1, 1, 30) + dt.timedelta(days=d), o=99.0, h=103.0, l=97.0, c=100.0, v=5) for d in range(20)])
    row = b.daily_bars("2513.HK")[-1]
    assert (row["o"], row["h"], row["l"], row["c"], row["v"]) == (pytest.approx(12.672), pytest.approx(13.184), pytest.approx(12.416), pytest.approx(12.8), 5)
    from tradebot.risk import chasing
    assert "jumped 30%" in chasing("long", b.daily_bars("2513.HK"), 1.3 * 12.8, 25)


def test_an_order_that_two_passes_find_waiting_is_filled_once(book, monkeypatch):
    """The trading pass and /flatten both ask for a waiting order; while the first looks up the price, the second fills it. Filled twice, the position is twice as large."""
    b, _ = book
    monkeypatch.setattr(simbroker, "_terms", lambda s: None)
    assert b.submit_bracket("XYZ", "buy", 10, None, None, "a")["status"] == "new"

    def slow(symbol):
        monkeypatch.setattr(simbroker, "_terms", lambda s: (100.0, 0.0))
        assert b.order_by_client_id("a")["status"] == "filled"
        return 100.0, 0.0
    monkeypatch.setattr(simbroker, "_terms", slow)
    assert b.order_by_client_id("a")["status"] == "filled"
    assert float(b.positions()[0]["qty"]) == 10


def _next_morning(state=None):
    with db.session() as s:
        st = json.loads(db.kv_get(s, "sim_splits"))
        st["WILD"] |= {"day": "2000-01-01"} | (state or {})
        db.kv_set(s, "sim_splits", json.dumps(st))


def test_the_target_and_the_best_price_move_with_a_split(split, monkeypatch):  # noqa: F811
    """Only the entry and the stop were looked at. A target or a best price left at the old level closes the trade at the first look after the split."""
    b, w = split
    with db.session() as s:
        p = s.scalars(db.select(db.Proposal)).one()
        p.take_profit, p.peak_price = 1.0, 1.8
    from tradebot import ledger
    monkeypatch.setattr(ledger, "load", lambda n: [{"id": "T1", "ticker": "WILD", "status": "open", "managed_by": "bot", "entry": 2.0, "stop": 2.5, "target": 1.0}])
    w["px"]["WILD"], w["splits"] = 20.0, [(w["today"], 0.1)]
    b.adjust_splits()
    with db.session() as s:
        p = s.scalars(db.select(db.Proposal)).one()
        assert (p.take_profit, p.peak_price) == (pytest.approx(10), pytest.approx(18))
    assert w["ledger"] == [{"entry": 20.0, "stop": 25.0, "target": 10.0}]


def test_a_split_of_tomorrow_or_of_the_day_of_the_purchase_changes_nothing(split):  # noqa: F811
    """Yahoo lists a split days ahead, and one of the day on which we bought is in our price already. The price of a wild share may have moved far enough to look like it."""
    b, w = split
    w["px"]["WILD"] = 3.6
    w["splits"] = [(w["today"] + dt.timedelta(days=1), 0.5)]
    assert b.adjust_splits() == [] and proposal()[0] == 100
    bought = (db.utcnow() - dt.timedelta(days=1)).replace(tzinfo=dt.UTC).astimezone(simbroker.NY).date()
    w["splits"] = [(bought, 0.5)]
    assert b.adjust_splits() == [] and proposal()[0] == 100


def test_a_split_and_a_crash_on_one_day_are_not_taken_for_the_split_alone(split):  # noqa: F811
    """A 1-for-10 is listed and the price has risen four times, not ten times: between the two nobody knows which it is, so the holding waits."""
    b, w = split
    b.adjust_splits()
    _next_morning()
    w["px"]["WILD"], w["splits"] = 7.0, [(w["today"], 0.1)]
    assert b.adjust_splits() == [] and proposal()[0] == 100 and not b.clock("WILD")["is_open"]


def test_while_yahoo_does_not_say_whether_there_was_a_split_the_jump_waits_longer(split, monkeypatch):  # noqa: F811
    """Twenty minutes when the list of splits is there and empty, two hours when it does not come: believed after twenty minutes, a reverse split would fire the stop at ten times the price."""
    b, w = split
    b.adjust_splits()
    w["px"]["WILD"], w["splits"] = 20.0, None
    b.adjust_splits()
    now = simbroker.time.time()
    monkeypatch.setattr(simbroker.time, "time", lambda: now + 3 * simbroker.SPLIT_WAIT)
    if dt.datetime.fromtimestamp(now + 3 * simbroker.SPLIT_WAIT, simbroker.NY).date() == w["today"]:
        assert b.adjust_splits() == [] and not b.clock("WILD")["is_open"]


def test_a_share_that_is_not_on_the_list_is_not_borrowed_for_nothing(book, monkeypatch):
    """The list answers (0% a year, 0 shares) for a share it does not have. Taken at its word, the dearest shorts would be free. And a weekend costs three days, a long stop at most seven."""
    b, prices = book
    b.submit_bracket("XYZ", "sell", 10, None, None, "a")
    monkeypatch.setattr(borrow, "look", lambda s: (0.0, 0))
    calm, wild = ([{"c": 100 * (1 + x) ** (i % 2)} for i in range(80)] for x in (.01, .09))
    monkeypatch.setattr(market, "bars", lambda *a, **k: calm)
    today = dt.datetime.now(simbroker.NY).date()

    def after(days):
        with db.session() as s:
            db.kv_set(s, "sim_borrow_date", (today - dt.timedelta(days=days)).isoformat())
        return b.charge_borrowing()
    assert after(1) == pytest.approx(1000 * .03 / 365) and after(3) == pytest.approx(3000 * .03 / 365) and after(40) == pytest.approx(7000 * .03 / 365)
    monkeypatch.setattr(market, "bars", lambda *a, **k: wild)
    assert after(1) == pytest.approx(1000 * .5 / 365)
    assert b.close_position("XYZ")["borrowing"] == pytest.approx(11000 * .03 / 365 + 1000 * .5 / 365)       # the trade is charged for every day, not for the last
    b.submit_bracket("XYZ", "sell", 10, None, None, "b")
    assert b.close_position("XYZ")["borrowing"] == 0                   # and the next one in the same share does not pay for this one


@pytest.fixture
def paid(book, monkeypatch):
    """One in the afternoon in New York; dividends by hand; shares held for days."""
    b, prices = book
    today = dt.datetime.now(simbroker.NY).date()
    w = {"hour": 13, "off": {}, "today": today}

    class Now(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return dt.datetime.combine(today, dt.time(w["hour"]), simbroker.NY).astimezone(tz)
    monkeypatch.setattr(simbroker.dt, "datetime", Now)
    monkeypatch.setattr(market, "dividends", lambda s: w["off"].get(s, []))

    def hold(sym, qty, days=5):
        with db.session() as s:
            s.add(simbroker.SimPosition(symbol=sym, qty=qty, avg_price=10))
            s.add(simbroker.SimOrder(client_order_id=f"o-{sym}", symbol=sym, side="buy" if qty > 0 else "sell", qty=abs(qty), status="filled", filled_at=db.utcnow() - dt.timedelta(days=days)))
    with db.session() as s:
        db.kv_set(s, "sim_reset_day", "")
    return b, w, hold


def _again():
    with db.session() as s:
        db.kv_set(s, "sim_dividend_date", "")


def test_a_dividend_in_hong_kong_loses_its_tax_is_paid_in_dollars_and_once(paid, monkeypatch):
    """HK$1 is 13 cents, a holder gets nine tenths of it, a short seller owes all of it. And it comes once, not on each of the ten days on which the list still shows it."""
    b, w, hold = paid
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: .128)
    hold("1111.HK", 100), hold("2222.HK", -100)
    w["off"] = {s: [(w["today"], 1.0)] for s in ("1111.HK", "2222.HK")}
    w["hour"] = 9
    assert b.book_dividends() == 0                                     # before noon the list may still lack it
    w["hour"] = 13
    cash = float(b.account()["cash"])
    assert b.book_dividends() == pytest.approx(100 * .128 * (.9 - 1)) and float(b.account()["cash"]) == pytest.approx(cash - 1.28)
    _again()
    assert b.book_dividends() == 0


def test_a_dividend_from_before_the_share_was_bought_is_not_ours(paid):
    """The list goes back a month. Bought seven days after the day, held since then for four days: none of it belongs to this trade."""
    b, w, hold = paid
    hold("XYZ", 100, days=4)
    w["off"]["XYZ"] = [(w["today"] - dt.timedelta(days=8), 1.0)]
    assert b.book_dividends() == 0
    w["off"]["XYZ"].append((w["today"] - dt.timedelta(days=2), 1.0))
    _again()
    assert b.book_dividends() == pytest.approx(100)
