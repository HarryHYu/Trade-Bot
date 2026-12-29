"""Mistakes in risk.py (size, stop, limits, exits) that no test noticed (mutation testing, 29 December 2026). Each test says what would have gone wrong."""
import datetime as dt

import pytest

from tradebot import risk

RISK = {"max_risk_per_trade_pct": .5, "tier_risk_multiplier": {"small": .5, "standard": 1.0, "big": 1.5}, "fractional_shares": True, "max_position_pct": 8, "max_gross_exposure_pct": 120, "max_open_positions": 3,
        "daily_loss_halt_pct": 3.0, "dry_powder_pct": 15, "allowed_symbols_regex": "^[A-Z0-9]{1,12}(-[A-Z])?([.][A-Z]{1,3})?$", "small_account_below_usd": 2000}
ST = {"stop_atr_mult": 1.5, "target_r_min": 3.0}
NOW = dt.datetime(2026, 12, 28, 15)


@pytest.fixture(autouse=True)
def rules(monkeypatch):
    w = {"risk.yaml": dict(RISK), "strategy.yaml": dict(ST)}
    monkeypatch.setattr(risk, "load_yaml", lambda n: w[n])
    return w


def bars(high=102.0, low=98.0, close=100.0, n=30):
    return [dict(h=high, l=low, c=close)] * n


def size(direction="long", tier="small", price=100.0, move=5, exits=None, equity=10_000, b=None):
    return risk.size(tier, direction, price, equity, b or bars(), move, exits)


def test_the_size_puts_exactly_the_planned_money_at_the_stop():
    """$10,000, half a per cent, a small idea: $25 between the price and the stop, whichever way the trade goes. Until now only upper limits were looked at."""
    for way, sign in (("long", 1), ("short", -1)):
        s = size(way)
        assert (s.stop, s.qty, s.risk_usd) == (pytest.approx(100 - sign * 6), pytest.approx(25 / 6, abs=.001), pytest.approx(25, abs=.01)), way
        assert s.take_profit == pytest.approx(100 + sign * 18) and size(way, move=30).take_profit == pytest.approx(100 + sign * 30)      # three times the risk, or the move if that is more
        assert s.notional == pytest.approx(s.qty * 100)
    assert size(tier="standard", b=bars(103, 97)).risk_usd == pytest.approx(50, abs=.02) and size(tier="watch") is None


def test_a_rules_own_stop_size_and_limit_count():
    """stop_pct, risk_multiplier and max_position_pct stand in config/strategy.yaml for each rule: they were tested with them."""
    s = size("short", exits={"stop_pct": 50, "risk_multiplier": 1.0})
    assert s.stop == pytest.approx(150) and s.qty == pytest.approx(1.0) and s.risk_usd == pytest.approx(50)
    assert size("short", exits={"stop_pct": 50, "risk_multiplier": 9}).risk_usd == pytest.approx(75)          # a slip in a file never risks more than the largest tier
    s = size("short", exits={"stop_pct": 5, "risk_multiplier": 1.5, "max_position_pct": 1.5})
    assert s.notional == pytest.approx(150) and s.risk_usd == pytest.approx(7.5)                              # the risk of what is really held, not of what was planned
    assert size(exits={"stop_pct": 1}).notional == pytest.approx(800)                                         # never above 8% of the account


def test_gaps_count_in_the_stop_distance_and_a_calm_share_gets_two_per_cent():
    """A share that opens elsewhere every day has a small range within the day: measured by that alone, its stop is hit by an ordinary night."""
    jumpy = [dict(h=c + .5, l=c - .5, c=c) for i in range(30) for c in [100.0 if i % 2 else 104.0]]
    assert risk.atr_pct(jumpy) == pytest.approx(.044, abs=.001)
    assert size(b=bars(100.1, 99.9)).stop == pytest.approx(98)
    assert risk.atr_pct(bars(n=5)) == .05 and size(b=bars(n=5)).stop == pytest.approx(92.5)                   # too young: a wide guess, not a narrow one


def test_a_position_too_small_to_be_worth_an_order_is_not_opened(rules):
    """Under $20 the fees eat the trade."""
    assert size("short", exits={"stop_pct": 60, "risk_multiplier": .1}) is None
    rules["risk.yaml"]["fractional_shares"] = False
    assert size().qty == 4 and size(price=3000, b=bars(3060, 2940, 3000)) is None


def held(*values):
    return [{"market_value": str(v)} for v in values]


def check(positions=(), notional=500, equity=10_000, day=0.0, tier="small", way="long", symbol="XYZ"):
    return risk.check_portfolio(symbol, notional, equity, list(positions), day, tier, way)


def test_every_limit_of_the_account_at_its_edge():
    """Each limit just kept and just broken. Shorts use up the account like buys: added up with their signs, a desk half long and half short would look empty."""
    assert check() == [] and check(symbol="no such thing!") == ["symbol no such thing! not allowed"]
    assert check(day=-2.9) == [] and check(day=-3.0) == ["daily loss halt active"] and check(day=3.0) == []
    assert check(held(1, 1)) == [] and check(held(1, 1, 1)) == ["max open positions"]
    assert check(held(4000, -4000)) == [] and check(held(4000, -4001)) == ["would dip into dry powder reserve (big tier only)"]
    assert check(held(4000, -4001), tier="big") == []
    assert check(held(6000, -5500), tier="big") == [] and check(held(6000, -5501), tier="big") == ["gross exposure cap"]
    assert "small account" in check(equity=1999, notional=100, way="short")[0] and check(equity=2001, notional=100, way="short") == []


def test_the_exits_at_their_edges_and_for_a_short():
    """What is measured in the wrong direction closes a good short at once and lets a bad one run."""
    st = {"stop_atr_mult": 1.5, "breakeven_at_r": .75, "trail_activate_r": 1.0, "trail_atr_mult": 1.0}
    out = lambda side, stop, target, peak, px, hold=None, r=3: risk.exit_decision(side, 100, stop, target, peak, px, NOW, hold, True, st, r=r)
    assert out("buy", 97, None, 100, 97)[0] == "stop" and out("sell", 103, None, 100, 103)[0] == "stop"          # at the stop is at the stop
    assert out("buy", 97, 109, 100, 109)[0] == "target" and out("sell", 103, 91, 100, 91)[0] == "target"
    assert out("sell", 103, 91, 100, 101) == (None, 103, 100) and out("buy", 97, 109, 100, 99) == (None, 97, 100)
    assert out("sell", 103, 91, 97.6, 98.5) == (None, 100, 97.6)                                               # best +0.8R: the stop goes to the entry
    assert out("sell", 103, 80, 96, 97.9) == (None, 98, 96) and out("sell", 103, 80, 96, 98)[0] == "trailing_stop"
    assert out("buy", 104, None, 105, 105) == (None, 104, 105)                                                 # a stop never goes back: the trail would be at 103
    assert out("sell", 96, None, 95, 95) == (None, 96, 95)
    assert out("buy", 97, None, 101, 101, hold=NOW)[0] == "time_stop" and out("buy", 97, None, 101, 101, hold=NOW + dt.timedelta(minutes=1))[0] is None


def test_the_index_is_measured_against_its_average_and_not_against_one_old_day():
    """A market that fell below its average after a long rise is falling, though it stands above where it was fifty days ago."""
    r = {"regime": {"enabled": True, "ma_days": 50, "against_trend_multiplier": .5}}
    peak = [dict(c=100 + i) for i in range(45)] + [dict(c=110)] * 10
    assert risk.regime_multiplier("long", peak, r)[0] == .5 and risk.regime_multiplier("short", peak, r)[0] == 1.0
    up = [dict(c=100 + i) for i in range(60)]
    assert risk.regime_multiplier("short", up, r)[0] == .5 and risk.regime_multiplier("short", up[:40], r)[0] == 1.0


def test_half_the_words_are_enough_for_one_theme_and_a_long_rise_is_no_entry():
    """Two ideas on the same bet count as one; and a share that rose 70% in a week without one huge day is chased just the same."""
    assert risk.same_theme("offshore drilling", "offshore drilling day rates") and not risk.same_theme("offshore drilling", "offshore wind day rates")
    run = [dict(c=c) for c in (10, 11.2, 12.5, 13.9, 15.4, 17.0)]                                              # never 25% in a day, 70% in five
    assert "sessions: not chasing" in (risk.chasing("long", run, 17.0, 25) or "")
