import datetime as dt
import json

import pytest
from test_newshares import NOW, series, theses, world, world_rejects  # noqa: F401

from tradebot import borrow, datatools, db, fundrights, llm, market, scan

PAPER = ("GABELLI EQUITY TRUST. The Fund announced that its Board has approved a rights offering. The Fund will issue transferable rights to its common shareholders of record as of the close of business on {r} "
         "(the \"Record Date\"). Three rights entitle the holder to buy one new common share. The Offer will expire at 5:00 PM Eastern Time on {e}, unless extended. The Subscription Price will be 95% of the market price. "
         "Shareholders who exercise all their rights may use the over-subscription privilege. The monthly distribution is paid to shareholders of record as of December 31, 2026. Information Agent: Georgeson.")
REC, END = "December 21, 2026", "January 14, 2027"


def answer(**k):
    a = dict(offer=True, called_off=False, fund=True, record_date="2026-12-21", record_words=f"common shareholders of record as of the close of business on {REC} (the \"Record Date\")", last_day="2027-01-14",
             last_words=f"The Offer will expire at 5:00 PM Eastern Time on {END}, unless extended.")
    return fundrights.Offer(**(a | k))


def hit(tk="GAB", n=1, day="2026-12-22", names=None):
    return {"_id": f"0001829126-26-{n:06d}:x.htm", "_source": {"display_names": names or [f"SOME FUND INC  ({tk}, {tk}-PG)  (CIK 0000794685)"], "ciks": ["0000794685"], "file_date": day, "form": "497AD"}}


@pytest.fixture
def desk(world, monkeypatch):  # noqa: F811
    world.update(GAB=series(1, price=6, vol=1e6), THIN=series(1, vol=1e4), DEAR=series(1, price=6, vol=1e6))
    world["hits"], world["reads"] = [hit()], []
    fundrights._asked["at"] = 0.0
    fundrights._told.clear()
    monkeypatch.setattr(fundrights, "utcnow", lambda: NOW)
    monkeypatch.setattr(scan, "last_session", lambda: dt.date(2026, 12, 22))
    monkeypatch.setattr(datatools, "_efts", lambda ask, turns=3: None if world["hits"] is None else {"hits": world["hits"][ask["from"]:], "total": {"value": len(world["hits"])}})
    monkeypatch.setattr(datatools, "_sec_text", lambda url, hour: PAPER.format(r=REC, e=END))
    fees = {"DEAR": (40.0, 100000)}
    monkeypatch.setattr(borrow, "look", lambda tk: fees.get(tk, (1.2, 100000)))
    monkeypatch.setattr(fundrights.ledger, "reject", lambda *a, **k: world_rejects.append(a) or {"id": 1})

    class Model:
        def parse(self, purpose, model, system, user, schema, **k):
            world["reads"].append(user)
            return world.get("answer") or answer()
    monkeypatch.setattr(llm, "claude", Model)
    monkeypatch.setattr(fundrights, "_cfg", lambda: dict(enabled=True, trade=True, min_price=3, min_dollar_volume_usd=1e6, max_borrow_fee_pct=10, at_least=5, at_latest=8, max_open=4, exits={"stop_pct": 10}))
    return world


def test_only_the_places_with_days_go_to_the_model():
    text = PAPER.format(r=REC, e=END)
    assert "Record Date" in fundrights.excerpts(text)
    assert fundrights.excerpts("The Fund sells common shares at the market through a sales agent. " * 200) == ""
    long = text + " Nothing of interest is said here." * 2000 + f" Holders of record on {REC} receive the rights."
    assert len(fundrights.excerpts(long)) < 5000 and fundrights.excerpts(long).endswith("receive the rights.")


def test_a_day_counts_only_if_the_paper_says_it(desk):
    text, day = PAPER.format(r=REC, e=END), dt.date(2026, 12, 22)
    assert fundrights.read(text, day) == {"record": "2026-12-21", "last": "2027-01-14"}
    for wrong in (dict(offer=False), dict(fund=False), dict(called_off=True), dict(record_date=""), dict(record_date="2026-12-31"), dict(record_words="shareholders of record on December 21, 2026, as we all know"), dict(last_day="2027-01-15"),
                  dict(last_words=""), dict(last_day="next year")):
        desk["answer"] = answer(**wrong)
        assert fundrights.read(text, day) is None, wrong
    n = len(desk["reads"])
    assert fundrights.read("A plain prospectus without any such thing.", day) is None and len(desk["reads"]) == n        # not even asked


def test_the_share_is_sold_from_the_second_session_after_the_record_day_and_only_once(desk, monkeypatch):
    monkeypatch.setattr(scan, "last_session", lambda: dt.date(2026, 12, 21))
    assert fundrights.run() == []                                 # tomorrow the share only loses the right
    monkeypatch.setattr(scan, "last_session", lambda: dt.date(2026, 12, 22))
    assert len(fundrights.run()) == 1 and theses() == [("GAB", "short", "fund_rights", "next_open")]
    with db.session() as s:
        m = s.scalars(db.select(db.Thesis)).one().meta
    assert m["out"] == "2027-01-14" and m["time_stop_days"] == 14 and m["max_borrow_fee_pct"] == 10          # in on 23 December; 24, 28 to 31 December, 4 to 13 January; bought back on the 14th
    assert fundrights.run() == [] and len(desk["reads"]) == 1          # one paper, read once


def test_too_late_too_dear_too_thin_and_no_price(desk, monkeypatch):
    monkeypatch.setattr(scan, "last_session", lambda: dt.date(2027, 1, 7))
    assert fundrights.run() == [] and world_rejects == []           # four sessions left
    monkeypatch.setattr(scan, "last_session", lambda: dt.date(2027, 1, 6))
    assert fundrights.run() == [] and world_rejects == []           # it began too long ago (nine sessions after the usual first one)
    monkeypatch.setattr(scan, "last_session", lambda: dt.date(2026, 12, 22))
    desk["hits"], fundrights._asked["at"] = [hit("DEAR", 2), hit("THIN", 3), hit(names=["NO SYMBOL FUND  (CIK 0000000001)"], n=4)], 0.0
    with db.session() as s:
        db.kv_set(s, fundrights.KEY, "{}")
    good = market.bars
    monkeypatch.setattr(market, "bars", lambda *a, **k: (_ for _ in ()).throw(LookupError("no answer")))
    assert fundrights.run() == [] and world_rejects == []
    monkeypatch.setattr(market, "bars", good)
    assert fundrights.run() == [] and {(r[0], r[3]) for r in world_rejects} == {("DEAR", "borrowing costs 40% a year"), ("THIN", "too cheap or too little traded")}
    assert fundrights.run() == [] and len(world_rejects) == 2
    desk["hits"], fundrights._asked["at"] = [hit("GAB", 5)], 0.0
    monkeypatch.setattr(fundrights.ledger, "reject", lambda *a, **k: None)                 # no price just now: on the next pass again
    monkeypatch.setattr(borrow, "problem", lambda tk, most: "only 0 shares to borrow")
    assert fundrights.run() == []
    monkeypatch.setattr(borrow, "problem", lambda tk, most: "")
    assert len(fundrights.run()) == 2 and {t[0] for t in theses()} == {"GAB", "DEAR"}          # the dear one has become cheap in time


def test_a_search_that_does_not_answer_is_asked_again_and_what_is_known_stays(desk, monkeypatch):
    desk["hits"] = None
    assert fundrights.offers() == {} and fundrights._asked["at"] == 0
    desk["hits"] = [hit()]
    assert fundrights.offers()["GAB"]["last"] == "2027-01-14" and fundrights._asked["at"] > 0
    desk["hits"] = None
    fundrights._asked["at"] = 0.0
    assert "GAB" in fundrights.offers()
    for wrong in (TimeoutError(), llm.BudgetExceeded("empty"), llm.CutShort("too long")):
        monkeypatch.setattr(datatools, "_sec_text", lambda url, hour, e=wrong: (_ for _ in ()).throw(e))
        desk["hits"], fundrights._asked["at"] = [hit("NEW", 9)], 0.0
        fundrights.offers()
        with db.session() as s:
            assert json.loads(db.kv_get(s, fundrights.KEY))["tries"] == {"0001829126-26-000009:x.htm": int(isinstance(wrong, llm.CutShort))}        # an outage is not the paper's fault
    assert "NEW" not in fundrights.offers() and fundrights._asked["at"] > 0                 # again in three hours, not in ten minutes
    with db.session() as s:
        assert "0001829126-26-000009:x.htm" not in json.loads(db.kv_get(s, fundrights.KEY))["read"]
    for _ in range(3):
        fundrights._asked["at"] = 0.0
        fundrights.offers()
    monkeypatch.setattr(datatools, "_sec_text", lambda url, hour: PAPER.format(r=REC, e=END))
    fundrights._asked["at"] = 0.0
    assert "NEW" not in fundrights.offers()                         # four useless answers: left alone


def test_a_later_paper_with_a_new_last_day_counts(desk):
    desk["hits"] = [hit(n=1), hit(n=2, day="2026-12-23")]
    said = iter([answer(), answer(last_day="2027-01-21", last_words="The Offer will expire at 5:00 PM Eastern Time on January 21, 2027")])
    text = iter([PAPER.format(r=REC, e=END), PAPER.format(r=REC, e="January 21, 2027")])
    import unittest.mock as m
    with m.patch.object(datatools, "_sec_text", lambda url, hour: next(text)), m.patch.object(llm, "claude", lambda: type("M", (), {"parse": lambda self, *a, **k: next(said)})()):
        assert fundrights.offers()["GAB"]["last"] == "2027-01-21"


def test_an_offer_that_is_called_off_is_forgotten(desk, monkeypatch):
    assert "GAB" in fundrights.offers()
    desk["hits"], fundrights._asked["at"] = [hit(n=1), hit(n=2, day="2026-12-23")], 0.0
    monkeypatch.setattr(datatools, "_sec_text", lambda url, hour: "The Gabelli Equity Trust today announced that it has withdrawn its previously announced rights offering because of market conditions.")
    desk["answer"] = answer(offer=False, called_off=True, record_date="", record_words="", last_day="", last_words="")
    assert fundrights.offers() == {} and fundrights.run() == []


def test_a_loan_that_becomes_cheap_in_time_still_counts(desk, monkeypatch):
    desk["hits"] = [hit("DEAR", 2)]
    assert fundrights.run() == [] and fundrights.run() == [] and len(world_rejects) == 1
    monkeypatch.setattr(borrow, "look", lambda tk: (2.0, 100000))
    assert len(fundrights.run()) == 1
