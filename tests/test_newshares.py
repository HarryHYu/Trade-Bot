import datetime as dt

import httpx
import pytest

from tradebot import borrow, db, execution, filings, ledger, market, newshares, recorder, simbroker

NOW = dt.datetime(2026, 12, 24, 1, 0)                     # evening of 23 December in New York
CFG = dict(enabled=True, min_daily_swing_pct=6, min_dollar_volume_usd=2e7, min_price=5, flag_days=7, ban_days=28, max_borrow_fee_pct=100, max_quarters_of_cash=4, max_open=8, time_stop_days=5,
           time_stop_days_registration=10, min_range_pct=26, exits={"stop_atr_mult": 2.0, "risk_multiplier": 1.0}, widest={"from_range_pct": 40, "max_borrow_fee_pct": 150, "exits": {"risk_multiplier": 1.5}},
           wildest={"from_range_pct": 50, "max_borrow_fee_pct": 300})


world_rejects = []


def series(swing, price=20.0, vol=5e6, n=100, wide=3.0):
    days = [d for i in range(200) if (d := dt.datetime(2026, 12, 23, 14, 30) - dt.timedelta(days=i)).weekday() < 5][:n][::-1]
    out, c = [], price
    for i, d in enumerate(days):
        o, c = c, c * (1 + swing / 100) if i % 2 else c / (1 + swing / 100)
        out.append(dict(t=d, o=o, h=max(o, c) * (1 + wide / 100), l=min(o, c) * (1 - wide / 100), c=c, v=vol))
    return out


@pytest.fixture
def world(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/n.db")
    data = {"WILD": series(9), "CALM": series(2), "TINY": series(9, vol=1e4), "FUND": series(9), "YOUNG": series(9)[-40:]}
    monkeypatch.setattr(newshares, "utcnow", lambda: NOW)
    monkeypatch.setattr(newshares, "_cfg", lambda: dict(CFG))
    monkeypatch.setattr(market, "bars", lambda s, r="6mo", i="1d": data[s])
    monkeypatch.setattr(market, "is_fund", lambda s: s == "FUND")
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.0)
    monkeypatch.setattr(simbroker, "market_open", lambda s=None, now=None: False)
    monkeypatch.setattr(recorder, "on_thesis", lambda i: None)
    monkeypatch.setattr(borrow, "table", lambda: {"WILD": (30.0, 50000), "CALM": (.25, 10**7)})
    monkeypatch.setattr(ledger, "reject", lambda *a, **k: world_rejects.append(a))
    world_rejects.clear()
    return data


def item(tk, form, items=(), at=dt.datetime(2026, 12, 23, 22, 0), n=[0]):
    n[0] += 1
    with db.session() as s:
        s.add(db.Item(source=f"sec/{form}", source_tier=1, external_id=f"x{n[0]}", title=form, text="t", published_at=at, observed_at=NOW,
                      meta={"ticker": tk, "form": form, "items": list(items)}))


def theses():
    with db.session() as s:
        return [(t.ticker, t.direction, t.meta["source"], t.meta["enter"]) for t in s.scalars(db.select(db.Thesis))]


def test_only_wild_liquid_companies_are_shorted(world):
    for tk in world:
        item(tk, "S-1")
    assert len(newshares.run()) == 1 and theses() == [("WILD", "short", "new_shares", "next_open")]
    assert "moves 9% on a normal day" in newshares.flag("WILD") and newshares.flag("CALM") is None and newshares.flag("OTHER") is None


def test_only_wide_stocks_are_shorted_and_the_widest_may_cost_more_to_borrow(world, monkeypatch):
    """Swing says how far it closes from one day to the next, range how far it travels on the way. Under a two-day range of 26% of the price 490 shorts earned nothing."""
    world |= {"NARROW": series(9, wide=1), "MIDDLE": series(9, wide=3), "WIDEST": series(9, wide=12), "PRIVATE": series(9, wide=8)}
    monkeypatch.setattr(borrow, "table", lambda: {"NARROW": (5.0, 50000), "MIDDLE": (140.0, 50000), "WIDEST": (290.0, 50000), "PRIVATE": (160.0, 50000)})
    for tk in ("NARROW", "MIDDLE", "WIDEST"):
        item(tk, "S-1")
    item("PRIVATE", "8-K", ["3.02"])
    newshares.run()
    assert [t[0] for t in theses()] == ["WIDEST"] and [(r[0], r[3][:26].strip()) for r in world_rejects] == [("NARROW", "two normal days' range is"), ("MIDDLE", "borrowing costs 140% a yea"), ("PRIVATE", "borrowing costs 160% a yea")]
    with db.session() as s:
        m = s.scalar(db.select(db.Thesis).where(db.Thesis.ticker == "WIDEST")).meta
    assert (m["max_borrow_fee_pct"], m["loan_fee_pct"], m["exits"]["risk_multiplier"]) == (300, 290, 1.5)          # past half the price a dear loan is still paid; which ones, stays written down
    assert all(newshares.flag(tk) for tk in ("NARROW", "MIDDLE", "WIDEST", "PRIVATE"))      # nobody buys any of them
    monkeypatch.setattr(borrow, "table", lambda: {"MIDDLE": (40.0, 50000), "PRIVATE": (90.0, 50000)})
    monkeypatch.setattr(newshares, "utcnow", lambda: NOW + dt.timedelta(days=15))
    monkeypatch.setattr(newshares, "check", lambda tk, *a, **k: {"wild": True, "swing": 9.4, "range": {"MIDDLE": 30, "PRIVATE": 50}[tk], "dv": 9e7, "price": 20})
    for tk, form, items in (("MIDDLE", "S-1", ()), ("PRIVATE", "8-K", ["3.02"])):
        item(tk, form, items, at=NOW + dt.timedelta(days=15))
    with db.session() as s:
        for i in s.scalars(db.select(db.Item)):
            i.observed_at = NOW + dt.timedelta(days=15 if i.published_at >= NOW else 0)
    newshares.run()
    with db.session() as s:
        assert {t.ticker: (t.meta["time_stop_days"], t.meta["exits"]["risk_multiplier"], t.horizon_days) for t in s.scalars(db.select(db.Thesis))} == \
            {"WIDEST": (10, 1.5, 14), "MIDDLE": (10, 1.0, 14), "PRIVATE": (5, 1.5, 7)}


def test_the_next_filing_counts_once_the_short_is_closed_but_not_while_it_is_open(world, monkeypatch):
    item("WILD", "8-K", ["3.02"])
    first, = newshares.run()
    with db.session() as s:
        s.add(db.Proposal(thesis_id=first, symbol="WILD", side="sell", qty=1, entry_ref_price=20, notional=20, state="filled", client_order_id="x"))
    later = lambda days, form: (monkeypatch.setattr(newshares, "utcnow", lambda: NOW + dt.timedelta(days=days)), item("WILD", form, at=NOW + dt.timedelta(days=days)))
    monkeypatch.setattr(newshares, "check", lambda tk, *a, **k: {"wild": True, "swing": 9.4, "range": 45, "dv": 9e7, "price": 20})
    def seen_now(days):
        with db.session() as s:
            i = s.scalars(db.select(db.Item).order_by(db.Item.id.desc())).first(); i.observed_at = NOW + dt.timedelta(days=days)
    later(3, "S-1"); seen_now(3)
    assert newshares.run() == []                                                   # still open
    with db.session() as s:
        db.rules_todo(s, {first: None})
        p = s.scalars(db.select(db.Proposal)).one(); p.state, p.closed_at = "closed", NOW + dt.timedelta(days=7)
    later(8, "S-1/A"); seen_now(8)
    second, = newshares.run()
    later(9, "EFFECT"); seen_now(9)
    assert newshares.run() == [] and second != first                               # the second short is on its way: the old closing does not count twice


def test_the_config_file_has_every_number_the_rule_asks_for():
    c = newshares._cfg()
    assert c["enabled"] and c["min_range_pct"] == 26 < c["widest"]["from_range_pct"] == 40 and c["exits"]["max_position_pct"] == 1.5 and (c["time_stop_days"], c["time_stop_days_registration"]) == (5, 10)
    assert (c["max_borrow_fee_pct"], c["exits"]["risk_multiplier"]) == (50, .5) and (c["widest"]["max_borrow_fee_pct"], c["widest"]["exits"]["risk_multiplier"], c["wildest"]["from_range_pct"], c["wildest"]["max_borrow_fee_pct"]) == (150, 1.5, 50, 300)      # nearly all of the profit sits in the widest


def test_one_trade_per_company_and_only_forms_that_bring_shares(world):
    item("WILD", "8-K", ["2.02"])
    item("WILD", "10-Q")
    assert newshares.run() == []
    item("WILD", "8-K", ["1.01", "3.02"])
    item("WILD", "EFFECT")
    assert len(newshares.run()) == 1
    item("WILD", "424B5")
    assert newshares.run() == [] and len(theses()) == 1


def test_a_filing_from_before_the_last_opening_bell_is_too_late_to_short_but_still_bans_buying(world):
    item("WILD", "S-1", at=dt.datetime(2026, 12, 23, 13, 0))          # before 9:30 in New York on the last session
    assert newshares.run() == [] and "3 to 6%" in newshares.flag("WILD")
    item("WILD", "S-1/A", at=dt.datetime(2026, 12, 23, 15, 0))        # during it: the next open is still ahead
    assert len(newshares.run()) == 1


def test_a_prospectus_only_warns_and_leaves_room_for_the_real_signal(world):
    item("WILD", "424B5")
    assert newshares.run() == [] and "1 to 5%" in newshares.flag("WILD")
    item("WILD", "S-3")
    assert newshares.run() == []                                      # shelf registrations did not hold up in the older data
    item("WILD", "S-1")
    assert len(newshares.run()) == 1 and "3 to 6%" in newshares.flag("WILD")


def test_no_trade_when_nobody_lends_or_the_fee_eats_the_edge(world, monkeypatch):
    for tk, lend in (("WILD", {"WILD": (180.0, 50000)}), ("FUND", {}), ("WILD2", {"WILD2": (20.0, 0), "X": (1.0, 1)})):
        world["WILD2"] = world["WILD"]
        monkeypatch.setattr(borrow, "table", lambda lend=lend: lend)
        item(tk, "S-1")
        assert newshares.run() == []
    assert [r[3] for r in world_rejects] == ["borrowing costs 180% a year", "only 0 shares to borrow"] and "3 to 6%" in newshares.flag("WILD")


def test_the_flag_ends_and_a_failed_lookup_is_tried_again(world, monkeypatch):
    item("WILD", "S-1")
    good = market.bars
    monkeypatch.setattr(market, "bars", lambda *a, **k: 1 / 0)
    assert newshares.run() == []
    monkeypatch.setattr(market, "bars", good)
    assert len(newshares.run()) == 1
    monkeypatch.setattr(newshares, "utcnow", lambda: NOW + dt.timedelta(days=29))
    assert newshares.flag("WILD") is None


def test_nobody_buys_a_flagged_stock_and_each_source_has_its_own_room(world, monkeypatch):
    item("WILD", "S-1")
    newshares.run()
    b = simbroker.SimBroker()
    b.reset(10000)
    monkeypatch.setattr(simbroker, "quote", lambda s: 20.0)
    monkeypatch.setattr(b, "daily_bars", lambda s, *a, **k: world.get(s, series(1)), raising=False)
    monkeypatch.setattr(execution, "get_broker", lambda: b)
    monkeypatch.setattr(execution, "_risk_reject", lambda th, why: None)

    def thesis(tk, direction, source):
        with db.session() as s:
            t = db.Thesis(ticker=tk, driver="d", mechanism="m", direction=direction, probability=.6, expected_move_pct=5, horizon_days=7, tier="small",
                          checks=[], summary="s", meta={"source": source, "enter": "next_open", "exits": CFG["exits"]})
            s.add(t)
            s.flush()
            return t.id

    def why(tid):
        execution.propose_for_thesis(tid)
        with db.session() as s:
            return " ".join(str(d.payload) for d in s.scalars(db.select(db.Decision).where(db.Decision.ref == str(tid), db.Decision.kind == "proposal_blocked")))
    assert "not buying" in why(thesis("WILD", "long", "readers"))
    assert "not buying" not in why(thesis("CALM", "long", "readers"))
    with db.session() as s:
        for i in range(8):
            t = db.Thesis(ticker=f"S{i}", driver="d", mechanism="m", direction="short", probability=.6, expected_move_pct=5, horizon_days=7, tier="small",
                          checks=[], summary="s", meta={"source": "new_shares"})
            s.add(t)
            s.flush()
            s.add(db.Proposal(thesis_id=t.id, symbol=t.ticker, side="sell", qty=1, entry_ref_price=20, notional=20, state="filled", client_order_id=f"c{i}"))
    assert "already 8 open positions from new_shares" in why(thesis("WILD", "short", "new_shares"))


def test_borrowing_costs_once_a_day_and_more_for_wild_stocks(world, monkeypatch):
    b = simbroker.SimBroker()
    b.reset(10000)
    monkeypatch.setattr(simbroker, "quote", lambda s: 20.0)
    monkeypatch.setattr(simbroker, "market_open", lambda s=None, now=None: True)
    monkeypatch.setattr(borrow, "table", lambda: {})
    b.submit_bracket("WILD", "sell", 50, None, None, "a")
    b.submit_bracket("CALM", "sell", 50, None, None, "b")
    assert b.charge_borrowing() == 0                                  # the first day only starts the clock
    with db.session() as s:
        db.kv_set(s, "sim_borrow_date", (dt.datetime.now(simbroker.NY).date() - dt.timedelta(days=1)).isoformat())
        before = b._cash(s)
    fee = b.charge_borrowing()
    assert fee == pytest.approx(1000 * .5 / 365 + 1000 * .03 / 365)
    with db.session() as s:
        assert b._cash(s) == pytest.approx(before - fee)
    assert b.charge_borrowing() == 0
    with db.session() as s:
        db.kv_set(s, "sim_borrow_date", (dt.datetime.now(simbroker.NY).date() - dt.timedelta(days=1)).isoformat())
    monkeypatch.setattr(borrow, "table", lambda: {"WILD": (184.5, 2500), "CALM": (.25, 10**7)})
    assert b.charge_borrowing() == pytest.approx(1000 * 1.845 / 365 + 1000 * .0025 / 365)      # the listed fees when there are any


def test_a_registration_is_stored_unopened_and_costs_no_model_call(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/r.db")
    e = ('<entry><title>S-1/A - Wild Inc. (0000000009) (Filer)</title><link rel="alternate" href="https://www.sec.gov/Archives/9-index.htm"/>'
         '<summary type="html">Filed: 2026-12-23</summary><updated>2026-12-23T17:24:00-05:00</updated><id>acc9</id></entry>')
    calls = []

    def get(url):
        calls.append(url)
        if "type=8-K" in url:
            raise httpx.HTTPStatusError("504", request=None, response=None)      # the SEC is busy: the other forms still get their turn
        return '<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">' + (e if "type=S-1&" in url else "") + "</feed>"
    monkeypatch.setattr(filings, "_get", get)
    monkeypatch.setattr(filings, "ticker_for", lambda c: "WILD")
    monkeypatch.setattr(filings, "traded_value", lambda t: 1e8)
    filings._done.clear(), filings._waiting.clear()
    assert filings.collect() == 1 and not [u for u in calls if "index" in u] and not [u for u in calls if "start=100" in u]
    with db.session() as s:
        it = s.scalars(db.select(db.Item)).one()
        assert it.triaged and it.source == "sec/S-1/A" and it.published_at == dt.datetime(2026, 12, 23, 22, 24)


def test_without_a_borrow_list_the_filing_is_looked_at_again(world, monkeypatch):
    monkeypatch.setattr(borrow, "table", lambda: {})
    item("WILD", "S-1")
    assert newshares.run() == [] and newshares.flag("WILD") and not world_rejects
    monkeypatch.setattr(borrow, "table", lambda: {"WILD": (30.0, 50000)})
    assert len(newshares.run()) == 1 and newshares.run() == []


def _wide(rng):
    return lambda tk, *a, **k: {"wild": True, "swing": 9.4, "range": rng, "dv": 9e7, "price": 20}


def test_a_refused_filing_does_not_silence_the_company(world, monkeypatch):
    """Until 28 December 2026 a registration that came while the share was too calm, or cost too much to borrow, used up the company's turn for two weeks."""
    monkeypatch.setattr(newshares, "check", _wide(21))
    item("WILD", "S-1")
    assert newshares.run() == [] and "range" in world_rejects[0][3]
    monkeypatch.setattr(newshares, "check", _wide(49))
    item("WILD", "S-1/A")
    first, = newshares.run()
    item("WILD", "EFFECT")
    assert newshares.run() == []                                       # its order is still being made
    with db.session() as s:
        db.rules_todo(s, {first: None})
        s.add(db.Proposal(thesis_id=first, symbol="WILD", side="sell", qty=1, entry_ref_price=20, notional=20, state="canceled", client_order_id="x"))
        s.get(db.Thesis, first).status = "rejected"
    item("WILD", "S-1/A")
    assert len(newshares.run()) == 1                                   # the order never went out: the next filing counts


def test_two_filings_of_one_evening_bring_one_order(world):
    item("WILD", "S-1"), item("WILD", "8-K", ["3.02"]), item("WILD", "EFFECT")
    assert len(newshares.run()) == 1 and newshares.run() == []


@pytest.mark.parametrize("due, kept", [(dt.datetime(2026, 12, 24, 14, 30), True), (dt.datetime(2026, 12, 28, 14, 30), False)])
def test_a_filing_on_the_shorts_last_evening_keeps_it_open(world, monkeypatch, due, kept):
    monkeypatch.setattr(newshares, "check", _wide(45))
    item("WILD", "8-K", ["3.02"])
    first, = newshares.run()
    with db.session() as s:
        db.rules_todo(s, {first: None})
        s.add(db.Proposal(thesis_id=first, symbol="WILD", side="sell", qty=1, entry_ref_price=20, notional=20, state="filled", client_order_id="x", hold_until=due))
    item("WILD", "S-1")
    assert newshares.run() == []
    with db.session() as s:
        until = s.scalars(db.select(db.Proposal.hold_until)).one()
    assert until == (dt.datetime(2027, 1, 11, 14, 30) if kept else due)         # ten sessions after the opening at which it was to leave
    item("WILD", "EFFECT")
    assert newshares.run() == []


def test_a_prospectus_alone_is_written_down_in_the_wildest_shares_and_never_traded(world, monkeypatch):
    for tk, rng in (("WILD", 45), ("WILD", 55)):
        monkeypatch.setattr(newshares, "check", _wide(rng))
        item(tk, "424B5")
        assert newshares.run() == [] and [r[:3] for r in world_rejects] == ([("WILD", "short", "new_shares")] if rng > 50 else [])
    assert "sale prospectus alone" in world_rejects[0][3] and theses() == []


def test_a_fee_that_rose_overnight_stops_the_short_at_the_open(world, monkeypatch):
    monkeypatch.setattr(newshares, "check", _wide(45))
    item("WILD", "S-1")
    tid, = newshares.run()
    p = db.Proposal(symbol="WILD", side="sell", qty=10)
    with db.session() as s:
        th = s.get(db.Thesis, tid)
    assert th.meta["max_borrow_fee_pct"] == 150 and execution._loan(p, th) is None
    monkeypatch.setattr(borrow, "table", lambda: {"WILD": (400.0, 50000)})
    assert "400% a year" in execution._loan(p, th) and execution._loan(p, None) is None        # an idea without a limit is refused only when nothing is lent


def test_a_listing_notice_or_resale_prospectus_only_warns(world):
    item("CALM", "8-K", ["3.01", "8.01"])                    # any stock that trades $2M a day
    item("TINY", "424B3")                                    # $0.2M a day: too small to say
    item("WILD", "424B3")
    assert newshares.run() == []
    assert "listing rule" in newshares.flag("CALM") and "505" in newshares.flag("CALM") and newshares.flag("TINY") is None
    assert "resale" in newshares.flag("WILD") and "1,324" in newshares.flag("WILD")
    item("WILD", "8-K", ["3.01", "3.02"])                    # the share sale counts, and the warning did not use up its turn
    assert len(newshares.run()) == 1 and "718" in newshares.flag("WILD")


def test_a_later_warning_counts_after_a_harmless_filing_and_each_filing_is_looked_up_once(world, monkeypatch):
    asked = []
    real = newshares.check
    monkeypatch.setattr(newshares, "check", lambda *a, **k: asked.append(a[0]) or real(*a, **k))
    item("CALM", "S-1")
    item("CALM", "424B5")
    newshares.run(), newshares.run()
    assert newshares.flag("CALM") is None and len(asked) == 2
    item("CALM", "8-K", ["3.01"])
    newshares.run(), newshares.run()
    assert "listing rule" in newshares.flag("CALM") and len(asked) == 3


def test_a_filing_for_new_shares_bans_buying_for_a_month_but_a_second_short_is_possible(world, monkeypatch):
    item("WILD", "S-1")
    first, = newshares.run()
    with db.session() as s:
        db.rules_todo(s, {first: None})                     # its order was made, filled and closed long ago
    later = NOW + dt.timedelta(days=20)
    monkeypatch.setattr(newshares, "utcnow", lambda: later)
    assert "718" in newshares.flag("WILD") and newshares.run() == []
    monkeypatch.setattr(newshares, "check", lambda *a, **k: {"wild": True, "range": 30, "swing": 9.0, "dv": 1e8, "price": 20.0, "why": ""})
    with db.session() as s:
        s.add(db.Item(source="sec/S-1", source_tier=1, external_id="late", title="S-1", text="t", published_at=later, observed_at=later, triaged=True,
                      meta={"ticker": "WILD", "form": "S-1", "items": []}))
    assert len(newshares.run()) == 1
    monkeypatch.setattr(newshares, "utcnow", lambda: later + dt.timedelta(days=29))
    assert newshares.flag("WILD") is None


def _counting(monkeypatch):
    asked, real = [], newshares.check
    monkeypatch.setattr(newshares, "check", lambda *a, **k: asked.append(a[0]) or real(*a, **k))
    return asked


def test_a_harmless_later_filing_does_not_lift_a_warning(world):
    world["MILD"] = series(5.5)
    item("MILD", "424B3")
    newshares.run()
    before = newshares.flag("MILD")
    item("MILD", "EFFECT")
    assert newshares.run() == [] and before and newshares.flag("MILD") == before


def test_a_second_warning_makes_the_ban_longer(world, monkeypatch):
    item("WILD", "8-K", ["3.01"])
    newshares.run()
    monkeypatch.setattr(newshares, "utcnow", lambda: NOW + dt.timedelta(days=2))
    item("WILD", "8-K", ["3.01"])
    newshares.run()
    monkeypatch.setattr(newshares, "utcnow", lambda: NOW + dt.timedelta(days=8))
    assert newshares.flag("WILD")


def test_a_failed_look_up_does_not_lose_the_short_to_a_later_filing(world, monkeypatch):
    good, calls = market.bars, []

    def flaky(s, r="6mo", i="1d"):
        calls.append(s)
        if len(calls) == 1:
            raise TimeoutError
        return good(s)
    monkeypatch.setattr(market, "bars", flaky)
    item("WILD", "S-1")
    item("WILD", "424B3")
    assert newshares.run() == [] and len(newshares.run()) == 1


def test_a_filing_that_came_too_late_is_looked_up_once(world, monkeypatch):
    asked = _counting(monkeypatch)
    item("WILD", "424B3", at=dt.datetime(2026, 12, 23, 12, 0))
    for _ in range(4):
        newshares.run()
    assert asked == ["WILD"] and newshares.flag("WILD")


def test_a_report_with_two_events_is_judged_on_both(world):
    world["MILD"] = series(5.5)
    item("MILD", "8-K", ["3.01", "3.02"])
    item("WILD", "8-K", ["3.01", "3.02"])
    assert len(newshares.run()) == 1 and theses()[0][0] == "WILD"      # new shares of a wild stock: still the short
    assert "8-K 3.01" in newshares.flag("MILD") and "3.02" not in newshares.flag("MILD")


def test_a_smaller_wild_stock_is_never_shorted_but_nobody_buys_it_for_a_month(world, monkeypatch):
    world["SMALL"], world["PENNY"] = series(9, vol=3e5), series(9, price=.5, vol=5e7)      # $6M a day at $20; $25M a day at 50 cents
    world["CHEAP"] = series(9, price=3, vol=5e7)
    for tk in ("SMALL", "CHEAP", "PENNY", "TINY"):
        item(tk, "S-1")
    item("SMALL", "424B3")                                   # a warning for a week does not take the place of the ban for a month
    asked = _counting(monkeypatch)
    assert newshares.run() == newshares.run() == [] and theses() == [] and asked.count("CHEAP") == 1
    assert all("2,574 such cases of smaller" in newshares.flag(tk) for tk in ("SMALL", "CHEAP")) and newshares.flag("PENNY") is None and newshares.flag("TINY") is None
    monkeypatch.setattr(newshares, "utcnow", lambda: NOW + dt.timedelta(days=20))
    assert newshares.flag("SMALL")
    monkeypatch.setattr(newshares, "utcnow", lambda: NOW + dt.timedelta(days=29))
    assert newshares.flag("SMALL") is None


def test_a_smaller_stock_that_grows_is_shorted_on_its_next_filing(world, monkeypatch):
    monkeypatch.setattr(borrow, "table", lambda: {"GROWS": (30.0, 50000)})
    world["GROWS"] = series(9, vol=3e5)
    item("GROWS", "8-K", ["3.01", "3.02"])
    assert newshares.run() == [] and "3.02" not in newshares.flag("GROWS") and "8-K (unregistered sale" in newshares.flag("GROWS")
    world["GROWS"] = series(9)
    item("GROWS", "S-1")
    assert len(newshares.run()) == 1 and "718" in newshares.flag("GROWS")
