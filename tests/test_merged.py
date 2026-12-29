"""Where the repairs of 29 December 2026 meet: one side had changed what the other still took for granted."""
import datetime as dt

from tradebot import brain, cards, db, evaluate, explore, llm, newspaper, page, review, simbroker
from test_cards import ASK, FULL, Reader, desk as card_desk, get, ready, said  # noqa: F401
from test_newspaper import NOW, desk, item  # noqa: F401
from test_orders import _one, _open
from test_pipeline import world  # noqa: F401
from test_research_queue import _flag, _pick


def test_what_the_diary_wants_today_goes_out_though_the_newspaper_spent_the_hours_money(desk, monkeypatch):  # noqa: F811
    """The newspaper is paid at 11:05 from the same money as the scouts. The diary's 12:00 entry then waited until 14:00, after the readers and shortly before New York opens."""
    sent = []
    monkeypatch.setattr(explore, "allowance_left", lambda: -.4)
    monkeypatch.setattr(explore, "_pool", type("P", (), {"submit": lambda self, f, i: sent.append(i)})())
    with db.session() as s:
        for kind, angle in (("free", "a walk"), ("lookup", "three boxes"), ("lookup", f"{cards.ONE} its size"), ("paper", "a find"), ("diary", "due at noon")):
            s.add(db.Mission(kind=kind, angle=angle, brief="b", seeds=[], status="queued"))
    assert explore.dispatch() == 3
    with db.session() as s:
        assert [s.get(db.Mission, i).angle for i in sent] == ["due at noon", f"{cards.ONE} its size", "a find"]


def test_what_a_new_search_brings_from_before_is_not_in_todays_paper(desk):  # noqa: F811
    """A changed address makes every search a new one: its first answer is three days of old headlines, which the collector marks and the newspaper printed as today's."""
    old = {"triaged": True, "triage": {"reason": "older than this search"}}
    with db.session() as s:
        item(s, "news/y", "Dam broke the day before yesterday", published_at=NOW - dt.timedelta(hours=50), **old)
        item(s, "news/y", "Mill closed last night", published_at=NOW - dt.timedelta(hours=14), **old)
        item(s, "news/y", "Quarry floods", published_at=NOW - dt.timedelta(hours=50))                 # an old search found it only now
        item(s, "news/y", "Bridge shut, no day given")
    text, _ = newspaper.paper(NOW - dt.timedelta(hours=24))
    assert "Dam broke" not in text and all(x in text for x in ("Mill closed", "Quarry floods", "Bridge shut"))


def test_an_outage_still_costs_no_try_after_sonnet_picks_the_idea_again(world):  # noqa: F811
    """Research no longer counts an outage as a try. The new pick on the same stock copied the marks without their "(API down)"."""
    with db.session() as s:
        old = _pick(s, "XYZ", .6, notes="interrupted interrupted (API down) interrupted (API down) interrupted (API down)")
    _flag(kind="data")
    assert evaluate.run() == 1
    lid = brain._queue("evaluated")[0]
    assert lid != old
    with db.session() as s:
        s.get(db.Lead, lid).status = "researching"
    brain.put_back(lid)                                     # its second real try of four
    with db.session() as s:
        assert s.get(db.Lead, lid).status == "new"


def test_the_daily_message_counts_a_dividend_as_the_page_does(world, monkeypatch):  # noqa: F811
    """The page counts what a fund paid and what a loan cost since the bookkeeping was mended, the message on the phone the price alone: two results for one bet on one day."""
    _, prices = world
    monkeypatch.setattr(review, "_spy_change", lambda since: 0.0)
    _open("XYZ")
    with db.session() as s:
        db.kv_set(s, "sim_borrow_paid", simbroker.json.dumps({"XYZ": -4 * _one("XYZ").qty}))
    prices["XYZ"] = 98.0
    p = next(p for p in simbroker.SimBroker().positions() if p["symbol"] == "XYZ")
    made = float(p["unrealized_pl"]) + p["paid"]
    assert float(p["unrealized_pl"]) < 0 < made and f"open bets {page._plus(made)}," in "\n".join(page._now())
    assert f"together {review._usd(made)}" in review.brief() and f"({review._usd(made)})" in page._holding()[0]


def test_an_outage_does_not_make_the_newspaper_forget_that_its_answer_was_cut_off(desk):  # noqa: F811
    """Cut off at high effort, so the last try is made with less thinking. If the API was away in between, it was made at high effort again."""
    for e in (llm.CutShort("answer cut off at 32000 tokens"), llm.KeysRejected("no key works"), None):
        desk["raise"] = e
        try:
            newspaper.run()
        except RuntimeError:
            pass
    assert [c[4]["effort"] for c in desk["calls"]] == ["high", "medium", "medium"]


def test_a_story_that_comes_in_while_the_first_reader_asks_his_question_is_read(card_desk, monkeypatch):  # noqa: F811
    """It joined the card after he had the text and before his question went out. Nobody knew the fact, his word about the old text stood, and the card was closed with a story on it that no reader had seen."""
    class Joins(Reader):
        def parse(self, purpose, *a, **k):
            if purpose == "reader_card_a" and not any(p == purpose for p, _ in self.log["calls"]):
                cards.add("CART.DE", "short", FULL(what="Its largest customer, a brewery in Riga, cancels the yearly contract"), "free", 4)
            return super().parse(purpose, *a, **k)
    monkeypatch.setattr(explore, "may_answer", lambda: True)
    monkeypatch.setattr(brain, "claude", lambda: Joins(card_desk, reader_card_a=dict(trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%", missing_fact=ASK, chance_it_turns=.3)))
    monkeypatch.setattr(cards, "claude", brain.claude, raising=False)
    i = ready()
    cards.read()
    said(i, answer="not found", looked_in="annual report 2025")
    cards.advance()
    cards.read()
    assert get(i).boxes["also"] and [p for p, _ in card_desk["calls"]].count("reader_card_a") == 2
