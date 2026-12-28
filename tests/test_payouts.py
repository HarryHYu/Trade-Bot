import datetime as dt
import itertools
import json

import pytest
from test_newshares import NOW, series, theses, world, world_rejects  # noqa: F401

from tradebot import borrow, db, filings, market, payouts, scan

DAY = dt.date(2027, 2, 10)
COUNT = itertools.count()
YES = {"min_pct": 2.5, "max_pct": 25, "min_price": 5, "min_dollar_volume_usd": 5e6, "time_stop_days": 5, "max_borrow_fee_pct": 20, "max_open": 8, "not_from": "12-26", "not_until": "01-03",
       "exits": {"stop_pct": 15}, "enabled": True, "trade": True}


@pytest.mark.parametrize("text, said", [
    ("The Board declared a first quarter dividend of $0.48 per share, payable on March 31, 2027 to stockholders of record as of March 15, 2027.", {"2027-03-15": .48}),
    ("announcing a base dividend of $0.43 per share and a supplemental dividend of $0.07 per share, payable on March 29 to stockholders of record as of March 19.", {"2027-03-19": .5}),
    ("dividends totaling $0.50 per share, comprised of a base dividend of $0.43 per share and a supplemental dividend of $0.07 per share. The record date is March 19, 2027.", {"2027-03-19": .5}),
    ("a dividend of $0.43 per share of Class A common stock and $4.30 per share of Class B common stock, payable March 10, 2027, to shareholders of record on February 27, 2027", {"2027-02-27": .43}),
    ("a quarterly dividend of $0.52 per share of the 8.5% Series B Preferred Stock, payable to holders of record on March 1, 2027", {}),
    ("net investment income of $0.40 per share. The dividend is payable to holders of record on March 1, 2027", {}),
    ("Total dividends of $12 million were paid to stockholders of record on December 15, 2026", {}),
    ("declared a special cash dividend to holders of its Common Stock and its Series A Common Stock of $11.00 per share, payable to the stockholders of record as of March 11, 2027", {"2027-03-11": 11.0}),
    ("The dividend of $0.30 per share went to holders of record on January 5, 2027", {}), ("", {})])
def test_what_a_paper_says_about_a_dividend_to_come(text, said):
    assert payouts.parse(text, DAY) == said


@pytest.fixture
def desk(world, monkeypatch, tmp_path):  # noqa: F811
    world.update(PAYS=series(2, price=20, vol=1e6), MORE=series(2, price=20, vol=1e6), CHEAP=series(2, price=3, vol=1e7), THIN=series(2, vol=1e4), DEAR=series(2, price=20, vol=1e6))
    payouts._seen.update(day=None, habit={}, done=set())
    clock = {"last": dt.date(2027, 2, 10)}
    monkeypatch.setattr(payouts, "utcnow", lambda: NOW)
    monkeypatch.setattr(scan, "last_session", lambda: clock["last"])
    monkeypatch.setattr(borrow, "look", lambda s: {"DEAR": (60.0, 10_000), "NONE": None}.get(s, (1.0, 100_000)))
    monkeypatch.setattr(payouts, "_cfg", lambda: YES)
    monkeypatch.setattr(payouts, "_by_habit", lambda day: {})
    return clock


def told(tk, amount, day="2027-02-11"):
    with db.session() as s:
        s.add(db.Item(source="sec/8-K", source_tier=1, external_id=f"po-{next(COUNT)}", title="8-K", text="x", url="https://x", published_at=NOW, observed_at=NOW,
                      meta={"ticker": tk, "form": "8-K", "items": ["8.01"], "payouts": {day: amount}}))


def test_only_large_payouts_that_leave_the_share_at_the_next_opening(desk):
    told("PAYS", .60), told("MORE", 1.2), told("CHEAP", .3), told("THIN", 2), told("DEAR", .7)
    told("PAYS", .55, "2027-05-11")
    with db.session() as s:
        s.add(db.Item(source="sec/8-K", source_tier=1, external_id="other", title="8-K", text="x", url="", published_at=NOW, observed_at=NOW, meta={"ticker": "PAYS", "form": "8-K", "items": []}))
    assert len(payouts.run()) == 2 and theses() == [("MORE", "short", "after_payout", "next_open"), ("PAYS", "short", "after_payout", "next_open")]      # the largest first
    with db.session() as s:
        t = s.scalars(db.select(db.Thesis)).first()
        assert t.meta["time_stop_days"] == 5 and t.meta["max_borrow_fee_pct"] == 20 and "11 February 2027" in t.driver
        assert set(json.loads(db.kv_get(s, payouts.KEY))["known"]["PAYS"]) == {"2027-02-11", "2027-05-11"}
    assert {(r[0], r[3]) for r in world_rejects} == {("CHEAP", "too cheap or too little traded"), ("THIN", "too cheap or too little traded"), ("DEAR", "borrowing costs 60% a year")}
    assert payouts.run() == []
    desk["last"] = dt.date(2027, 5, 10)                       # the database remembers the next one: the paper is long gone
    payouts._seen["done"] = set()
    with db.session() as s:
        s.query(db.Thesis).delete()
        s.query(db.Item).delete()
    assert len(payouts.run()) == 1


def test_small_ones_other_days_and_the_turn_of_the_year(desk):
    told("PAYS", .40), told("MORE", 1.2, "2027-02-12")
    assert payouts.run() == [] and not world_rejects
    told("MORE", 1.2, "2027-12-30")
    desk["last"] = dt.date(2027, 12, 29)
    assert payouts.run() == []


def test_a_record_day_without_trading_counts_for_the_session_before(desk):
    told("PAYS", .60, "2027-02-14")                           # a Sunday
    assert payouts.run() == []
    desk["last"] = dt.date(2027, 2, 11)
    assert len(payouts.run()) == 1


def test_no_list_of_shares_to_borrow_means_later_and_what_we_hold_stays(desk, monkeypatch):
    told("PAYS", .60)
    good = borrow.look
    monkeypatch.setattr(borrow, "look", lambda s: None)
    assert payouts.run() == [] and not payouts._seen["done"]
    monkeypatch.setattr(borrow, "look", good)
    with db.session() as s:
        s.add(db.Thesis(id=77, ticker="PAYS", driver="d", mechanism="", direction="long", probability=.5, expected_move_pct=5, horizon_days=10, tier="small", status="open"))
        s.add(db.Proposal(thesis_id=77, symbol="PAYS", side="buy", qty=1, entry_ref_price=1, notional=1, state="filled", client_order_id="held"))
    assert payouts.run() == [] and world_rejects[-1][3] == "we hold it"


def test_the_habit_of_the_last_three_quarters(monkeypatch):
    def paid(*days, amount=.48):
        ev = {str(i): {"date": dt.datetime.fromisoformat(f"{d}T14:30").replace(tzinfo=dt.UTC).timestamp(), "amount": amount} for i, d in enumerate(days)}
        monkeypatch.setattr(market, "chart", lambda *a, **k: {"meta": {"gmtoffset": -18000}, "events": {"dividends": ev}})
        return payouts.habit("STWD", dt.date(2027, 3, 31))
    assert paid("2026-03-31", "2026-06-30", "2026-09-30", "2026-12-31") == .48
    assert paid("2026-06-30", "2026-09-29", "2026-12-31") is None                      # a day early once: no habit
    assert paid("2026-06-30", "2026-12-31") is None and paid("2026-06-30", "2026-09-30", "2026-10-30", "2026-12-31") is None and paid() is None


def test_habit_is_asked_only_before_the_last_session_of_a_month(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(payouts, "get_settings", lambda: type("S", (), {"knowledge_dir": tmp_path}))
    (tmp_path / "payers.json").write_text(json.dumps({"last_session_of_the_quarter": ["AAA", "BBB", "CCC"]}))
    monkeypatch.setattr(payouts, "habit", lambda t, day: asked.append(t) or (1 / 0 if t == "BBB" else .5 if t == "AAA" else None))
    assert payouts._by_habit(dt.date(2027, 3, 30)) == {} and not asked
    assert payouts._by_habit(dt.date(2027, 3, 31)) == {"AAA": [.5, ""]} and asked == ["AAA", "BBB", "CCC"]


def test_the_whole_paper_is_searched_not_only_the_part_the_models_read(monkeypatch):
    long = "RESULTS " + "word " * 3000 + "The Board declared a dividend of $0.48 per share to stockholders of record as of March 15, 2027."
    monkeypatch.setattr(filings, "_get", lambda u: long)
    whole: list[str] = []
    text = filings.body("8-K", [("8-K", "a"), ("EX-99.1", "b")], ["2.02"], whole)
    assert "of record" not in text and payouts.parse("\n".join(whole), DAY) == {"2027-03-15": .48}


def test_only_written_down_until_it_has_shown_more(desk, monkeypatch):
    monkeypatch.setattr(payouts, "_cfg", lambda: YES | {"trade": False})
    told("PAYS", .60), told("DEAR", .7)
    assert payouts.run() == [] and theses() == []
    why = {r[0]: r[3] for r in world_rejects}
    assert why["PAYS"].startswith("only written down") and "lending costs 1% a year" in why["PAYS"] and why["DEAR"] == "borrowing costs 60% a year"


def test_a_case_is_not_lost_when_the_price_does_not_come(desk, monkeypatch):
    from tradebot import ledger
    monkeypatch.setattr(payouts, "_cfg", lambda: YES | {"trade": False})
    told("PAYS", .60)
    got = []
    monkeypatch.setattr(ledger, "reject", lambda *a, **k: got.append((a, k)) and None)
    payouts.run()
    monkeypatch.setattr(ledger, "reject", lambda *a, **k: got.append((a, k)) or {"id": 1})
    payouts.run(), payouts.run()
    assert len(got) == 2 and got[1][1]["dividend"] == .6
