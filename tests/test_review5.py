"""What the review of 28 December 2026 found in fund_rights and in the readers' thin shorts."""
import datetime as dt

import pytest
import test_cards as tc
from test_fundrights import END, PAPER, REC, answer, desk, hit  # noqa: F401
from test_newshares import series, world  # noqa: F401
from test_orders import _one
from test_pipeline import _thesis
from test_pipeline import world as account  # noqa: F401
from test_scoreboard import add, read, shorts_and_others
from test_scoreboard import desk as board  # noqa: F401

from tradebot import borrow, cards, datatools, db, execution, fundrights, ledger, llm, readers, scan, scoreboard, simbroker
from tradebot.config import load_yaml

OFF = "The Fund today announced that it has withdrawn its previously announced rights offering because of market conditions."
carddesk = tc.desk


def papers(monkeypatch, texts, down=()):
    """Paper n has texts[n]; those in `down` do not come. The model says what stands there."""
    def text(url, hour):
        n = int(url.split("/")[-2][-6:])
        if n in down:
            raise TimeoutError()
        return texts[n]

    class Model:
        def parse(self, purpose, model, system, user, schema, **k):
            if "withdrawn" in user:
                return answer(offer=False, called_off=True, record_date="", record_words="", last_day="", last_words="")
            rec, end = ("2027-01-06", "January 6, 2027") if "January 6, 2027" in user else ("2026-12-21", REC), ("2027-01-21", "January 21, 2027") if "January 21, 2027" in user else ("2027-01-14", END)
            return answer(record_date=rec[0], record_words=f"common shareholders of record as of the close of business on {rec[1]}", last_day=end[0], last_words=f"The Offer will expire at 5:00 PM Eastern Time on {end[1]}")
    monkeypatch.setattr(datatools, "_sec_text", text)
    monkeypatch.setattr(llm, "claude", Model)
    fundrights._asked["at"] = 0.0


def state():
    with db.session() as s:
        return [(t.ticker, t.status) for t in s.scalars(db.select(db.Thesis))]


@pytest.mark.parametrize("second,goes", [(OFF, True), (PAPER.format(r="January 6, 2027", e="January 21, 2027"), True), (PAPER.format(r=REC, e="January 21, 2027"), False)])
def test_a_short_ends_when_its_offer_is_called_off_or_begins_anew_but_not_when_it_is_only_longer(desk, monkeypatch, second, goes):  # noqa: F811
    first = PAPER.format(r=REC, e=END)
    papers(monkeypatch, {1: first})
    assert len(fundrights.run()) == 1
    with db.session() as s:
        s.add(db.Proposal(thesis_id=1, symbol="GAB", side="sell", qty=1, entry_ref_price=6, notional=6, client_order_id="o", state="approved"))
    desk["hits"] = [hit(n=1), hit(n=2, day="2026-12-23")]
    papers(monkeypatch, {1: first, 2: second})
    assert fundrights.run() == [] and state() == [("GAB", "killed" if goes else "open")]
    with db.session() as s:
        assert s.scalars(db.select(db.Proposal)).one().state == ("canceled" if goes else "approved")


def test_a_paper_that_came_late_does_not_undo_a_later_one(desk, monkeypatch):  # noqa: F811
    first, texts = PAPER.format(r=REC, e=END), {}
    for second, want in ((OFF, None), (PAPER.format(r=REC, e="January 21, 2027"), "2027-01-21")):
        with db.session() as s:
            db.kv_set(s, fundrights.KEY, "{}")
        desk["hits"], texts = [hit(n=1), hit(n=2, day="2026-12-23")], {1: first, 2: second}
        papers(monkeypatch, texts, down=(1,))
        assert fundrights.offers().get("GAB", {}).get("last") == want
        papers(monkeypatch, texts)
        assert fundrights.offers().get("GAB", {}).get("last") == want


def test_half_a_list_is_not_read(desk, monkeypatch):  # noqa: F811
    papers(monkeypatch, {1: PAPER.format(r=REC, e=END)})
    real = datatools._efts
    monkeypatch.setattr(datatools, "_efts", lambda ask, turns=3: None if ask["q"] == fundrights.SEARCHES[1] else real(ask))
    assert fundrights.offers() == {} and fundrights._asked["at"] == 0
    monkeypatch.setattr(datatools, "_efts", real)
    assert "GAB" in fundrights.offers()


def test_whose_offer():
    s = fundrights._symbol
    assert s(["GABELLI EQUITY TRUST INC  (GAB, GAB-PG, GAB-RI)  (CIK 0000794685)"]) == "GAB" and s(["ABRDN INCOME FUND (USA)  (ACP, ACP-PA)  (CIK 0000000001)"]) == "ACP"
    assert s(["FUND (USA)  (CIK 0000000001)"]) is None and s([]) is None and s(["SOME ADVISER LLC  (CIK 0000000002)", "GDL FUND  (GDL)  (CIK 0000000003)"]) == "GDL"
    assert s(["GDL FUND  (GDL, GDL-PC)  (CIK 0001378701)", "GABELLI EQUITY TRUST INC  (GAB)  (CIK 0000794685)"]) is None


@pytest.mark.parametrize("now,why", [({}, "no list"), ({"THN": (1.5, 500)}, "only 500 shares"), ({"THN": (45.0, 500_000)}, "costs 45%"), ({"THN": (1.5, 150_000)}, None)])
def test_a_thin_short_needs_the_list_at_the_opening_too(account, monkeypatch, now, why):  # noqa: F811
    _, prices = account
    prices["THN"], lent = 4.0, {"v": {"THN": (1.5, 3_700_000)}}
    monkeypatch.setattr(borrow, "table", lambda *a, **k: lent["v"])
    execution.propose_for_thesis(_thesis("THN", direction="short", source="readers", swing=5.0, **readers.terms("short", dict(ticker="THN", price_usd=4.0, dv=5e6), load_yaml("strategy.yaml")["readers"]["exits"])))
    lent["v"] = now
    execution.execute_approved()
    assert _one("THN").state == ("canceled" if why else "submitted") and (why or "") in (_one("THN").note or "")


def test_a_fund_is_not_shorted_without_the_list_but_an_ordinary_share_is(account, monkeypatch):  # noqa: F811
    _, prices = account
    prices |= {"GAB": 6.0, "BIG": 60.0}
    monkeypatch.setattr(borrow, "table", lambda *a, **k: {})
    for tk, src in (("GAB", "fund_rights"), ("BIG", "readers")):
        execution.propose_for_thesis(_thesis(tk, direction="short", source=src, **({"max_borrow_fee_pct": 10} if src == "fund_rights" else {})))
    execution.execute_approved()
    assert _one("GAB").state == "canceled" and "no list" in _one("GAB").note and _one("BIG").state == "submitted"


def test_the_line_of_thin_shorts_counts_only_trades_and_their_real_costs(board, monkeypatch):  # noqa: F811
    shorts_and_others(board, (8, 14, 20, 26))
    for d in (8, 14, 20, 26):
        for i in range(10, 16):
            add(board, f"T{i}", d, read("short"), read("short"), True, True if i < 13 else None, 5.0, thin=True)
    monkeypatch.setattr(simbroker, "round_trip", lambda *a: .021)
    scoreboard.update()
    assert "(judge at 30: cheap_shorts.md): 12 on 4 days" in scoreboard.summary()
    thin = [r for r in ledger.load("reads") if r.get("thin")]
    assert {r["cost"] for r in thin if r["traded"]} == {2.1} and {r["cost"] for r in thin if not r["traded"]} == {.2} and {r["cost"] for r in ledger.load("reads") if not r.get("thin")} == {.2}


def test_a_thin_short_from_a_card_says_so_on_file(carddesk, monkeypatch):
    monkeypatch.setattr(borrow, "look", lambda tk: (1.5, 3_700_000))
    info = dict(tc.BIG, price_usd=4.0, dv=1.2e7, full_sessions=1, move=.4)
    monkeypatch.setattr(readers, "quote", lambda tk: ([], info | {"ticker": tk}))
    monkeypatch.setattr(cards, "packet", lambda c: (f"CASE C{c.id} {c.ticker} x", info | {"ticker": c.ticker}))
    monkeypatch.setattr(cards, "claude", lambda: tc.Reader(carddesk))
    cards.add("CART", "short", tc.FULL(), "free", 5)
    cards.advance()
    assert len(cards.read()) == 1
    with db.session() as s:
        assert s.scalars(db.select(db.Decision).where(db.Decision.kind == "card_read")).one().payload["thin"] is True
        assert s.scalars(db.select(db.Thesis)).one().meta["exits"]["risk_multiplier"] == .25
