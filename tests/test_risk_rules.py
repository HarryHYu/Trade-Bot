import datetime as dt

from tradebot import execution, market


def test_nobody_buys_just_after_a_reverse_split(monkeypatch):
    now = execution.utcnow().date()
    for found, blocked in ([], False), ([(now - dt.timedelta(days=3), .1)], True), ([(now - dt.timedelta(days=20), .1)], False), ([(now - dt.timedelta(days=3), 4.0)], False):
        monkeypatch.setattr(market, "splits", lambda s, found=found: found)
        assert bool(execution._just_split("XYZ")) == blocked
    monkeypatch.setattr(market, "splits", lambda s: 1 / 0)
    assert execution._just_split("XYZ") is None                        # no data is no reason to stop


def test_splits_are_read_from_the_price_feed(monkeypatch):
    from conftest import REAL_SPLITS
    class R:
        @staticmethod
        def json():
            day = int(dt.datetime(2026, 12, 23, 14, 30, tzinfo=dt.UTC).timestamp())
            return {"chart": {"result": [{"meta": {"gmtoffset": -18000}, "timestamp": [day], "events": {"splits": {"1": {"date": day, "numerator": 1, "denominator": 10}}}}]}}
    monkeypatch.setattr(market.httpx, "get", lambda *a, **k: R)
    assert REAL_SPLITS("XXII") == [(dt.date(2026, 12, 23), .1)]
