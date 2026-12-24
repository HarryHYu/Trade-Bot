import datetime as dt

import pytest

from tradebot import db, ledger, market, scoreboard, simbroker


def read(direction="long", p=.6, trade=True):
    return dict(direction=direction, p_beat_5d=p, trade=trade, driver="d")


@pytest.fixture
def desk(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/s.db")
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path)
    monkeypatch.setattr(simbroker, "market_open", lambda *a, **k: False)
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.0)
    now = db.utcnow().replace(hour=14, minute=30, second=0, microsecond=0)
    days = [now - dt.timedelta(days=d) for d in range(30, 0, -1)]
    moves = {f"T{i}": i for i in range(10)}   # percent a day

    def bars(s, *a, **k):
        g = moves.get(s, 0) / 100
        return [dict(t=t, o=100 * (1 + g) ** i, h=0, l=0, c=100 * (1 + g) ** (i + 1), v=1e7) for i, t in enumerate(days)]
    monkeypatch.setattr(market, "bars", bars)
    return now


def add(now, ticker, days_ago, a, b, agreed):
    with db.session() as s:
        s.add(db.Decision(kind="read_twice", ref="0", ts=now - dt.timedelta(days=days_ago, hours=2), payload=dict(ticker=ticker, agreed=agreed, a=a, b=b)))


def test_a_read_is_scored_from_the_next_open_once_five_sessions_are_over(desk):
    add(desk, "T1", 10, read(), read(), True)
    add(desk, "T2", 10, read("short"), None, False)      # one read missing: not scored
    add(desk, "T3", 3, read(), read(), True)             # too recent
    assert scoreboard.update() == 1 and scoreboard.update() == 0
    r = ledger.load("reads")[0]
    assert r["ticker"] == "T1" and r["side"] == 1 and r["move"] == pytest.approx((1.01 ** 5 - 1) * 100, abs=.01)
    assert r["day"] == (desk - dt.timedelta(days=10)).date().isoformat()    # read two hours before that open


def test_the_score_is_against_the_average_idea_of_the_same_day():
    rows = [dict(day="d1", move=float(m)) for m in (0, 1, 2, 3, 4, 14)] + [dict(day="d2", move=9.0)]
    rel = scoreboard.relative(rows)
    assert len(rel) == 6 and rel[-1]["rel"] == pytest.approx(12.0)       # d2 has too few ideas to compare with


def test_buying_everything_in_a_rising_group_is_not_skill(desk):
    for d in (8, 9, 10, 11):
        for i in range(10):
            add(desk, f"T{i}", d, read(), read(), True)
    assert scoreboard.update() == 40
    t = scoreboard.trades(scoreboard.relative(ledger.load("reads")))
    assert all(r["move"] >= 0 for r in ledger.load("reads")) and t["mean"] < 0.1    # every stock rose, yet no edge is shown
    assert "ranking" in scoreboard.summary()


def test_a_read_is_looked_at_again_after_ten_and_twenty_sessions(desk):
    for i in range(10):
        add(desk, f"T{i}", 29, read(), read(), i > 4)
    add(desk, "T1", 12, read(), read(), True)
    assert scoreboard.update() == 11 and "move20" not in ledger.load("reads")[0]
    scoreboard.update()
    old = [r for r in ledger.load("reads") if "move20" in r]
    assert len(old) == 10 and old[1]["move10"] == pytest.approx((1.01 ** 10 - 1) * 100, abs=.01) and old[1]["move20"] == pytest.approx((1.01 ** 20 - 1) * 100, abs=.01)
    assert len(scoreboard.relative(ledger.load("reads"), "move20")) == 10


def test_the_live_test_is_shown_by_itself(desk):
    for d in (8, 9, 10):
        for i in range(10):
            add(desk, f"T{i}", d, read("short" if i < 4 else "long"), read("short" if i < 4 else "long"), i < 7)
    with db.session() as s:
        for x in s.scalars(db.select(db.Decision)):
            x.payload = x.payload | {"swing": 5.0 if x.payload["ticker"] != "T0" else 2.0}
    scoreboard.update()
    out = scoreboard.summary()
    assert "shorts in stocks swinging 4%+ (judge at 40, then 80: prereg.md): 9 on" not in out      # nine trades are too few to show
    for i in range(1, 4):
        add(desk, f"T{i}", 11, read("short"), read("short"), True)
    for i in range(4, 10):
        add(desk, f"T{i}", 11, read(), read(), False)
    with db.session() as s:
        for x in s.scalars(db.select(db.Decision)):
            x.payload = x.payload | {"swing": 5.0 if x.payload["ticker"] != "T0" else 2.0}
    scoreboard.update()
    out = scoreboard.summary()
    assert "(judge at 40, then 80: prereg.md): 12 on 4 days" in out and "longs (judge at 80, then 160): 9 on" not in out
