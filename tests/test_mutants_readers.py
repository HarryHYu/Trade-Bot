"""Mistakes in readers.py that no test noticed (mutation testing, 29 December 2026). Each test says what would have gone wrong."""
import datetime as dt

import pytest
from test_readers import THIN, TINY, desk, rd  # noqa: F401  (desk is the fixture)

from tradebot import borrow, db, market, newshares, readers, scan, simbroker


def bars(price=20.0, vol=1e6, n=80, move=.0, last=None):
    now = dt.datetime(2026, 12, 23, 14, 30)
    b = [dict(t=now - dt.timedelta(days=n - 1 - i), o=price, h=price * 1.01, l=price * .99, c=price * (1 + move * (i % 2)), v=vol) for i in range(n)]
    return b


@pytest.fixture
def shut(monkeypatch):
    monkeypatch.setattr(simbroker, "market_open", lambda s=None, now=None: False)
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.0)
    w = {}
    monkeypatch.setattr(market, "bars", lambda s, r="1y", i="1d": w[s])
    return w


def test_what_cannot_be_traded_sensibly_is_not_read(shut, monkeypatch):
    """Turnover and price are floors in DOLLARS. In yen every share would look large, in Hong Kong dollars every cheap one dear enough."""
    q = lambda tk, **k: (shut.update({tk: bars(**k)}), readers.quote(tk))[1]
    assert q("A", vol=1.1e5)[1]["dv"] == pytest.approx(2.2e6) and q("A", vol=.9e5) is None
    assert q("A", price=.9, vol=1e8) is None and q("A.AX", price=.9, vol=1e8) and q("A", n=22) and q("A", n=21) is None
    assert q("A", move=.04)[1]["swing"] == pytest.approx(4, abs=.1)                                       # in per cent: the scoreboard and the size read it
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: .01)
    assert q("A.T", price=2000, vol=9e4) is None and q("A.T", price=90, vol=1e8)[1]["cheap"]
    k = q("A.T", price=2000, vol=1.1e5)[1]
    assert (k["price_usd"], k["dv"]) == (pytest.approx(20), pytest.approx(2.2e6))


def test_the_session_of_the_day_is_dropped_only_while_it_runs(monkeypatch):
    """With the market open but no bar of the day yet, dropping the last one would leave out yesterday."""
    monkeypatch.setattr(readers, "utcnow", lambda: dt.datetime(2026, 12, 23, 15, 0))
    monkeypatch.setattr(simbroker, "market_open", lambda s=None, now=None: True)
    b = bars()
    assert len(readers._done(b, "XYZ")) == 79 and len(readers._done(b[:-1], "XYZ")) == 79
    monkeypatch.setattr(simbroker, "market_open", lambda s=None, now=None: False)
    assert len(readers._done(b, "XYZ")) == 80


def test_the_packet_says_which_way_the_first_reader_leaned_and_needs_three_months(shut, monkeypatch):
    """The live test was fixed with three months of prices; and "up" told to the readers as "short" would turn their view."""
    monkeypatch.setattr(market, "name", lambda tk: "Name Inc")
    monkeypatch.setattr(readers, "tape", lambda *a: [])
    lead = db.Lead(theme="t", summary="s", created_at=dt.datetime(2026, 12, 23))
    said = lambda way: readers.packet("R1", "A", lead, db.Item(source="x", title="t", text="b", triage={"direction": way}))
    shut["A"] = bars(n=61)
    assert "their lean: long" in said("up")[0] and "their lean: short" in said("down")[0] and "their lean: none" in said(None)[0]
    shut["A"] = bars(n=60)
    assert said("up") is None


def test_the_floors_of_a_thin_short_one_by_one(monkeypatch):
    """Each of price, trade and shares to borrow stops the short alone. A cheap share with much trade is thin, and so is a dear one with little."""
    monkeypatch.setattr(readers, "_cfg", lambda: {"short_min_price": 5, "short_min_dollar_volume_usd": 2e7, "thin_shorts": THIN})
    monkeypatch.setattr(borrow, "look", lambda tk: (19.0, 100_000))
    s, info = rd(direction="short"), lambda price, dv, tk="X": dict(ticker=tk, price_usd=price, dv=dv)
    ok = lambda *a: readers.agreed(s, s, info(*a))
    assert ok(3, 5e7)[0] and ok(50, 4e6)[0]
    assert not ok(1.9, 5e7)[0] and not ok(50, 2.9e6)[0] and "outside the US" in ok(3, 5e7, "X.L")[1]
    monkeypatch.setattr(borrow, "look", lambda tk: (19.0, 99_999))
    assert "99,999 shares" in ok(3, 5e7)[1] and "99,999" in ok(50, 4e6)[1] and ok(50, 5e7)[0]
    monkeypatch.setattr(borrow, "look", lambda tk: (21.0, 10**6))
    assert "21% a year" in ok(3, 5e7)[1]


def test_the_order_of_two_readers_is_their_mean_and_carries_its_terms(desk, monkeypatch):
    """Direction, chance, move, days, exits and the loan's limits: what the order is made from. Until now a short was never followed from the reads to the idea."""
    cfg = readers._cfg() | {"thin_shorts": THIN, "exits": {"stop_atr_mult": 3.5, "risk_multiplier": 1.0}, "time_stop_days": 6}
    monkeypatch.setattr(readers, "_cfg", lambda: cfg)
    monkeypatch.setattr(readers, "packet", lambda cid, tk, lead, item: (f"CASE {cid} {tk}", dict(TINY, ticker=tk, swing=7.5)) if tk == "AAA" else None)
    monkeypatch.setattr(borrow, "look", lambda tk: (1.5, 10**6))

    class C:
        def parse(self, purpose, model, system, user, schema, **k):
            b = purpose == "reader_b"
            return schema(cases=[rd(user.split()[1], direction="short", p_beat_5d=.7 if b else .6, exp_move_5d_pct=10 if b else 6, horizon_sessions=15 if b else 8)])
    monkeypatch.setattr(readers, "claude", lambda: C())
    assert len(readers.run()) == 1
    with db.session() as s:
        t = s.scalars(db.select(db.Thesis)).one()
        used = db.kv_get(s, f"readers_used:{readers.utcnow():%Y-%m-%d}")
    assert (t.direction, t.probability, t.expected_move_pct, t.horizon_days, t.tier) == ("short", pytest.approx(.65), 8, 21, "small")
    assert t.meta["enter"] == "next_open" and t.meta["time_stop_days"] == 6 and t.meta["swing"] == 7.5
    assert t.meta["exits"] == {"stop_atr_mult": 3.5, "risk_multiplier": .5} and (t.meta["max_borrow_fee_pct"], t.meta["min_available"]) == (20, 100_000)
    assert used == "1"


def test_the_days_allowance_and_the_months_money_are_kept(desk, monkeypatch):
    """Every read costs money: neither a second run on the same day nor one with an empty budget may start again from nothing."""
    monkeypatch.setattr(readers.budget, "left", lambda g=None: 0.0)
    assert readers.run() == [] and desk["calls"] == []
    monkeypatch.setattr(readers.budget, "left", lambda g=None: 5.0)
    cfg = readers._cfg() | {"max_per_day": 1}
    monkeypatch.setattr(readers, "_cfg", lambda: cfg)
    readers.run()
    n = len(desk["calls"])
    assert n == 2 and all("BBB" not in u for _, u in desk["calls"])
    readers.run()
    assert len(desk["calls"]) == n


def test_a_share_read_ten_days_ago_is_read_again(desk):
    """The marks are kept for thirty days, but only five of them count."""
    with db.session() as s:
        db.kv_set(s, "readers_seen", readers.json.dumps({"AAA": (readers.utcnow() - dt.timedelta(days=10)).isoformat(), "BBB": (readers.utcnow() - dt.timedelta(days=4)).isoformat()}))
    assert {tk for _, tk in readers._pool(10)} == {"AAA", "CCC"}


def test_only_a_few_places_a_run_go_to_the_wild_ones_and_none_to_a_rules_share(desk, monkeypatch):
    """wild_per_run keeps places for the other ideas; and a share the new-shares rule shorts must not be bought or shorted a second time."""
    readers._calm.clear()
    with db.session() as s:
        for i, tk in enumerate(("W1", "W2", "W3")):
            s.add(db.Item(source="sec/8-K", source_tier=1, external_id=f"w{i}", title=f"w{i}", text="body", triaged=True, meta={"ticker": tk, "items": ["1.01"]}, triage={"novelty": .9 - i / 10, "materiality": 1}))
    monkeypatch.setattr(newshares, "check", lambda tk, at, floors: {"wild": True, "price": 20.0, "dv": 9e7})
    monkeypatch.setattr(scan, "flag", lambda tk, shorted=False: None)
    monkeypatch.setattr(newshares, "flag", lambda tk: "new shares" if tk == "W1" else None)
    cfg = readers._cfg() | {"max_per_day": 10, "wild_per_run": 1}
    monkeypatch.setattr(readers, "_cfg", lambda: cfg)
    assert [tk for _, tk in readers._pool(10)] == ["W2", "AAA", "BBB", "CCC"]


def test_headlines_about_a_share_we_hold_or_have_just_read_take_no_place(desk, monkeypatch):
    """The places for headlines ask what is held and what was read for themselves: without that the same story would be read, and paid for, at every run, and a share we hold bought a second time."""
    readers._calm.clear()
    with db.session() as s:
        for i, tk in enumerate(("HELD", "READ", "FREE")):
            s.add(db.Item(source="news/x", source_tier=1, external_id=f"n{i}", title=f"n{i}", text="body", triaged=True, triage={"novelty": .9, "materiality": 1, "kind": "official", "driver": "a contract", "tickers": [tk]}))
        s.add(db.Proposal(symbol="HELD", side="buy", qty=1, entry_ref_price=6, notional=6, state="filled", client_order_id="x"))
    readers._mark_seen(["READ"])
    monkeypatch.setattr(newshares, "check", lambda tk, at, floors: {"wild": True, "price": 20.0, "dv": 9e7})
    monkeypatch.setattr(scan, "flag", lambda tk, shorted=False: None)
    monkeypatch.setattr(newshares, "flag", lambda tk: None)
    cfg = readers._cfg() | {"max_per_day": 10, "wild_per_run": 0, "wild_news_per_run": 3}
    monkeypatch.setattr(readers, "_cfg", lambda: cfg)
    assert [tk for _, tk in readers._pool(10)] == ["FREE", "AAA", "BBB", "CCC"]
