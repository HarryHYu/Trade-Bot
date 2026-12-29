import datetime as dt

import pytest

from tradebot import db, facts, ledger, market


def bar(day, c, hour=14):
    return dict(t=dt.datetime(2026, 12, day, hour, 30), o=c, h=c, l=c, c=c, v=1e6)


@pytest.fixture
def px(monkeypatch):
    b = [bar(d, c) for d, c in ((10, 90), (11, 92), (14, 94), (15, 96), (16, 98), (17, 100), (18, 110), (21, 121))]
    monkeypatch.setattr(market, "bars", lambda *a, **k: b)
    monkeypatch.setattr(facts, "utcnow", lambda: dt.datetime(2026, 12, 22, 1, 0))
    return b


def test_reaction_counts_only_full_sessions_after_the_news(px):
    r = facts.reaction("ABC", dt.datetime(2026, 12, 17, 22, 0))        # after New York closed on the 17th
    assert r["before"] == 100 and r["full_sessions"] == 2 and round(r["move"]) == 21
    r = facts.reaction("ABC", dt.datetime(2026, 12, 18, 16, 0))        # in the middle of the 18th
    assert r["before"] == 100 and r["full_sessions"] == 1
    r = facts.reaction("ABC", dt.datetime(2026, 12, 21, 22, 0))
    assert r["full_sessions"] == 0 and "cannot be called priced in" in facts.reaction_line(r)
    assert "before" not in facts.reaction("ABC", None)


def test_a_new_filing_reopens_a_name_but_the_same_story_does_not(tmp_path):
    db.init_db(f"sqlite:///{tmp_path}/f.db")
    now = facts.utcnow()
    with db.session() as s:
        s.add(db.Thesis(ticker="ABC", security_type="x", driver="d", mechanism="m", direction="long", probability=.4, expected_move_pct=5,
                        horizon_days=9, tier="watch", checks=[], catalysts=[], kill_criteria=[], summary="s", opened_at=now - dt.timedelta(days=1)))
        s.add(db.Item(source="news/x", external_id="n", title="same story", text="t", meta={"ticker": "ABC"}))
    seen = facts.last_look("ABC", now - dt.timedelta(days=5))
    assert seen and facts.last_look("XYZ", now - dt.timedelta(days=5)) is None
    assert facts.new_since("ABC", seen) is None
    with db.session() as s:
        s.add(db.Item(source="sec/8-K", external_id="f", title="8-K - ABC", text="deal", meta={"ticker": "ABC"}))
    assert facts.new_since("ABC", seen) == "8-K - ABC"


def test_sheet_has_the_desks_own_words_and_survives_missing_data(px, monkeypatch):
    monkeypatch.setattr(ledger, "load", lambda n: [dict(ticker="ABC", flagged=dt.date.today().isoformat(), stance="rejected", stage="sonnet",
                                                        reason="no terms", idea="buyout")])
    monkeypatch.setattr(facts, "filings", lambda t: [])
    monkeypatch.setattr(facts, "shares_outstanding", lambda t: None)
    monkeypatch.setattr(facts, "after_hours", lambda t: None)
    s = facts.sheet("ABC", dt.datetime(2026, 12, 17, 22, 0))
    assert "+21.0%" in s and "rejected by sonnet: no terms" in s and "none found" in s
    monkeypatch.setattr(market, "bars", lambda *a, **k: 1 / 0)
    assert "price: no data" in facts.sheet("ABC", None)


def test_a_day_yahoo_left_empty_is_rebuilt_from_hourly_bars(monkeypatch):
    day = 86400
    daily = dict(timestamp=[0, day, 2 * day], indicators=dict(quote=[dict(open=[1, None, 3], high=[1, None, 3], low=[1, None, 3],
                                                                         close=[1, None, 3], volume=[5, None, 7])]))
    hourly = dict(timestamp=[day, day + 3600, 2 * day], indicators=dict(quote=[dict(open=[2, 2.5, 9], high=[2.6, 2.7, 9], low=[1.9, 2.4, 9],
                                                                                   close=[2.5, 2.2, 9], volume=[10, None, 9])]))

    class R:
        def json(self):
            return {"chart": {"result": [hourly]}}
    monkeypatch.setattr(market.httpx, "get", lambda *a, **k: R())
    market.fill_gaps("X", daily)
    q = daily["indicators"]["quote"][0]
    assert (q["open"][1], q["high"][1], q["low"][1], q["close"][1], q["volume"][1]) == (2, 2.7, 1.9, 2.2, 10)


def test_a_day_sent_twice_is_one_day():
    d = 86400
    q = dict(open=[1, 2, 2.4], high=[1, 3, 2.6], low=[1, 1.5, 2.4], close=[1, 2.5, 2.5], volume=[5, 900, 0])
    res = dict(meta=dict(gmtoffset=39600), timestamp=[10 * d - 3600, 11 * d - 3600, 11 * d + 18000], indicators=dict(quote=[q]))
    market.one_row_a_day(res)                       # 23:00 UTC is 10:00 the next morning in Sydney; the live row comes 6 hours later
    assert res["timestamp"] == [10 * d - 3600, 11 * d - 3600]
    assert q["close"] == [1, 2.5] and q["open"] == [1, 2] and q["high"] == [1, 3] and q["volume"] == [5, 900]


def test_old_share_counts_are_not_used(monkeypatch):
    import json
    from tradebot import datatools, filings
    row = dict(val=469e6, end="2010-01-27", form="10-Q", filed="2010-02-01")
    monkeypatch.setattr(datatools, "cik_for", lambda t: 1)
    monkeypatch.setattr(filings, "_get", lambda u: json.dumps(dict(units=dict(shares=[row]))))
    assert facts.shares_outstanding("V") is None
    row["end"] = dt.date.today().isoformat()
    assert facts.shares_outstanding("V").startswith("469.0M")


def test_two_flags_on_one_name_keep_their_own_news_time(monkeypatch):
    monkeypatch.setattr(facts.market, "bars", lambda *a, **k: [1])
    monkeypatch.setattr(facts, "reaction", lambda tk, since, b=None: {"now": since.day, "d5": 0})
    monkeypatch.setattr(facts, "desk_notes", lambda *a, **k: [])
    a, b = dt.datetime(2026, 12, 17), dt.datetime(2026, 12, 23)
    r = facts.brief([("X", a), ("X", b)])
    assert "17" in r["X", a] and "23" in r["X", b]


def test_a_stock_nobody_buys_says_so_everywhere_and_one_broken_check_hides_nothing(monkeypatch):
    from tradebot import cash, newshares, scan
    monkeypatch.setattr(newshares, "flag", lambda t: 1 / 0)
    monkeypatch.setattr(scan, "flag", lambda t: None)
    monkeypatch.setattr(cash, "flag", lambda t: "cash for 0.8 quarters" if t == "POOR" else None)
    monkeypatch.setattr(facts.market, "bars", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(facts, "desk_notes", lambda *a, **k: [])
    for f in ("filings", "shares_outstanding", "after_hours"):
        monkeypatch.setattr(facts, f, lambda t: None)
    assert "does not buy it now: cash for 0.8 quarters" in facts.sheet("POOR", None) and "WARNING" not in facts.sheet("RICH", None)
    r = facts.brief([("POOR", None), ("RICH", None)])
    assert "0.8 quarters" in r["POOR", None] and "WARNING" not in r["RICH", None]


def test_news_older_than_the_prices_is_called_old(px):
    r = facts.reaction("ABC", dt.datetime(2026, 3, 2))
    assert "2026-03-02 is older" in facts.reaction_line(r)
    assert facts.dated(dt.datetime(2026, 12, 15)).endswith("first published 15 December 2026, 00:00 UTC, 7 days ago.") and "find out" in facts.dated(None)


def test_a_share_that_swings_by_half_its_price_is_not_bought(monkeypatch):
    """Such shares lost their buyers 5 to 9% in ten sessions, whatever the story (too_wild.md). The smaller ones only from half the price on."""
    def share(half, price=20.0, volume=2e6):       # each day goes `half` percent of the price up and down from its close
        b = [dict(t=dt.datetime(2026, 11, 1, 14, 30) + dt.timedelta(days=i), o=price, c=price, h=price * (1 + half / 100), l=price * (1 - half / 100), v=volume) for i in range(30)]
        monkeypatch.setattr(market, "bars", lambda *a, **k: b)
        return facts.too_wild("WILD")
    assert share(9) is None and "44% of its price" in share(11)                  # $40M a day: from 40% on
    assert share(11, volume=2e5) is None and share(11, price=3, volume=2e7) is None and "52%" in share(13, volume=2e5)
    assert facts.too_wild("WILD.AX") is None
    assert any("44%" in x for x in (share(11), *facts.no_buy("WILD")) if x)
