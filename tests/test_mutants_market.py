"""Mistakes in the calendar and the splits of market.py that no test noticed (mutation testing, 29 December 2026). Each test says what would have gone wrong."""
import datetime as dt

from tradebot import market

D, SPLITS = dt.date, market.splits          # the real one: conftest puts an empty answer in its place


def test_the_days_on_which_new_york_is_shut():
    """Every "leave after five sessions" is counted with these. The exchange's own lists for 2026 and 2027, and 2028, whose New Year falls on a Saturday and is not made up for."""
    assert market._holidays(2026) == {D(2026, 1, 1), D(2026, 1, 19), D(2026, 2, 16), D(2026, 4, 3), D(2026, 5, 25), D(2026, 6, 19), D(2026, 7, 3), D(2026, 9, 7), D(2026, 11, 26), D(2026, 12, 25)}
    assert market._holidays(2027) == {D(2027, 1, 1), D(2027, 1, 18), D(2027, 2, 15), D(2027, 3, 26), D(2027, 5, 31), D(2027, 6, 18), D(2027, 7, 5), D(2027, 9, 6), D(2027, 11, 25), D(2027, 12, 24)}
    assert market._holidays(2028) == {D(2028, 1, 17), D(2028, 2, 21), D(2028, 4, 14), D(2028, 5, 29), D(2028, 6, 19), D(2028, 7, 4), D(2028, 9, 4), D(2028, 11, 23), D(2028, 12, 25)}


def test_sessions_are_counted_without_weekends_and_with_the_right_countrys_holidays():
    """Christmas counts as a session in Sydney only if nobody says otherwise, and the Fourth of July is one there."""
    assert market.sessions_later(D(2026, 12, 23), 2) == D(2026, 12, 28)                         # the 24th, not the 25th, not the weekend
    assert market.sessions_later(D(2026, 12, 23), 2, us=False) == D(2026, 12, 25)
    assert market.sessions_later(D(2026, 12, 23), 3, us=False, closed={D(2026, 12, 25), D(2026, 12, 28)}) == D(2026, 12, 30)
    assert market.sessions_later(D(2026, 7, 1), 2, us=False) == D(2026, 7, 3) and market.sessions_later(D(2026, 7, 1), 2) == D(2026, 7, 6)


def test_a_reverse_split_is_less_than_one_new_share_and_a_fund_is_no_company(monkeypatch):
    """A 1-for-10 read as 10-for-1 would turn 100 shares into 1,000 instead of 10."""
    day = int(dt.datetime(2026, 12, 22, 14, 30, tzinfo=dt.UTC).timestamp())
    ans = {"meta": {"symbol": "A", "gmtoffset": -18000, "instrumentType": "EQUITY"}, "timestamp": [day], "events": {"splits": {"x": {"date": day, "numerator": 1, "denominator": 10}}}}
    monkeypatch.setattr(market, "chart", lambda s, *a, **k: ans)
    assert SPLITS("A") == [(D(2026, 12, 22), .1)] and not market.is_fund("A")
    ans["meta"]["instrumentType"] = "ETF"
    assert market.is_fund("A")
