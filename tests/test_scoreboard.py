import datetime as dt

import pytest

from tradebot import db, ledger, market, scoreboard, simbroker


def read(direction="long", p=.6, trade=True):
    return dict(direction=direction, p_beat_5d=p, trade=trade, driver="d")


@pytest.fixture
def desk(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/s.db")
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path)
    monkeypatch.setattr(simbroker, "market_open", lambda *a, **k: False)
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.0)
    now = db.utcnow().replace(hour=14, minute=30, second=0, microsecond=0)
    days = [now - dt.timedelta(days=d) for d in range(30, 0, -1)]
    moves = {f"T{i}": i for i in range(10)}   # percent a day

    def bars(s, *a, **k):
        g = moves.get(s, 0) / 100
        return [dict(t=t, o=100 * (1 + g) ** i, h=0, l=0, c=100 * (1 + g) ** (i + 1), v=1e7) for i, t in enumerate(days)]
    monkeypatch.setattr(market, "bars", bars)
    return now


def add(now, ticker, days_ago, a, b, agreed, filled=False, swing=None, thin=False, **trade):
    """`filled`: the order was; None: it was cancelled; False: there was none."""
    with db.session() as s:
        tid = None
        if filled is not False:
            th = db.Thesis(ticker=ticker, driver="d", mechanism="m", direction=a["direction"], probability=.6, expected_move_pct=5, horizon_days=7, tier="small")
            s.add(th)
            s.flush()
            tid = th.id
            s.add(db.Proposal(thesis_id=tid, symbol=ticker, side="buy", qty=1, entry_ref_price=1, notional=1, client_order_id=f"o{tid}",
                              **dict(state="filled" if filled else "canceled", fill_price=1.0 if filled else None, filled_at=now - dt.timedelta(days=days_ago) if filled else None) | trade))
        s.add(db.Decision(kind="read_twice", ref="0", ts=now - dt.timedelta(days=days_ago, hours=2), payload=dict(ticker=ticker, agreed=agreed, a=a, b=b, thesis=tid, swing=swing, thin=thin)))


def test_a_read_is_scored_from_the_next_open_once_five_sessions_are_over(desk):
    add(desk, "T1", 10, read(), read(), True)
    add(desk, "T2", 10, read("short"), None, False)      # one read missing: not scored
    add(desk, "T3", 3, read(), read(), True)             # too recent
    assert scoreboard.update() == 1 and scoreboard.update() == 0
    r = ledger.load("reads")[0]
    assert r["ticker"] == "T1" and r["side"] == 1 and r["move"] == pytest.approx((1.01 ** 5 - 1) * 100, abs=.01)
    assert r["day"] == (desk - dt.timedelta(days=10)).date().isoformat()    # read two hours before that open


def test_the_score_is_against_the_average_idea_of_the_same_day():
    rows = [dict(day="d1", move=float(m)) for m in (0, 1, 2, 3, 4, 14)] + [dict(day="d2", move=9.0)]
    rel = scoreboard.relative(rows)
    assert len(rel) == 6 and rel[-1]["rel"] == pytest.approx(12.0)       # d2 has too few ideas to compare with


def test_buying_everything_in_a_rising_group_is_not_skill(desk):
    for d in (8, 9, 10, 11):
        for i in range(10):
            add(desk, f"T{i}", d, read(), read(), True)
    assert scoreboard.update() == 40
    t = scoreboard.trades(scoreboard.relative(ledger.load("reads")))
    assert all(r["move"] >= 0 for r in ledger.load("reads")) and t["mean"] < 0.1    # every stock rose, yet no edge is shown
    assert "ranking" in scoreboard.summary()


def test_a_read_is_looked_at_again_after_ten_and_twenty_sessions(desk):
    for i in range(10):
        add(desk, f"T{i}", 29, read(), read(), i > 4)
    add(desk, "T1", 12, read(), read(), True)
    assert scoreboard.update() == 11 and "move20" not in ledger.load("reads")[0]
    scoreboard.update()
    old = [r for r in ledger.load("reads") if "move20" in r]
    assert len(old) == 10 and old[1]["move10"] == pytest.approx((1.01 ** 10 - 1) * 100, abs=.01) and old[1]["move20"] == pytest.approx((1.01 ** 20 - 1) * 100, abs=.01)
    assert len(scoreboard.relative(ledger.load("reads"), "move20")) == 10


def shorts_and_others(now, days, filled=True):
    for d in days:
        for i in range(10):
            way = read("short" if i < 4 else "long")
            add(now, f"T{i}", d, way, way, i < 7, filled if i < 7 else False, 5.0 if i else 2.0)


def test_the_live_test_is_shown_by_itself(desk):
    shorts_and_others(desk, (8, 14, 20))
    scoreboard.update()
    out = scoreboard.summary()
    assert "shorts in stocks swinging 4%+ (judge at 40, then 80: prereg.md): 9 on" not in out      # nine trades are too few to show
    shorts_and_others(desk, (26,))
    scoreboard.update()
    out = scoreboard.summary()
    assert "(judge at 40, then 80: prereg.md): 12 on 4 days" in out and "longs (judge at 80, then 160): 12 on 4 days" in out and "do not count" not in out


def test_shorts_in_cheap_shares_stay_out_of_the_live_test(desk):
    """Its terms were fixed on 24 December for shares of $5 and $20M a day or more."""
    shorts_and_others(desk, (8, 14, 20, 26))
    for d in (8, 14, 20, 26):
        for i in range(10, 13):
            add(desk, f"T{i}", d, read("short"), read("short"), True, True, 5.0, thin=True)
    scoreboard.update()
    out = scoreboard.summary()
    assert "(judge at 40, then 80: prereg.md): 12 on 4 days" in out and "(judge at 30: cheap_shorts.md): 12 on 4 days" in out


def test_ideas_that_were_not_traded_do_not_count_in_the_live_test(desk):
    shorts_and_others(desk, (8, 14, 20, 26))
    for d in (8, 14, 20, 26):
        add(desk, "T9", d, read("short"), read("short"), True, None, 6.0)         # agreed, but there was nothing to borrow
        add(desk, "T8", d, read("short"), read("short"), True, False, 6.0)        # agreed, but the places were full
    scoreboard.update()
    line = next(x for x in scoreboard.summary().splitlines() if "LIVE TEST: shorts" in x)
    assert "12 on 4 days" in line and "8 more agreed on do not count" in line


def test_a_trade_that_was_bought_a_day_late_does_not_count(desk):
    add(desk, "T1", 10, read("short"), read("short"), True, True, 5.0)
    add(desk, "T2", 10, read("short"), read("short"), True, True, 5.0, filled_at=desk - dt.timedelta(days=9))        # the prices for its order came after the open
    scoreboard.update()
    assert [r["traded"] for r in ledger.load("reads")] == [True, False]


def test_a_second_trade_in_a_stock_within_five_sessions_is_not_another_case(desk):
    for d in (20, 18, 16, 15, 9):
        add(desk, "T1", d, read("short"), read("short"), True, True, 5.0)
    add(desk, "T2", 18, read("short"), read("short"), True, True, 5.0)
    scoreboard.update()
    rows = ledger.load("reads")
    ago = lambda r: (desk.date() - dt.date.fromisoformat(r["day"])).days
    assert [(r["ticker"], ago(r)) for r in rows if r["id"] in scoreboard.live(rows)] == [("T1", 20), ("T1", 15), ("T1", 9), ("T2", 18)]


def test_the_entry_day_is_the_one_on_the_stocks_own_exchange(desk, monkeypatch):
    days = [dt.datetime(2026, 12, d, 23) for d in (6, 7, 8, 9, 10, 13, 14, 15, 16, 17)]             # Sydney opens at 23:00 UTC of the day before
    monkeypatch.setattr(market, "bars", lambda s, *a, **k: [dict(t=t, o=1, h=1, l=1, c=1, v=1) for t in days])
    r = scoreboard._outcome("BHP.AX", dt.datetime(2026, 12, 11, 21, 50))
    assert (r["day"], r["until"]) == ("2026-12-14", "2026-12-18")                                  # Monday to Friday


def test_a_stock_that_stops_trading_is_scored_at_its_last_price(desk, monkeypatch):
    whole = market.bars
    monkeypatch.setattr(market, "bars", lambda s, *a, **k: whole(s)[:-9] if s == "T5" else whole(s))
    add(desk, "T5", 12, read("short"), read("short"), True, True, 5.0)
    monkeypatch.setattr(scoreboard, "utcnow", lambda: desk - dt.timedelta(days=5))
    kept, whole = whole, lambda s, *a, **k: kept(s)[:-5]
    assert scoreboard.update() == 0                                              # three sessions, but it may only be halted
    whole = kept
    monkeypatch.setattr(scoreboard, "utcnow", lambda: desk)
    assert scoreboard.update() == 1
    r = ledger.load("reads")[0]
    assert r["stopped"] and r["move"] == pytest.approx((1.05 ** 3 - 1) * 100, abs=.01)


def test_a_stock_without_any_price_left_is_scored_from_our_own_trade_or_named(desk, monkeypatch):
    bars = market.bars
    monkeypatch.setattr(market, "bars", lambda s, *a, **k: (_ for _ in ()).throw(LookupError("unknown symbol")) if s.startswith("GONE") else bars(s))
    monkeypatch.setattr(ledger, "history", lambda s: tuple((x["t"].date().isoformat(), 1, 1, 1, 1) for x in bars(s)))
    add(desk, "GONE1", 36, read("short"), read("short"), True, True, 5.0, state="closed", fill_price=10.0, exit_price=14.0,
        filled_at=desk - dt.timedelta(days=29), closed_at=desk - dt.timedelta(days=25))
    add(desk, "GONE2", 36, read(), read(), False)
    add(desk, "GONE3", 20, read(), read(), False)                                # not given up yet
    assert scoreboard.update() == 2
    a, b = ledger.load("reads")
    assert a["move"] == pytest.approx(40) and a["stopped"] and a["traded"] and b["unscored"]
    shorts_and_others(desk, (8, 14, 20, 26))
    scoreboard.update()
    assert "1 without any price left, not scored: GONE2" in scoreboard.summary()
