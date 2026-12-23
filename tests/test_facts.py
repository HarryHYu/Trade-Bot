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
