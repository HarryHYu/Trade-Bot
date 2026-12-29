import datetime as dt

import pytest

from tradebot import borrow, db, readers


def rd(cid="R1", **k):
    return readers.Read(**(dict(id=cid, theme="single company", driver="d", direction="long", p_beat_5d=.6, exp_move_5d_pct=6, falsifier="f",
                                trade=True, conviction=2, horizon_sessions=8, already_priced="partly", why="w", should_happen="Hestia files an amended 13D naming directors", by_date="2027-01-15", p_happens=.5,
                                reason_fails_if="Hestia sells its stake") | k))


THIN = dict(min_price=2, min_dollar_volume_usd=3e6, max_borrow_fee_pct=20, min_available=100_000, size=.5)
BIG, TINY = dict(ticker="X", price_usd=50, dv=1e8), dict(ticker="X", price_usd=2, dv=3e6)


def test_both_readers_must_trade_the_same_way():
    assert readers.agreed(rd(), rd(), BIG)[0]
    assert not readers.agreed(rd(), rd(trade=False), BIG)[0]
    assert not readers.agreed(rd(), rd(direction="short"), BIG)[0]
    assert not readers.agreed(rd(), None, BIG)[0]


def test_a_cheap_share_is_shorted_only_when_the_real_list_lends_it_cheaply(monkeypatch):
    s, lent = rd(direction="short"), {"v": (1.5, 3_700_000)}
    monkeypatch.setattr(borrow, "look", lambda tk: lent["v"])
    assert readers.agreed(s, s, BIG)[0] and readers.agreed(s, s, TINY)[0]
    for v, why in (((152.0, 150_000), "borrowing costs 152% a year"), ((5.0, 400), "only 400 shares"), ((0.0, 0), "only 0 shares"), (None, "no list")):
        lent["v"] = v
        ok, said = readers.agreed(s, s, TINY)
        assert not ok and why in said and readers.agreed(s, s, BIG)[0]
        assert readers.agreed(rd(), rd(), TINY)[0]    # buying them is possible
    lent["v"] = (1.5, 3_700_000)
    for odd in (dict(price_usd=1.9), dict(dv=2.9e6), dict(ticker="ABC.AX")):
        assert not readers.agreed(s, s, TINY | odd)[0]


def test_a_thin_short_is_half_as_large_and_falls_away_when_the_loan_gets_dear():
    was = {"stop_atr_mult": 3.5, "risk_multiplier": 1.0}
    assert readers.terms("long", TINY, was) == readers.terms("short", BIG, was) == {"exits": was}
    t = readers.terms("short", TINY, was)
    assert t["exits"] == {"stop_atr_mult": 3.5, "risk_multiplier": .5} and t["max_borrow_fee_pct"] == 20 and was["risk_multiplier"] == 1.0
    assert readers.terms("short", TINY, {"risk_multiplier": .5})["exits"]["risk_multiplier"] == .25


@pytest.fixture
def desk(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/r.db")
    with db.session() as s:
        for i, tk in enumerate(["AAA", "BBB", "AAA", "CCC"]):
            it = db.Item(source="news/x", source_tier=2, external_id=f"i{i}", title=f"t{i}", text="body", triaged=True, triage={"direction": "up"})
            s.add(it)
            s.flush()
            s.add(db.Lead(item_id=it.id, tickers=[tk], theme=f"idea {i}", signal_kind="official", priority=.9 - i / 10, urgency="soon", summary="s"))
    monkeypatch.setattr(readers, "_cfg", lambda: {"enabled": True, "max_per_run": 10, "max_per_day": 3, "batch": 6, "dedupe_days": 5,
                                                  "short_min_price": 5, "short_min_dollar_volume_usd": 2e7})
    monkeypatch.setattr(readers.budget, "left", lambda g=None: 5.0)
    monkeypatch.setattr(readers, "_backdrop", lambda: "Market backdrop: flat")
    monkeypatch.setattr(readers, "packet", lambda cid, tk, lead, item: None if tk == "CCC" else (f"CASE {cid} {tk}", dict(BIG, ticker=tk)))
    from tradebot import ledger, recorder
    log = {"calls": [], "rejects": []}
    monkeypatch.setattr(ledger, "reject", lambda tk, d, stage, why, idea, **k: log["rejects"].append((tk, stage)))
    monkeypatch.setattr(recorder, "on_thesis", lambda tid: None)

    class C:
        def parse(self, purpose, model, system, user, schema, **k):
            log["calls"].append((purpose, user))
            ids = [w.split()[1] for w in user.split("CASE")[1:] for w in ["x" + w]]
            return schema(cases=[rd(i, trade=not (purpose == "reader_b" and "BBB" in user.split(f"CASE {i}")[1][:5])) for i in ids])
    monkeypatch.setattr(readers, "claude", lambda: C())
    return log


def test_each_idea_is_read_twice_and_only_agreement_becomes_a_thesis(desk):
    made = readers.run()
    with db.session() as s:
        t = s.scalars(db.select(db.Thesis)).all()
        assert [x.ticker for x in t] == ["AAA"] and t[0].tier == "small" and made == [t[0].id] and t[0].kill_criteria == ["Hestia sells its stake"] * 2 and t[0].meta["claim"]["should"].startswith("Hestia files") and t[0].meta["claim"]["by"] == "2027-01-15" and t[0].meta["time_stop_days"] == 5
        assert t[0].meta["no_prediction"]                                           # the scoreboard judges these chances, not the ledger
        assert [d.payload["thesis"] for d in s.scalars(db.select(db.Decision).where(db.Decision.kind == "read_twice").order_by(db.Decision.id))] == [t[0].id, None]
    assert desk["rejects"] == [("BBB", "readers")]                                  # the other one is still paper-tracked
    a, b = (next(u for p, u in desk["calls"] if p == f"reader_{x}") for x in "ab")
    assert a.index("AAA") < a.index("BBB") and b.index("BBB") < b.index("AAA")      # independent order
    n = len(desk["calls"])
    assert readers.run() == [] and len(desk["calls"]) == n                          # nothing is paid for twice


def test_packet_hides_todays_unfinished_session(monkeypatch):
    now = readers.utcnow()
    b = [dict(t=now - dt.timedelta(days=1), c=1), dict(t=now, c=2)]
    from tradebot import simbroker
    monkeypatch.setattr(simbroker, "market_open", lambda s: True)
    assert len(readers._done(b, "X")) == 1
    monkeypatch.setattr(simbroker, "market_open", lambda s: False)
    assert len(readers._done(b, "X")) == 2


def test_results_filings_are_read_without_a_flag_but_get_no_head_start(desk, monkeypatch):
    with db.session() as s:
        s.add(db.Item(source="sec/8-K", source_tier=1, external_id="r", title="8-K - Res (RES)", text="RELEASE: sales up", triaged=True, triage={},
                      observed_at=readers.utcnow(), meta={"ticker": "RES", "items": ["2.02", "9.01"]}))
        s.add(db.Item(source="sec/8-K", source_tier=1, external_id="o", title="8-K - Oth (OTH)", text="x", triaged=True, triage={},
                      observed_at=readers.utcnow(), meta={"ticker": "OTH", "items": ["5.02"]}))
    pool = [tk for _, tk in readers._pool(10)]
    assert pool.index("AAA") < pool.index("RES") and "OTH" not in pool
    readers._pool(10)
    with db.session() as s:
        assert len(s.scalars(db.select(db.Lead).where(db.Lead.signal_kind == "results")).all()) == 1   # one lead per filing


def test_a_failed_read_is_retried_and_then_uses_the_ordinary_model(desk, monkeypatch):
    models = []
    good = readers.claude()

    class Flaky:
        def parse(self, purpose, model, *a, **k):
            models.append(model)
            if model == "claude-opus-5-6":
                raise ValueError("cut-off JSON")
            return good.parse(purpose, model, *a, **k)
    monkeypatch.setattr(readers, "claude", lambda: Flaky())
    readers.run()
    assert models.count("claude-opus-5-6") == 4 and models.count(readers.get_settings().research_model) == 2
    with db.session() as s:
        assert all(d.payload["a"] and d.payload["b"] for d in s.scalars(db.select(db.Decision).where(db.Decision.kind == "read_twice")))


def test_reader_trades_are_held_for_five_sessions_not_stopped_by_noise():
    import datetime as dt
    from tradebot import risk
    from tradebot.config import load_yaml
    st = load_yaml("strategy.yaml")
    ex = st["readers"]["exits"]
    bars = [dict(h=102, l=98, c=100)] * 30                                   # a stock that moves 4% a day
    a, b = risk.size("small", "long", 100, 10_000, bars, 5), risk.size("small", "long", 100, 10_000, bars, 5, ex)
    assert round(a.stop) == 94 and round(b.stop) == 86 and b.qty < a.qty and b.risk_usd <= 50   # smaller position, within the 0.5% limit
    now = dt.datetime(2026, 12, 24)
    r = 100 - b.stop
    k = dict(now=now, thesis_alive=True, st=st | ex, r=r)
    assert risk.exit_decision("buy", 100, b.stop, b.take_profit, 130, 101, hold_until=now + dt.timedelta(days=1), **k)[0] is None
    assert risk.exit_decision("buy", 100, b.stop, b.take_profit, 130, 128, hold_until=now, **k)[0] == "time_stop"    # winners too
    assert risk.exit_decision("buy", 100, b.stop, b.take_profit, 100, 85, hold_until=now, **k)[0] == "stop"


def test_a_number_out_of_range_does_not_lose_the_batch():
    r = rd(p_beat_5d=.45, conviction=9, horizon_sessions=0, exp_move_5d_pct=-3)
    assert (r.p_beat_5d, r.conviction, r.horizon_sessions, r.exp_move_5d_pct) == (.5, 5, 1, 0)


def test_failures_do_not_use_up_an_idea(desk, monkeypatch):
    ok = readers.packet

    def broken(cid, tk, lead, item):
        raise TimeoutError
    monkeypatch.setattr(readers, "packet", broken)
    readers.run()
    assert {tk for _, tk in readers._pool(10)} == {"AAA", "BBB", "CCC"}          # price look-ups failed: nothing was read
    monkeypatch.setattr(readers, "packet", ok)

    class Down:
        def parse(self, *a, **k):
            raise RuntimeError("API down")
    monkeypatch.setattr(readers, "claude", lambda: Down())
    readers.run()
    assert {tk for _, tk in readers._pool(10)} == {"AAA", "BBB"}                 # CCC really cannot be traded


def test_only_live_positions_and_recent_reads_keep_a_name_out(desk):
    with db.session() as s:
        t = db.Thesis(ticker="AAA", driver="d", mechanism="m", direction="long", probability=.6, expected_move_pct=5, horizon_days=7, tier="small",
                      checks=[], summary="s")
        s.add(t)
        s.flush()
        p = db.Proposal(thesis_id=t.id, symbol="AAA", side="buy", qty=1, entry_ref_price=1, notional=1, rationale="", state="filled",
                        client_order_id="x", expires_at=readers.utcnow())
        s.add(p)
        s.flush()
        pid = p.id
    names = lambda: {tk for _, tk in readers._pool(10)}
    assert "AAA" not in names()
    with db.session() as s:
        s.get(db.Proposal, pid).state = "closed"
    assert "AAA" in names()                                                       # the thesis is still open, the trade is not
    readers._mark_seen(["BBB"])
    assert "BBB" not in names()
    with db.session() as s:
        s.add(db.Item(source="sec/8-K", source_tier=1, external_id="n", title="8-K", text="RELEASE", triaged=True, triage={},
                      observed_at=readers.utcnow() + dt.timedelta(seconds=5), meta={"ticker": "BBB", "items": ["2.02"]}))
    assert "BBB" in names()                                                       # new results reopen it


def test_filings_of_volatile_stocks_go_first_a_few_a_run(desk, monkeypatch):
    from tradebot import newshares, scan
    readers._calm.clear()
    with db.session() as s:
        for i, (tk, src, nov) in enumerate((("WILD", "sec/8-K", .2), ("WILD", "sec/8-K", .3), ("RULE", "sec/8-K", .9), ("CALM", "sec/6-K", .8), ("LATE", "sec/6-K", .8), ("WIL2", "sec/6-K", .1),
                                            ("WIL3", "sec/6-K", .05), ("BODY", "sec/8-K", .9), ("FORM", "sec/4", .9))):
            s.add(db.Item(source=src, source_tier=1, external_id=f"w{i}", title=f"w{i}", text="" if tk == "BODY" else "body", triaged=True, meta={"ticker": tk, "items": ["1.01"]},
                          triage={"novelty": nov, "materiality": 1, "driver": "a contract", "reason": "r"}))
    asked = []
    monkeypatch.setattr(newshares, "check", lambda tk, at, floors: asked.append(tk) or (None if tk == "LATE" else {"wild": tk != "CALM", "price": 20.0, "dv": 9e7}))
    monkeypatch.setattr(scan, "flag", lambda tk, shorted=False: "halted" if tk == "RULE" else None)
    monkeypatch.setattr(newshares, "flag", lambda tk: None)
    cfg = readers._cfg() | {"max_per_day": 10, "wild_per_run": 2}
    monkeypatch.setattr(readers, "_cfg", lambda: cfg)
    pool = readers._pool(5)
    assert [t for _, t in pool][:3] == ["WILD", "WIL2", "AAA"] and sorted(asked) == ["CALM", "LATE", "RULE", "WIL2", "WIL3", "WILD"]
    with db.session() as s:
        ld = s.get(db.Lead, pool[0][0])
        assert s.get(db.Item, ld.item_id).title == "w1" and ld.theme == "a contract"      # the more interesting of its two filings
    readers._pool(5)
    assert asked.count("CALM") == 1                                                       # a calm stock is looked up once a day
    assert [t for _, t in readers._pool(1)][0] == "WILD" and [t for _, t in readers._pool(5)].count("WILD") == 1


def test_cheap_shares_that_are_lent_fill_the_places_the_liquid_ones_leave(desk, monkeypatch):
    from tradebot import newshares, scan
    readers._calm.clear()
    with db.session() as s:
        for i, (tk, nov) in enumerate((("LENT", .9), ("DEAR", .8), ("NONE", .8), ("PENN", .8), ("WILD", .1))):
            s.add(db.Item(source="sec/8-K", source_tier=1, external_id=f"w{i}", title=f"w{i}", text="body", triaged=True, meta={"ticker": tk, "items": ["8.01"]}, triage={"novelty": nov, "materiality": 1}))
    floors = []
    monkeypatch.setattr(newshares, "check", lambda tk, at, low: floors.append(low) or {"wild": True, "price": {"WILD": 30.0, "PENN": 1.2}.get(tk, 4.0), "dv": 9e7 if tk == "WILD" else 6e6})
    monkeypatch.setattr(scan, "flag", lambda tk, shorted=False: None)
    monkeypatch.setattr(newshares, "flag", lambda tk: None)
    monkeypatch.setattr(borrow, "look", lambda tk: {"LENT": (2.0, 500_000), "DEAR": (80.0, 500_000), "PENN": (2.0, 500_000)}.get(tk, (0.0, 0)))
    cfg = readers._cfg() | {"max_per_day": 10, "wild_per_run": 2, "thin_shorts": THIN}
    monkeypatch.setattr(readers, "_cfg", lambda: cfg)
    assert [t for _, t in readers._pool(5)][:3] == ["WILD", "LENT", "AAA"] and set(floors) == {(4.0, 3e6, 2)}
    lane = lambda room: [t for _, t in readers._wild(readers.utcnow() - dt.timedelta(hours=26), set(), room)]
    assert lane(1) == ["WILD"] and lane(6) == ["WILD", "LENT"]                              # the liquid ones come first, the unlent ones not at all
    cfg["thin_shorts"] = {}
    assert lane(6) == ["WILD"]


def test_headlines_about_jumpy_shares_have_their_own_places_behind_the_filings(desk, monkeypatch):
    from tradebot import newshares, scan
    readers._calm.clear()
    say = lambda tk, nov, kind="official", driver="a fine": {"novelty": nov, "materiality": 1, "tickers": [tk] if tk else [], "kind": kind, "driver": driver}
    with db.session() as s:
        s.add(db.Item(source="sec/8-K", source_tier=1, external_id="f", title="f", text="body", triaged=True, meta={"ticker": "FILE", "items": ["8.01"]}, triage=say("FILE", .1)))
        for i, (src, t) in enumerate((("news/x", say("NEWA", .1)), ("news/x", say("NEWA", .5)), ("gnews-oil", say("NEWB", .4)), ("news/x", say("QUIE", .02)), ("news/x", say("ADVE", .9, "recap_or_promo")), ("news/x", say("EMPT", .9, driver="")),
                                      ("reddit/x", say("REDD", .9)), ("notices/HK", say("NOTE", .9)), ("news/x", say("2513.HK", .9)), ("news/x", say("", .9)), ("news/x", say("CALM", .9)), ("news/x", say("FILE", .9)), ("news/x", say("NEWC", .3)))):
            s.add(db.Item(source=src, source_tier=2, external_id=f"n{i}", title=f"n{i}", text="", triaged=True, meta={}, triage=t))
    asked = []
    monkeypatch.setattr(newshares, "check", lambda tk, at, low: asked.append(tk) or {"wild": tk != "CALM", "price": 20.0, "dv": 9e7})
    monkeypatch.setattr(scan, "flag", lambda tk, shorted=False: None)
    monkeypatch.setattr(newshares, "flag", lambda tk: None)
    cfg = readers._cfg() | {"max_per_day": 10, "wild_per_run": 2, "wild_news_per_run": 2}
    monkeypatch.setattr(readers, "_cfg", lambda: cfg)
    pool = readers._pool(5)
    assert [t for _, t in pool][:4] == ["FILE", "NEWA", "NEWB", "AAA"] and sorted(asked) == ["CALM", "FILE", "NEWA", "NEWB", "NEWC"]
    with db.session() as s:
        ld = s.get(db.Lead, pool[1][0])
        assert s.get(db.Item, ld.item_id).title == "n1" and ld.tickers == ["NEWA"] and ld.theme == "a fine"      # the weightier of its two stories
    assert [t for _, t in readers._pool(2)][:2] == ["FILE", "NEWA"] and [t for _, t in readers._pool(1)][0] == "FILE"      # never more than there is room for
    cfg["wild_news_per_run"] = 0
    assert [t for _, t in readers._pool(5)][:2] == ["FILE", "AAA"]


def _on_file():
    with db.session() as s:
        return [d.payload["ticker"] for d in s.scalars(db.select(db.Decision).where(db.Decision.kind == "read_twice").order_by(db.Decision.id))]


def test_a_restart_in_the_middle_loses_no_read_and_no_order(desk, monkeypatch):
    from tradebot import recorder
    monkeypatch.setattr(readers, "utcnow", lambda: dt.datetime(2026, 12, 24, 7, 30))
    with db.session() as s:
        for x in s.scalars(db.select(db.Lead)):
            x.created_at = dt.datetime(2026, 12, 24, 6)

    def killed(tid):
        raise SystemExit
    monkeypatch.setattr(recorder, "on_thesis", killed)
    with pytest.raises(SystemExit):
        readers.run()
    assert _on_file() == ["AAA", "BBB"]                                              # everything that was paid for
    with db.session() as s:
        s.get(db.Thesis, 1).opened_at = dt.datetime(2026, 12, 24, 7, 29)
    n = len(desk["calls"])
    monkeypatch.setattr(readers, "_STARTED", dt.datetime(2026, 12, 24, 7, 28))
    assert not readers.overdue()                                                     # still this process: the job is making the order
    monkeypatch.setattr(readers, "_STARTED", dt.datetime(2026, 12, 24, 7, 30))
    assert readers.overdue() and readers.run() == [1] and len(desk["calls"]) == n    # only its order is still to be made
    with db.session() as s:
        s.add(db.Proposal(thesis_id=1, symbol="AAA", side="buy", qty=1, entry_ref_price=1, notional=1, state="approved", client_order_id="x"))
    assert not readers.overdue()


def test_one_odd_case_does_not_cost_the_others(desk, monkeypatch):
    real = readers.agreed
    monkeypatch.setattr(readers, "agreed", lambda a, b, info: real(a, b, info) if info["ticker"] != "AAA" else 1 / 0)
    from tradebot import ledger
    monkeypatch.setattr(ledger, "reject", lambda *a, **k: 1 / 0)
    readers.run()
    assert _on_file() == ["BBB"] and [tk for _, tk in readers._pool(10)] == ["AAA"]  # the odd one may be read again


def test_an_idea_only_one_reader_answered_is_not_read_twice(desk, monkeypatch):
    good = readers.claude()

    class Half:
        def parse(self, purpose, *a, **k):
            if purpose == "reader_b":
                raise RuntimeError("API down")
            return good.parse(purpose, *a, **k)
    monkeypatch.setattr(readers, "claude", lambda: Half())
    assert readers.run() == [] and _on_file() == [] and desk["rejects"] == [] and {tk for _, tk in readers._pool(10)} == {"AAA", "BBB"}


def test_a_run_missed_by_a_restart_is_overdue_for_ninety_minutes(desk, monkeypatch):
    clock = [None]
    monkeypatch.setattr(readers, "utcnow", lambda: clock[0])

    def at(day, hour, minute):
        clock[0] = dt.datetime(2026, *day, hour, minute)
        return readers.overdue()
    assert [at((12, 24), *t) for t in ((7, 24), (7, 25), (8, 55), (8, 56), (13, 40), (22, 0), (23, 30))] == [False, True, True, False, True, True, False]
    assert at((7, 1), 6, 30) and not at((7, 1), 7, 56)                               # New York summer time
    at((12, 24), 7, 40)
    readers._finished()
    assert not at((12, 24), 8, 0) and at((12, 24), 13, 45)
    with readers._busy:
        assert not readers.overdue() and readers.run() == []                         # one run at a time


def test_with_the_api_down_the_run_stays_overdue(desk, monkeypatch):
    class Down:
        def parse(self, *a, **k):
            raise RuntimeError("API down")
    monkeypatch.setattr(readers, "_missed", lambda: True)
    monkeypatch.setattr(readers, "claude", lambda: Down())
    readers.run()
    with db.session() as s:
        assert db.kv_get(s, "readers_done") == ""


def test_a_find_about_a_new_listing_is_read_but_stays_out_of_the_readers_test(monkeypatch):
    from tradebot import market, simbroker
    day = db.utcnow() - dt.timedelta(days=1)
    b = lambda n: [{"t": day - dt.timedelta(days=n - k), "o": 50, "h": 51, "l": 49, "c": 50.0 + k % 3, "v": 1e6} for k in range(n)]
    n = {"n": 40}
    monkeypatch.setattr(market, "bars", lambda s, r="1y", i="1d": b(n["n"]))
    monkeypatch.setattr(market, "name", lambda s: "Vylor Inc.")
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.0)
    monkeypatch.setattr(readers, "_done", lambda x, s: x)
    monkeypatch.setattr(readers, "_headlines", lambda *a: [])
    monkeypatch.setattr(readers, "_cfg", lambda: {"min_dollar_volume_usd": 2e6})
    rows, info = readers.quote("VYLR")
    assert info["sessions"] == 40 and "first traded 40 sessions ago at 50; range since 50-52" in "\n".join(readers.tape("VYLR", "Vylor Inc.", rows, info))
    assert readers.packet("1", "VYLR", None, None) is None
    n["n"] = 21
    assert readers.quote("VYLR") is None
    n["n"] = 90
    assert "60d +0.0%; 1y range" in "\n".join(readers.tape("VYLR", "Vylor Inc.", *readers.quote("VYLR")))


@pytest.mark.parametrize("text, only", [
    ("The stock fails to reclaim 27.5 by early January, or closes below 25.5 on heavy volume.", True),
    ("A close below $23.50.", True), ("Shares fall 10% within two weeks", True), ("The stock rebounds as tax selling ends", True), ("Wrong if it closes below $4.56, showing the gain is gone.", True),
    ("Engine publishes a letter or nominees and the stock holds above 33; wrong if it closes back below 31.5 without news.", False),
    ("A close below 9.2, or a new equity or convertible raise, would show financing worries still dominate.", False),
    ("HealthSpan raises or the bid is declared superior (right); UnitedHealth withdraws or the committee rejects it on antitrust risk (wrong).", False),
    ("CartonCo says it has a second supplier", False), ("Beijing extends the export truce or eases controls", False),
    ("The company reports at least 40,000 ounces for the fourth quarter by 20 January", False), ("Hestia files an amended 13D naming directors", False)])
def test_a_share_price_is_no_event(text, only):
    assert readers.price_only(text) is only


def test_what_we_promised_is_an_event_of_a_reader_on_the_same_side():
    price, event = dict(should_happen="The stock closes above $5.33 by mid-January", p_happens=.8), dict(should_happen="Hestia files an amended 13D naming directors", p_happens=.4)
    assert readers.claim(rd(**event), rd(**price)) == dict(should=event["should_happen"], by="2027-01-15", p_happens=.4)           # the .8 belongs to a share price
    assert readers.claim(rd(**price), rd(**event))["should"] == event["should_happen"]
    assert readers.claim(rd(**price), rd(direction="short", **event)) == {} == readers.claim(rd(**price), rd(**price))
    assert readers.claim(rd(**event), rd(direction="short", **event))["p_happens"] == .4 and rd(p_happens=62).p_happens == .62


def test_the_promise_is_asked_after_the_verdict():
    names = list(readers.Read.model_fields)
    assert names.index("why") < names.index("should_happen") and set(names[names.index("why") + 1:]) == {"should_happen", "by_date", "p_happens", "reason_fails_if"}


@pytest.mark.parametrize("text, nothing", [
    ("Hyliion announces no binding, dollar-quantified order worth at least $10M in any press release or 8-K.", True),
    ("No Eikon director reports an open-market purchase on Form 4 AND no new positive clinical data is released.", True),
    ("Fermi names no customer and discloses a new convertible bond in an 8-K.", False), ("The company does not file its late report by 15 January", False),
    ("Norsk Hydro cuts output at two plants", False), ("Hestia files an amended 13D naming directors", False)])
def test_that_nothing_happens_is_no_promise(text, nothing):
    assert readers.no_event(text) is nothing
    assert (readers.claim(rd(should_happen=text), rd(should_happen=text)) == {}) is nothing


def test_a_stake_in_per_cent_is_no_share_price():
    from tradebot.readers import price_only
    for t in ("Engine holds over 10% of the company", "Saba raises its stake above 6%", "A new 13D shows Hestia holding above 8%"):
        assert not price_only(t)
    for t in ("The stock holds above $5", "The share falls 5% in the week", "Shares fall more than 5% of their value"):
        assert price_only(t)
