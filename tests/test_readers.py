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


def test_results_filings_are_read_first_even_without_a_flag(desk, monkeypatch):
    with db.session() as s:
        s.add(db.Item(source="sec/8-K", source_tier=1, external_id="r", title="8-K - Res (RES)", text="RELEASE: sales up", triaged=True, triage={},
                      observed_at=readers.utcnow(), meta={"ticker": "RES", "items": ["2.02", "9.01"]}))
        s.add(db.Item(source="sec/8-K", source_tier=1, external_id="o", title="8-K - Oth (OTH)", text="x", triaged=True, triage={},
                      observed_at=readers.utcnow(), meta={"ticker": "OTH", "items": ["5.02"]}))
    pool = [tk for _, tk in readers._pool(10)]
    assert pool[0] == "RES" and "OTH" not in pool and "AAA" in pool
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
