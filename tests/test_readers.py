import datetime as dt

import pytest

from tradebot import db, readers


def rd(cid="R1", **k):
    return readers.Read(**(dict(id=cid, theme="single company", driver="d", direction="long", p_beat_5d=.6, exp_move_5d_pct=6, falsifier="f",
                                trade=True, conviction=2, horizon_sessions=8, already_priced="partly", why="w") | k))


BIG, TINY = dict(ticker="X", price_usd=50, dv=1e8), dict(ticker="X", price_usd=2, dv=3e6)


def test_both_readers_must_trade_the_same_way():
    assert readers.agreed(rd(), rd(), BIG)[0]
    assert not readers.agreed(rd(), rd(trade=False), BIG)[0]
    assert not readers.agreed(rd(), rd(direction="short"), BIG)[0]
    assert not readers.agreed(rd(), None, BIG)[0]


def test_stocks_that_cannot_be_borrowed_are_not_shorted():
    s = rd(direction="short")
    assert readers.agreed(s, s, BIG)[0] and not readers.agreed(s, s, TINY)[0]
    assert readers.agreed(rd(), rd(), TINY)[0]        # buying them is possible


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
        assert [x.ticker for x in t] == ["AAA"] and t[0].tier == "small" and made == [t[0].id] and t[0].kill_criteria == ["f", "f"] and t[0].meta["time_stop_days"] == 5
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
    monkeypatch.setattr(newshares, "check", lambda tk, at, floors: asked.append(tk) or (None if tk == "LATE" else {"wild": tk != "CALM"}))
    monkeypatch.setattr(scan, "flag", lambda tk: "halted" if tk == "RULE" else None)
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
