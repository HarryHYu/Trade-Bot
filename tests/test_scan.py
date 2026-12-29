import datetime as dt
import json

import pytest

from tradebot import borrow, db, ledger, market, recorder, risk, scan

DAY = dt.date(2026, 12, 23)
REAL_CLOSES = scan.closes
LISTING = """Nasdaq Traded|Symbol|Security Name|Listing Exchange|Market Category|ETF|Round Lot Size|Test Issue|Financial Status|CQS Symbol|NASDAQ Symbol|NextShares
Y|AAA|Aaa Inc. Common Stock|N| |N|100|N||AAA|AAA|N
Y|QQQ|Some ETF|Q| |Y|100|N||QQQ|QQQ|N
Y|AAAW|Aaa Inc. Warrants|N| |N|100|N||AAAW|AAAW|N
Y|ZTST|Test Stock|N| |N|100|Y||ZTST|ZTST|N
Y|BRK.B|Berkshire|N| |N|100|N||BRK.B|BRK.B|N
File Creation Time: 1224202603:03|||||
"""


def bars(c, vol):
    return [dict(t=dt.datetime(2026, 12, 23, 14, 30) - dt.timedelta(days=len(c) - 1 - i), o=x, h=x, l=x, c=x, v=vol) for i, x in enumerate(c)]


HALTS = scan.halts


@pytest.fixture
def world(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/s.db")
    scan._px.clear(), scan._refused.clear()
    flat = [10.0] * 20
    px = {f"S{i}": flat for i in range(3000)} | {"UP": flat + [14.0, 15, 17, 19, 22], "DEAR": flat + [12.0, 15, 17, 19, 25], "THIN": flat + [12.0, 15, 17, 19, 22],
                                                 "SPLT": flat + [10.0, 10, 10, 10, 100], "PENNY": [1.0] * 20 + [1, 1, 1, 1, 3], "SLOW": flat + [11.0, 12, 13, 14, 15]}
    monkeypatch.setattr(scan, "universe", lambda: list(px))
    monkeypatch.setattr(scan, "closes", lambda s, d: px)
    monkeypatch.setattr(scan, "last_session", lambda: DAY)
    monkeypatch.setattr(scan, "halts", lambda d: set())
    monkeypatch.setattr(scan, "PAUSES", (0,) * scan.TRIES)
    monkeypatch.setattr(scan.time, "sleep", lambda s: None)
    monkeypatch.setattr(scan, "_cfg", lambda kind="doubled": dict(enabled=True, trade=True, min_run=2.0, min_price=5, min_dollar_volume_usd=2e7, max_borrow_fee_pct=200, dedupe_days=14, max_open=5,
                                                   time_stop_days=5, exits={"stop_pct": 50}))
    monkeypatch.setattr(market, "bars", lambda s, r="6mo", i="1d": bars(px[s], 1e4 if s == "THIN" else 5e6))
    monkeypatch.setattr(market, "is_fund", lambda s: False)
    monkeypatch.setattr(market, "splits", lambda s: [(DAY, .1)] if s == "SPLT" else [])
    monkeypatch.setattr(market, "name", lambda s: s)
    monkeypatch.setattr(borrow, "table", lambda: {"UP": (80.0, 9000), "DEAR": (450.0, 9000), "THIN": (1.0, 9000)})
    monkeypatch.setattr(recorder, "on_thesis", lambda i: None)
    rejects = []
    monkeypatch.setattr(ledger, "reject", lambda *a, **k: rejects.append(a) or {})
    monkeypatch.setattr(scan, "_now", lambda: dt.datetime(2026, 12, 23, 19, 0, tzinfo=scan.NY))
    return px, rejects


def test_only_real_liquid_borrowable_doublers_are_shorted_once(world):
    px, rejects = world
    assert len(scan.run()) == 1
    with db.session() as s:
        t = s.scalars(db.select(db.Thesis)).one()
        assert (t.ticker, t.direction, t.meta["source"], t.meta["enter"]) == ("UP", "short", "doubled", "next_open")
        m = json.loads(db.kv_get(s, "scan_movers"))
    assert [(r[0], r[3]) for r in rejects] == [("DEAR", "borrowing costs 450% a year")]
    assert m["stocks"] == len(px) and {x["symbol"] for x in m["movers"]} >= {"UP", "DEAR", "SPLT"} and not m["movers"][0]["had_lead"]
    assert scan.run() == []                                              # one look per session
    with db.session() as s:
        db.kv_set(s, "scan_day", "2026-12-22")
    assert scan.run() == []                                              # and one trade per stock


def test_a_session_missing_from_the_feed_hides_nobody(world, monkeypatch):
    px, _ = world
    real = dict(px)
    monkeypatch.setattr(market, "bars", lambda s, r="6mo", i="1d": bars(real[s], 1e4 if s == "THIN" else 5e6))
    monkeypatch.setattr(scan, "closes", lambda s, d: real | {"UP": [10.0] * 19 + [11.5, 14, 15, 17, 22]})       # two sessions left out
    assert len(scan.run()) == 1


def test_a_failed_lookup_is_repeated(world, monkeypatch):
    monkeypatch.setattr(borrow, "table", lambda: {})
    assert scan.run() == []
    with db.session() as s:
        assert db.kv_get(s, "scan_day") == ""
    monkeypatch.setattr(borrow, "table", lambda: {"UP": (80.0, 9000)})
    assert len(scan.run()) == 1
    with db.session() as s:
        assert db.kv_get(s, "scan_day") == str(DAY)


def test_a_refusing_yahoo_is_left_alone(monkeypatch):
    asked = []
    monkeypatch.setattr(scan.httpx, "get", lambda *a, **k: asked.append(1) or 1 / 0)
    monkeypatch.setattr(scan.time, "sleep", lambda s: None)
    assert scan.closes([f"S{i}" for i in range(4000)], DAY) == {} and len(asked) < 40


def test_a_rule_trade_gets_its_order_later_when_prices_fail(world, monkeypatch):
    from tradebot import execution, main, newshares
    monkeypatch.setattr(newshares, "run", lambda: 1 / 0)                 # one rule failing does not stop the rest
    with db.session() as s:
        db.rules_todo(s, {7: 0})
    monkeypatch.setattr(scan, "run", lambda: [])
    monkeypatch.setattr(main.telegram, "announce_new_theses", lambda: None)
    monkeypatch.setattr(main.telegram, "announce_new_proposals", lambda: None)
    got = []
    monkeypatch.setattr(execution, "propose_for_thesis", lambda t: 1 / 0)
    main.rules_cycle()
    monkeypatch.setattr(execution, "propose_for_thesis", lambda t: got.append(t))
    main.rules_cycle()
    main.rules_cycle()
    assert got == [7]


def test_the_order_is_noted_with_the_thesis(world, monkeypatch):
    monkeypatch.setattr(scan, "_movers", lambda *a: 1 / 0)               # the server stops, or anything breaks, after the short was found
    with pytest.raises(ZeroDivisionError):
        scan.run()
    with db.session() as s:
        assert db.rules_todo(s) == {"1": 0}


def test_a_halted_stock_that_rose_is_shorted_and_nobody_buys_one(world, monkeypatch):
    monkeypatch.setattr(borrow, "table", lambda: {"SLOW": (30.0, 9000), "S1": (1.0, 9000), "X": (1.0, 1)})
    monkeypatch.setattr(scan, "halts", lambda d: {"SLOW", "S1", "NOTLISTED"})
    assert len(scan.run()) == 1
    with db.session() as s:
        t = s.scalars(db.select(db.Thesis)).one()
        assert (t.ticker, t.direction, t.meta["source"]) == ("SLOW", "short", "halted") and "up 7%" in t.driver      # S1 did not rise
    monkeypatch.setattr(scan, "utcnow", lambda: dt.datetime(2026, 12, 28))
    assert "halted" in scan.flag("S1") and "doubled" in scan.flag("UP")
    assert [scan.flag(x) for x in ("S2", "THIN", "SPLT", "PENNY")] == [None] * 4            # quiet, too thin, a split, too cheap
    monkeypatch.setattr(scan, "utcnow", lambda: dt.datetime(2027, 1, 20))
    assert scan.flag("S1") and scan.flag("UP")
    monkeypatch.setattr(scan, "utcnow", lambda: dt.datetime(2027, 1, 21))
    assert scan.flag("S1") is None and scan.flag("UP") is None


def test_a_rule_that_is_only_watched_opens_nothing_but_keeps_its_record(world, monkeypatch):
    _, rejects = world
    old = scan._cfg
    monkeypatch.setattr(scan, "_cfg", lambda kind="doubled": old(kind) | {"trade": kind != "doubled"})
    monkeypatch.setattr(borrow, "table", lambda: {"UP": (80.0, 9000), "DEAR": (450.0, 9000), "SLOW": (8.0, 9000)})
    monkeypatch.setattr(scan, "halts", lambda d: {"SLOW"})
    assert len(scan.run()) == 1
    with db.session() as s:
        assert [(t.ticker, t.security_type) for t in s.scalars(db.select(db.Thesis))] == [("SLOW", "halted")]
    assert [(r[0], r[1], r[2], r[3]) for r in rejects] == [("DEAR", "short", "doubled", "borrowing costs 450% a year"),
                                                           ("UP", "short", "doubled", "this rule is only watched: it did not pass its test")]
    monkeypatch.setattr(scan, "utcnow", lambda: dt.datetime(2026, 12, 28))
    assert "doubled" in scan.flag("UP")                                  # nobody buys it either way


def test_a_doubled_stock_that_was_also_halted_is_shorted_under_the_halt_rule(world, monkeypatch):
    old = scan._cfg
    monkeypatch.setattr(scan, "_cfg", lambda kind="doubled": old(kind) | {"trade": kind != "doubled"})
    monkeypatch.setattr(scan, "halts", lambda d: {"UP"})
    assert len(scan.run()) == 1
    with db.session() as s:
        assert [(t.ticker, t.security_type) for t in s.scalars(db.select(db.Thesis))] == [("UP", "halted")]


def test_a_double_is_written_down_even_when_the_halt_rule_has_already_shorted_it(world, monkeypatch):
    _, rejects = world
    old = scan._cfg
    monkeypatch.setattr(scan, "_cfg", lambda kind="doubled": old(kind) | {"trade": kind != "doubled"})
    with db.session() as s:
        s.add(db.Thesis(ticker="UP", security_type="halted", direction="short", tier="small", driver="d", mechanism="m", probability=.65, expected_move_pct=10, horizon_days=7, opened_at=scan.utcnow() - dt.timedelta(days=2)))
    assert scan.run() == [] and "UP" in [r[0] for r in rejects]


def test_the_readers_may_look_at_a_stock_that_is_only_watched(world, monkeypatch):
    monkeypatch.setattr(scan, "utcnow", lambda: dt.datetime(2026, 12, 28))
    old = scan._cfg
    scan.run()
    assert scan.flag("UP", shorted=True)
    monkeypatch.setattr(scan, "_cfg", lambda kind="doubled": old(kind) | {"trade": kind != "doubled"})
    assert scan.flag("UP") and scan.flag("UP", shorted=True) is None


@pytest.mark.parametrize("before, n", [(dt.timedelta(days=14, minutes=-10), 1), (dt.timedelta(days=13, minutes=10), 0)])
def test_a_stock_counts_again_ten_sessions_later_whichever_pass_comes_first(world, monkeypatch, before, n):
    monkeypatch.setattr(borrow, "table", lambda: {"SLOW": (8.0, 9000)})
    monkeypatch.setattr(scan, "halts", lambda d: {"SLOW"})
    with db.session() as s:
        s.add(db.Thesis(ticker="SLOW", security_type="halted", direction="short", tier="small", driver="d", mechanism="m", probability=.65, expected_move_pct=10,
                        horizon_days=7, opened_at=scan.utcnow() - before))
    assert len(scan.run()) == n


def test_a_halted_stock_the_price_feed_left_out_is_looked_for_again(world, monkeypatch):
    px, _ = world
    left_out = {k: v for k, v in px.items() if k != "SLOW"}
    monkeypatch.setattr(borrow, "table", lambda: {"SLOW": (8.0, 9000)})
    monkeypatch.setattr(scan, "halts", lambda d: {"SLOW", "NOTLISTED"})
    monkeypatch.setattr(scan, "closes", lambda s, d: left_out)
    assert scan.run() == []
    monkeypatch.setattr(scan, "closes", lambda s, d: px)
    assert len(scan.run()) == 1
    assert scan.run() == []


def test_a_chart_that_ends_the_day_before_is_asked_for_again(world, monkeypatch):
    px, _ = world
    monkeypatch.setattr(borrow, "table", lambda: {"SLOW": (8.0, 9000)})
    monkeypatch.setattr(scan, "halts", lambda d: {"SLOW"})
    whole = market.bars
    monkeypatch.setattr(market, "bars", lambda s, r="6mo", i="1d": whole(s, r, i)[:-1])
    assert scan.run() == []
    monkeypatch.setattr(market, "bars", whole)
    assert len(scan.run()) == 1


def test_only_the_rules_that_passed_their_test_trade():
    """Doubled failed on 2015 to 2021 once the price table was corrected (doubled.md)."""
    assert [k for k in scan.KINDS if scan._cfg(k)["enabled"]] == ["doubled", "halted"] and [k for k in scan.KINDS if scan._cfg(k)["trade"]] == ["halted"]


def test_the_last_month_is_read_once_and_the_latest_date_counts(world, monkeypatch):
    asked = []

    def halts(d):
        asked.append(d)
        if d == dt.date(2026, 12, 9) and len(asked) < 12:
            raise OSError
        return {"OLD"} if d == dt.date(2026, 12, 2) else {"TWICE"} if d in (dt.date(2026, 12, 14), dt.date(2026, 12, 21)) else set()
    monkeypatch.setattr(scan, "halts", halts)
    scan._halt_list(DAY)
    assert asked[-1] == dt.date(2026, 12, 9)                             # no answer: the rest waits for the next look
    scan._halt_list(DAY)
    assert len(asked) == 11 + 11 and min(asked) == dt.date(2026, 11, 25)
    scan._halt_list(DAY + dt.timedelta(days=1))
    assert len(asked) == 23
    assert scan._halt_list(dt.date(2026, 12, 21)) == {"TWICE"} and asked.count(dt.date(2026, 12, 21)) == 1      # a day already read comes from the notes
    with db.session() as s:
        assert json.loads(db.kv_get(s, "scan_halts")) == {"TWICE": "2026-12-21", "OLD": "2026-12-02"}


def test_a_run_of_two_weeks_ago_still_counts(world, monkeypatch):
    px, _ = world
    px["PAST"] = [10.0] * 10 + [12.0, 15, 17, 19, 22] + [16.0] * 9
    scan.run()
    monkeypatch.setattr(scan, "utcnow", lambda: dt.datetime(2026, 12, 24))
    assert "2026-12-14" in scan.flag("PAST")                             # the last session at twice the price of five before


def test_no_halt_list_is_asked_for_again(world, monkeypatch):
    monkeypatch.setattr(scan, "halts", lambda d: 1 / 0)
    assert len(scan.run()) == 1 and scan.run() == []                     # the doubled one goes ahead, once
    for left in range(scan.TRIES - 2, 0, -1):
        with db.session() as s:
            assert db.kv_get(s, "scan_day") == "" and str(DAY) in db.kv_get(s, "scan_movers")      # the export tonight has today's movers
        assert scan.run() == []
    with db.session() as s:
        assert db.kv_get(s, "scan_day") == str(DAY)                      # the last time it goes on without


def test_the_halt_feed_is_read(monkeypatch):
    item = "<item><ndaq:HaltDate>{}</ndaq:HaltDate><ndaq:IssueSymbol>{} </ndaq:IssueSymbol><ndaq:ReasonCode>{}</ndaq:ReasonCode></item>"
    class R:
        text = item.format("12/23/2026", "RETO", "LUDP") + item.format("12/22/2026", "OLD", "LUDP") + item.format("12/23/2026", "NEWS", "T1")
        def raise_for_status(self): pass
    asked = []
    monkeypatch.setattr(scan.httpx, "get", lambda u, **k: asked.append(u) or R())
    assert scan.halts(DAY) == {"RETO"} and asked[0].endswith("haltdate=12232026")


def test_an_empty_halt_list_is_not_taken_as_no_halts(world, monkeypatch, caplog):
    """The exchange answered 79 of 1,398 past sessions with an empty list, and with the real one when asked again. A holiday is empty for good."""
    now, asked, full = [dt.datetime(2026, 12, 24, 1)], [], {DAY - dt.timedelta(days=1)}
    class R:
        def __init__(self, d): self.text = f"<item><ndaq:HaltDate>{d:%m/%d/%Y}</ndaq:HaltDate><ndaq:IssueSymbol>S{d.day}</ndaq:IssueSymbol><ndaq:ReasonCode>LUDP</ndaq:ReasonCode></item>" if d in full else ""
        def raise_for_status(self): pass
    monkeypatch.setattr(scan, "halts", HALTS)
    monkeypatch.setattr(scan, "_empty", {})
    monkeypatch.setattr(scan, "utcnow", lambda: now[0])
    monkeypatch.setattr(scan.time, "sleep", lambda s: None)
    monkeypatch.setattr(scan.httpx, "get", lambda u, **k: asked.append(dt.datetime.strptime(u[-8:], "%m%d%Y").date()) or R(asked[-1]))
    for _ in range(3):
        with pytest.raises(LookupError):
            scan._halt_list(DAY)
    assert asked == [DAY]                                                # once an hour, not on every pass
    now[0] += dt.timedelta(hours=1)
    full |= {DAY, DAY - dt.timedelta(days=8)}
    assert scan._halt_list(DAY) == {"S23"}
    assert scan.flag("S15") and scan.flag("S22")                         # the empty days in between do not end the look back
    n = len(asked)
    now[0] += dt.timedelta(hours=1)
    scan._halt_list(DAY)
    assert DAY not in asked[n:] and DAY - dt.timedelta(days=1) not in asked[n:] and DAY - dt.timedelta(days=2) in asked[n:]     # only the empty ones are asked again
    monkeypatch.setattr(scan, "last_session", lambda: None)
    full.clear()
    monkeypatch.setattr(scan, "_now", lambda: dt.datetime(2026, 12, 25, 18, tzinfo=scan.NY))
    assert scan.run() == [] and "no list of trading halts" not in caplog.text      # Christmas is no fault


def test_half_a_market_is_not_scanned(world, monkeypatch):
    px, _ = world
    monkeypatch.setattr(scan, "closes", lambda s, d: {"UP": px["UP"]})
    assert scan.run() == []
    with db.session() as s:
        assert db.kv_get(s, "scan_day") == ""                            # tried again on the next pass
    calls = []
    monkeypatch.setattr(scan, "closes", lambda s, d: calls.append(d) or {})
    for _ in range(9):
        scan.run()
    assert len(calls) == scan.TRIES - 1                                  # but not all night


def _spark(monkeypatch, px, closes, up):
    """Yahoo's own endpoint: answers while up(symbols asked for) says so."""
    asked = []

    class R:
        def __init__(self, names): self.names, self.status_code = names, 200 if up(names) else 429
        def raise_for_status(self): self.status_code == 200 or 1 / 0
        def json(self): return {s: {"timestamp": [int(b["t"].replace(tzinfo=dt.UTC).timestamp()) for b in bars(px[s], 1)], "close": px[s]} for s in self.names}
    monkeypatch.setattr(scan.httpx, "get", lambda u, params, **k: asked.append(params["symbols"].split(",")) or R(asked[-1]))
    monkeypatch.setattr(scan, "closes", closes)
    return asked


def test_when_yahoo_stops_half_way_the_next_look_asks_only_for_the_rest(world, monkeypatch):
    px, _ = world
    names, ok = list(px), [True]
    asked = _spark(monkeypatch, px, REAL_CLOSES, lambda n: ok[0] or names.index(n[0]) < 2000)
    ok[0] = False
    assert scan.run() == []
    with db.session() as s:
        missing = json.loads(db.kv_get(s, "scan_tries"))["missing"]
        assert db.kv_get(s, "scan_day") == "" and len(px) - 2000 <= missing <= len(px) - 1960      # two threads: one block more may be left out
    ok[0] = True
    asked.clear()
    assert len(scan.run()) == 1 and {s for c in asked for s in c} >= set(names[2000:]) and sum(map(len, asked)) == missing
    with db.session() as s:
        assert db.kv_get(s, "scan_day") == str(DAY) and json.loads(db.kv_get(s, "scan_movers"))["stocks"] == len(px)


def test_a_few_refused_stocks_do_not_hold_up_the_others_and_come_later(world, monkeypatch):
    px, _ = world
    ok = [False]
    asked = _spark(monkeypatch, px, REAL_CLOSES, lambda n: ok[0] or "UP" not in n)      # the doubled one is among them
    assert scan.run() == []
    with db.session() as s:
        assert db.kv_get(s, "scan_day") == "" and str(DAY) in db.kv_get(s, "scan_movers")
    ok[0] = True
    asked.clear()
    assert len(scan.run()) == 1 and len(asked) == 1
    monkeypatch.setattr(scan, "utcnow", lambda: dt.datetime(2026, 12, 24, 2))
    assert scan.flag("UP")
    monkeypatch.setattr(scan, "utcnow", lambda: dt.datetime(2027, 2, 24, 2))
    assert scan.flag("UP") is None                                       # nobody is kept from it for ever


def test_the_last_look_takes_what_there_is(world, monkeypatch, caplog):
    px, _ = world
    monkeypatch.setattr(scan, "closes", lambda s, d: {"UP": px["UP"]})
    assert [len(scan.run()) for _ in range(scan.TRIES)] == [0] * (scan.TRIES - 1) + [1]
    with db.session() as s:
        assert db.kv_get(s, "scan_day") == str(DAY) and json.loads(db.kv_get(s, "scan_tries"))["missing"] == len(px) - 1
    assert f"{len(px) - 1} of {len(px)} stocks are missing" in caplog.text


def test_the_ban_on_halted_stocks_does_not_wait_for_yahoo(world, monkeypatch):
    asked = []
    monkeypatch.setattr(scan, "halts", lambda d: asked.append(d) or ({"S1"} if d == DAY else set()))
    monkeypatch.setattr(scan, "utcnow", lambda: dt.datetime(2026, 12, 24))
    monkeypatch.setattr(scan, "last_session", lambda: 1 / 0)
    for _ in range(3):
        with pytest.raises(ZeroDivisionError):
            scan.run()
    assert "halted" in scan.flag("S1") and asked.count(DAY) == 1
    monkeypatch.setattr(scan, "last_session", lambda: DAY)
    monkeypatch.setattr(borrow, "table", lambda: {"S1": (1.0, 9000), "UP": (80.0, 9000)})
    scan.run()
    assert asked.count(DAY) == 1                                         # once per session


def test_a_refusing_yahoo_is_asked_less_and_less_often(world, monkeypatch):
    monkeypatch.setattr(scan, "PAUSES", (0, 9, 19, 59, 119, 239))
    at, clock = [], [dt.datetime(2026, 12, 23, 16, 45, tzinfo=scan.NY)]
    monkeypatch.setattr(scan, "_now", lambda: clock[0])
    monkeypatch.setattr(scan, "closes", lambda s, d: at.append(f"{clock[0]:%H:%M}") or {})
    for _ in range(90):
        scan.run()
        clock[0] += dt.timedelta(minutes=10)
    assert at == ["16:45", "16:55", "17:15", "18:15", "20:15", "00:15"]


def test_the_listing_keeps_common_stocks(monkeypatch):
    class R:
        text = LISTING
        def raise_for_status(self): pass
    monkeypatch.setattr(scan.httpx, "get", lambda *a, **k: R())
    assert scan.universe() == ["AAA"]
    monkeypatch.setattr(scan.httpx, "get", lambda *a, **k: 1 / 0)
    assert scan.universe() == ["AAA"]                                 # the site is down: yesterday's list does
    R.text = LISTING[:-120].replace("AAA", "BBB")
    monkeypatch.setattr(scan.httpx, "get", lambda *a, **k: R())
    assert scan.universe() == ["AAA"]                                 # and so it does when the new one breaks off
    monkeypatch.setattr(scan.httpx, "get", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(scan, "_list", [])
    with pytest.raises(ZeroDivisionError):
        scan.universe()


def test_a_percent_stop_sets_the_distance():
    b = bars([20.0] * 30, 1e6)
    s = risk.size("small", "short", 20.0, 10000, b, 10, {"stop_pct": 50, "risk_multiplier": 1.5, "target_r_min": 10})
    assert s.stop == pytest.approx(30) and s.notional == pytest.approx(150, rel=.02) and s.take_profit > 0
    calm = risk.size("small", "short", 20.0, 10000, b, 4, {"stop_pct": 5, "risk_multiplier": 1.0, "max_position_pct": 1.5})
    assert 149 < calm.notional <= 150 and calm.reasons == ["capped by max position size"]                 # a close stop does not make a large position


@pytest.mark.parametrize("numbers, mult", [(True, 1.0), (False, 1.5)])
def test_a_halted_company_without_us_quarterly_numbers_is_shorted_one_step_larger(world, monkeypatch, numbers, mult):
    from tradebot import cash
    monkeypatch.setattr(scan, "halts", lambda d: {"SLOW"})
    monkeypatch.setattr(borrow, "table", lambda: {"SLOW": (8.0, 9000)})
    monkeypatch.setattr(cash, "look", lambda t: {"left": 1.0} if numbers else None)
    old = scan._cfg
    monkeypatch.setattr(scan, "_cfg", lambda kind="doubled": old(kind) | {"exits": {"stop_pct": 50, "risk_multiplier": 1.0}, "no_numbers_risk_multiplier": 1.5})
    assert len(scan.run()) == 1
    with db.session() as s:
        t = s.scalars(db.select(db.Thesis)).one()
        assert t.meta["exits"] == {"stop_pct": 50, "risk_multiplier": mult} and ("no US quarterly numbers" in t.evidence[0]["note"]) != numbers
