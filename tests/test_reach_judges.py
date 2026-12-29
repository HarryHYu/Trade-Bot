"""What the judging calls really get to read (29 December 2026): each of these was missing or garbled in the text that went out."""
import datetime as dt
from types import SimpleNamespace

import pytest

from tradebot import cards, company, db, evaluate, facts, happened, ledger, market, readers, simbroker


def bars(price, hour, n=70):
    """Sessions of an exchange that opens at this hour UTC; the last one on Thursday, 17 December 2026, UTC."""
    days, d = [], dt.datetime(2026, 12, 17, hour)
    while len(days) < n:
        days = [d, *days] if d.weekday() < 5 else days
        d -= dt.timedelta(days=1)
    return [dict(t=t, o=price, h=price * 1.01, l=price * .99, c=price + k % 3, v=1e6) for k, t in enumerate(days)]


@pytest.fixture
def quiet(monkeypatch):
    monkeypatch.setattr(readers, "_headlines", lambda *a: [])
    monkeypatch.setattr(facts, "no_buy", lambda t: [])
    monkeypatch.setattr(readers, "_done", lambda b, s: b)


def test_a_price_in_seoul_is_written_in_full_and_with_its_dollars(quiet, monkeypatch):
    b = bars(41250, 0)
    monkeypatch.setattr(market, "bars", lambda *a: b)
    text = "\n".join(readers.tape("035720.KS", "Kakao", b, dict(ticker="035720.KS", price_usd=30.83, dv=5e7)))
    assert "e+0" not in text and "close 41250 in its own currency ($30.83); 1d" in text and ":41251 " in text
    assert "e+0" not in readers._backdrop() and "41250" in readers._backdrop()
    assert facts.reaction_line(dict(before=57786.4, before_day="2026-12-22", now=58300, move=.9, full_sessions=3)).startswith("last close before the news 57786 (2026-12-22), now 58300 (")
    us = "\n".join(readers.tape("XYZ", "Xyz", bars(25.5, 14), dict(ticker="XYZ", price_usd=25.5, dv=5e7)))
    assert "close 25.5; 1d" in us                                        # an American case reads as it did in the test of the readers


def test_a_session_in_sydney_has_the_day_of_sydney(quiet, monkeypatch):
    b = bars(24.5, 23)                                                   # opens at 23:00 UTC of the day before
    monkeypatch.setattr(market, "bars", lambda *a: b)
    text = "\n".join(readers.tape("NXT.AX", "Nextdc", b, dict(ticker="NXT.AX", price_usd=16.0, dv=5e7)))
    assert "last completed session 2026-12-18" in text and " 12-18:" in text and " 12-13:" not in text       # 13 December was a Sunday
    assert facts.reaction("NXT.AX", dt.datetime(2026, 12, 18, 9), b)["before_day"] == "2026-12-18"
    assert facts.day_of("STB.VN", dt.datetime(2026, 12, 28, 2, 15)) == dt.date(2026, 12, 28)                 # its hours are not listed here, New York's would make it the 27th
    assert facts.day_of("XYZ", dt.datetime(2026, 12, 28, 14, 30)) == dt.date(2026, 12, 28)


def test_the_readers_see_the_size_of_a_company_abroad(monkeypatch):
    monkeypatch.setattr(company, "size", lambda s: dict(value=2.49e9, sales=1.47e9, price=24.0, bars=[]))
    monkeypatch.setattr(facts, "shares_outstanding", lambda t: None)
    assert cards._worth("MTRS.ST", 24.0) == ["from Yahoo, in dollars: market value $2.49 billion, yearly sales $1.47 billion"]
    monkeypatch.setattr(facts, "shares_outstanding", lambda t: "48.9M shares outstanding on 2026-10-31 (cover of the 10-Q)")
    assert "from Yahoo" not in " ".join(cards._worth("HUBG", 31.4))
    monkeypatch.setattr(facts, "shares_outstanding", lambda t: None)
    monkeypatch.setattr(company, "size", lambda s: 1 / 0)
    assert cards._worth("MTRS.ST", 24.0) == []


def test_whoever_chooses_sees_what_the_finder_wrote_and_not_where_nobody_found_it(monkeypatch):
    asked = []
    monkeypatch.setattr(cards, "_measure", lambda c: {})
    monkeypatch.setattr(cards, "claude", lambda: SimpleNamespace(parse=lambda p, m, s, user, f, **k: asked.append(user) or f(order=[2, 1])))
    looked = "NOT FOUND, looked in: " + "the annual report; " * 15
    c = lambda i, link: SimpleNamespace(id=i, ticker="AAA", lean="long", via="free", surprise=3, boxes=dict(what="w", seen="2026-12-20", link=link, size=looked))
    cards._choose([c(1, looked + ". The finder wrote, without a source that holds: Surgery Partners is the target."), c(2, "OWN EVENT: its own plant")], 1)
    assert "link: NOT FOUND; its finder wrote: Surgery Partners is the target. |" in asked[0] and "link: OWN EVENT: its own plant |" in asked[0] and "size: NOT FOUND, looked in: the annual" in asked[0]


def test_a_case_that_does_not_come_back_is_not_promised_to_come_back():
    """The case says "it does not come back", the form said that he gets it again with the answer."""
    case = cards.read_form(form="short").model_json_schema()["$defs"]["CardRead"]["properties"]["missing_fact"]["description"]
    assert "once: if there is no such fact, or the case already says that something was asked afterwards, write 'none'" in case


@pytest.mark.parametrize("text, only", [
    ("Full-December exports rise under 60%, or Samsung's preliminary Q4 operating profit falls below its Q3 figure.", False),       # a reader's own words, 28 December 2026
    ("KBA data show Volkswagen registrations fell more than 15% in December", False), ("Kpler counts tanker transits through Hormuz that stay below 20 a day", False),
    ("TrendForce says DRAM contract prices rise at least 30% in January", False),
    ("Fervo will not have announced financial close of the DOE loan of up to $4.8B by early February 2027.", False),       # the same, 28 December 2026
    ("It falls 5% after earnings", True), ("After earnings it falls 5%", True), ("After weak earnings the stock falls 5%", True), ("December sales disappoint and the shares fall 10%", True),
    ("The share price holds above $5 on strong orders", True)])
def test_a_figure_that_somebody_publishes_is_no_share_price(text, only):
    assert readers.price_only(text) is only


def test_whoever_fills_in_the_form_knows_what_was_asked(tmp_path, monkeypatch):
    """He got the notes alone: neither the event nor the last day, so a strike of 4 February was no answer to one "by 31 January"."""
    seen = {}
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path)
    monkeypatch.setattr(ledger, "_today", lambda: "2027-02-08")
    monkeypatch.setattr("tradebot.budget.left", lambda g=None: 1.0)
    monkeypatch.setattr(happened, "_day", [None, 0])
    monkeypatch.setattr("tradebot.telegram.send_later", lambda *a, **k: None)
    monkeypatch.setattr(market, "name", lambda s: "Deutsche Lufthansa AG")
    monkeypatch.setattr(happened, "claude", lambda: SimpleNamespace(agent=lambda p, m, s, user, *a, **k: seen.update(agent=user) or "THE PAGE https://x.com/a",
                                                                   parse=lambda p, m, s, user, form, **k: seen.update(form=user) or form(happened="no", url="https://x.com/a", why="none before February")))
    ledger.save("leads", [dict(id="L1", ticker="LHA.DE", stance="long", flagged="2026-12-28", idea="i", should="SWISS pilots hold a strike that cancels scheduled flights", by="2027-01-31", p_happens=.3)])
    assert happened.run() == 1 and "Company: Deutsche Lufthansa AG (LHA.DE)" in seen["agent"]
    assert all(x in seen["form"] for x in ("SWISS pilots hold a strike", "Written down on: 2026-12-28", "Last day: 2027-01-31", "THE PAGE https://x.com/a"))


def item(text, source="notices/HK", title="SANY INT'L 0631.HK: PROFIT WARNING"):
    return db.Item(source=source, source_tier=1, external_id=title, title=title, text=text, published_at=db.utcnow() - dt.timedelta(hours=1), triaged=True)


NOTICE = ("[PDF, 3 pages]\nHong Kong Exchanges and Clearing Limited and The Stock Exchange of Hong Kong\nLimited take no responsibility for the contents of this announcement, make no\nrepresentation as to its accuracy or "
          "completeness and expressly disclaim any liability\nwhatsoever for any loss howsoever arising from or in reliance upon the whole or any part\nof the contents of this {}.\nSANY HEAVY EQUIPMENT (Stock Code: 631) " + "x " * 300 + "impairment of RMB1.8 billion")
GOOGLE = '<a href="https://news.google.com/rss/articles/CBMi' + "A" * 700 + '" target="_blank">Tankers catch fire</a>&nbsp;&nbsp;<font color="#6f6f6f">Reuters</font>'


def test_the_words_of_an_item_are_its_words():
    for kind in ("announcement", "joint announcement"):
        said = evaluate._said(item(NOTICE.format(kind)))
        assert said.startswith("[PDF, 3 pages] SANY HEAVY") and "disclaim" not in said and said.endswith("impairment of RMB1.8 billion")
    assert evaluate._said(item(GOOGLE, "news/oil", "Tankers catch fire - Reuters")).startswith("Tankers catch fire Reuters")
    assert evaluate._said(item("Big news today and more", "news/oil", "Big news today and more")) == "" == evaluate._said(item(None))
    assert evaluate._said(item("RELEASE: a <b>good</b> year THE REPORT ITSELF: Item 1.01 terms", "sec/8-K")) == "RELEASE: a good year THE REPORT ITSELF: Item 1.01 terms"


def test_the_emergency_filter_sees_the_move_since_the_news_and_what_the_desk_said(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/e.db")
    with db.session() as s:
        ids = []
        for tk, it in (("SGRY", item(GOOGLE, "news/takeovers", "UnitedHealth bids for Surgery Partners - WSJ")), ("0631.HK", item(NOTICE.format("announcement")))):
            s.add(it)
            s.flush()
            s.add(lead := db.Lead(item_id=it.id, tickers=[tk], theme="t", signal_kind="official", priority=.4, urgency="now", summary=""))
            s.flush()
            ids.append(lead.id)
    asked, broken = [], []
    monkeypatch.setattr(facts, "brief", lambda rows, seconds=60: broken[0] if broken else {r: f"{r[0]} +0.9% since the news | desk before: a rival renewed $28 on 22 December" for r in rows})
    monkeypatch.setattr(market, "snapshot", lambda t: dict(ret_5d_pct=1.0, volume_5d_vs_60d=1.1))
    monkeypatch.setattr(simbroker, "market_open", lambda t: t == "SGRY")
    monkeypatch.setattr(evaluate, "claude", lambda: SimpleNamespace(parse=lambda p, m, s, user, form, **k: asked.append(user) or form(verdicts=[])))
    evaluate.emergency_check(ids)
    assert "SGRY: SGRY +0.9% since the news | desk before: a rival renewed $28 on 22 December | its exchange is open now, 5d 1.0%" in asked[0] and "its exchange is shut now" in asked[0]
    assert "CBMi" not in asked[0] and "disclaim" not in asked[0] and "impairment of RMB1.8 billion" in asked[0]
    monkeypatch.setattr(facts, "brief", lambda *a, **k: 1 / 0)
    evaluate.emergency_check(ids)
    assert "SGRY: price: no data | its exchange is open now" in asked[1]
