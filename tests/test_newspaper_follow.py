"""What the shares did after the finds of the newspaper's reader (newspaper.follow): counted beside the events, and nowhere else."""
import datetime as dt
import json

import pytest

from tradebot import db, ledger, market, newspaper, page, readers, review, scoreboard, simbroker, telegram
from test_newspaper import NOW, desk, find  # noqa: F401

D = lambda month, day, hour=11, minute=20: dt.datetime(2027, month, day, hour, minute)
NAMES = {"CRT.DE": "CartonCo AG", "BOX": "Boxmaker Holdings, Inc.", "SPY": "SPDR S&P 500 ETF Trust", "^GDAXI": "DAX P", "UAA": "Under Armour, Inc.", "SIE.DE": "Siemens Aktiengesellschaft", "NESN.SW": "Nestlé S.A."}


@pytest.fixture
def yahoo(desk, monkeypatch):  # noqa: F811
    """Yahoo as it is on the day of the clock: one bar for each session begun. A share opens at 100, 102, 104 ... from 4 January on and closes 1 higher; an index stands still. New York keeps its holidays (18 January is one)."""
    y = {"now": NOW, "asked": [], "gone": set(), "down": set()}
    opened = lambda s, d: dt.datetime.combine(d, dt.time(8) if s.endswith(".DE") or s == "^GDAXI" else dt.time(14, 30))
    real_open = simbroker.market_open

    def chart(s, timeout=15, **k):
        y["asked"].append(s)
        if s in y["down"]:
            raise LookupError(f"no prices for {s}: ReadTimeout")
        if s not in NAMES or s in y["gone"]:
            raise market.Unknown(f"no prices for {s}: unknown symbol")
        away = set() if s.endswith(".DE") or s == "^GDAXI" else market._holidays(2027)
        days = [d for d in (dt.date(2027, 1, 4) + dt.timedelta(days=i) for i in range(90)) if d.weekday() < 5 and d not in away and opened(s, d) <= y["now"]]
        o = [100.0 if s in ("SPY", "^GDAXI") else 100.0 + 2 * i for i in range(len(days))]
        c = [x if s in ("SPY", "^GDAXI") else x + 1 for x in o]
        return {"meta": {"longName": NAMES[s], "gmtoffset": 0}, "timestamp": [int(opened(s, d).replace(tzinfo=dt.UTC).timestamp()) for d in days], "indicators": {"quote": [dict(open=o, high=c, low=o, close=c, volume=[1e7] * len(o))]}}
    monkeypatch.setattr(market, "chart", chart)
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.0)
    monkeypatch.setattr(simbroker, "market_open", lambda s, now=None: real_open(s, now or y["now"].replace(tzinfo=dt.UTC)))
    for x in (newspaper, readers):
        monkeypatch.setattr(x, "utcnow", lambda: y["now"])
    market._name.cache_clear()
    yield y
    market._name.cache_clear()


def made(y, when, *finds):
    """These finds were written down at that moment."""
    y["now"] = when
    rows = ledger.load("newspaper")
    ledger.save("newspaper", rows + [{"id": f"P{len(rows) + 1 + i}"} | e for i, e in enumerate(newspaper._events([newspaper.Find(**find(**f)) for f in finds], when.date().isoformat()))])


def later(y, when):
    y["now"] = when
    return newspaper.follow()


US = dict(company="Boxmaker", ticker="BOX", direction="long")
row = lambda i=0: ledger.load("newspaper")[i]
none = lambda e: not {"entry", "entry_day", "after5", "after10"} & set(e)


def test_a_find_gets_the_next_opening_and_what_came_of_it_and_is_counted_nowhere_else(yahoo, desk):  # noqa: F811
    assert newspaper.run() == 1 and len(desk["calls"]) == 1
    made(yahoo, NOW, US, US | dict(direction="short", event="Another event"))
    said = lambda: (scoreboard.summary(), ledger.source_summary("2027-02-05"), ledger.rejection_summary("2027-02-05"), ledger.picked_or_not("2027-02-05"), ledger.due("2027-06-01"), page._thrown(), page._reasons(), page._good(), review.rule_record())
    before = said()
    assert later(yahoo, D(1, 18, 22)) == 0 and none(row(1))                              # New York has had only four sessions: Martin Luther King's day
    assert later(yahoo, D(1, 19, 17)) == 1 and none(row(1)) and none(row(2))             # Frankfurt has closed for the fifth time, New York is still open
    assert row()["entry_day"] == "2027-01-13" and row()["entry"] == 114.0                # Frankfurt was open already when the find was made
    assert row()["after5"] == pytest.approx(-100 * (123 / 114 - 1) - .2, abs=.01)        # a short: the share rose, and the costs come on top
    assert later(yahoo, D(1, 19, 22)) == 2
    long, short = row(1), row(2)
    assert long["entry_day"] == "2027-01-12" and long["entry"] == 112.0 and long["after5"] == pytest.approx(100 * (121 / 112 - 1) - .2, abs=.01) and short["after5"] == pytest.approx(-100 * (121 / 112 - 1) - .2, abs=.01)
    assert "after10" not in long
    assert later(yahoo, D(1, 26, 22)) == 3 and row(1)["after10"] == pytest.approx(100 * (131 / 112 - 1) - .2, abs=.01) and row(1)["after5"] == long["after5"]
    assert said() == before and len(desk["calls"]) == 1
    assert not any(ledger.load(x) for x in ("leads", "reads", "trades", "predictions"))
    with db.session() as s:
        assert not s.scalars(db.select(db.Proposal)).all() and not s.scalars(db.select(db.Lead)).all() and not s.scalars(db.select(db.Decision)).all()


@pytest.mark.parametrize("when, first, fifth", [
    (D(1, 9), "2027-01-11", D(1, 15, 22)),              # Saturday
    (D(1, 16), "2027-01-19", D(1, 25, 22)),             # Saturday, and the Monday is a holiday
    (D(1, 18), "2027-01-19", D(1, 25, 22)),             # on the holiday itself
    (D(1, 12, 15), "2027-01-13", D(1, 20, 22)),         # the answer came half an hour after the opening
])
def test_the_first_opening_after_it_was_made(yahoo, when, first, fifth):
    made(yahoo, when, US)
    assert row()["at"] == when.isoformat()
    assert later(yahoo, fifth - dt.timedelta(days=1)) == 0 and none(row())
    assert later(yahoo, fifth) == 1 and row()["entry_day"] == first and "after5" in row()


def test_the_hour_is_that_of_the_answer_not_of_the_question(yahoo, desk, monkeypatch):  # noqa: F811
    """The model thinks for minutes: asked at 14:25, answered at 14:35, the opening of 14:30 was not to be had."""
    yahoo["now"] = D(1, 12, 14, 25)
    fake = newspaper.claude()
    parse = fake.parse
    fake.parse = lambda *a, **k: (yahoo.update(now=D(1, 12, 14, 35)), parse(*a, **k))[1]
    monkeypatch.setattr(newspaper, "claude", lambda: fake)
    assert newspaper.run() == 1 and row()["at"] == "2027-01-12T14:35:00"


def test_finds_of_the_first_days_have_no_hour(yahoo):
    made(yahoo, NOW, US)
    ledger.save("newspaper", [{k: v for k, v in row().items() if k not in ("at", "act")}])
    assert later(yahoo, D(1, 19, 22)) == 1 and row()["entry_day"] == "2027-01-12"


def test_without_a_price_it_stays_empty_and_is_tried_again_up_to_a_limit(yahoo):
    made(yahoo, NOW, US, dict())
    yahoo["down"] = {"BOX", "^GDAXI"}                                                    # the one has no price, the other no market to be measured against
    assert later(yahoo, D(1, 20, 22)) == 0 and none(row(0)) and none(row(1))
    assert later(yahoo, D(1, 25, 22)) == 0 and none(row(0)) and none(row(1))
    yahoo["down"] = set()
    assert later(yahoo, D(1, 26, 22)) == 2 and row(0)["entry"] == 112.0 and row(1)["after5"] and row(0)["after10"]
    made(yahoo, D(1, 26), US | dict(event="A third"))
    yahoo["gone"] = {"BOX"}
    assert later(yahoo, D(2, 26, 22)) == 0 and "BOX" in yahoo["asked"]
    yahoo["asked"].clear()
    assert later(yahoo, D(3, 5, 22)) == 0 and not yahoo["asked"] and none(row(2))        # it will not come back


@pytest.mark.parametrize("bad", [dict(ticker=""), dict(ticker="none"), dict(ticker="CRTN.DE"), dict(ticker="Carton Company of the North"), dict(ticker="XX:YY"), dict(ticker="005930.KS"), dict(ticker="§$%&/ ../x"), dict(direction="none")])
def test_a_ticker_nobody_knows_costs_nothing_but_its_own_row(yahoo, bad):
    made(yahoo, NOW, bad, US)
    assert later(yahoo, D(1, 26, 22)) == 1 and none(row(0)) and "not_followed" not in row(0) and row(1)["after5"] and row(1)["after10"]


def test_the_share_of_another_company_is_not_followed(yahoo):
    made(yahoo, NOW, dict(company="United Airlines Holdings, Inc.", ticker="UAA"), dict(company="Siemens Energy AG", ticker="SIE.DE"), dict(company="", ticker="BOX"), dict(company="NESTLE S.A. (Switzerland)", ticker="NESN.SW"), US | dict(ticker="NYSE: BOX"))
    assert later(yahoo, D(1, 26, 22)) == 5
    assert all(none(row(i)) for i in range(3)) and row(0)["not_followed"] == "UAA is Under Armour, Inc." and row(1)["not_followed"] == "SIE.DE is Siemens Aktiengesellschaft" and row(2)["not_followed"]
    assert row(3)["after5"] and row(4)["after5"]
    yahoo["asked"].clear()
    assert later(yahoo, D(1, 27, 22)) == 0 and not yahoo["asked"]


def test_without_a_name_nobody_can_say_whether_it_is_the_right_company(yahoo, monkeypatch):
    made(yahoo, NOW, US)
    monkeypatch.setattr(market, "name", lambda s: s)
    assert later(yahoo, D(1, 26, 22)) == 0 and none(row()) and "not_followed" not in row()


def test_run_twice_it_counts_once_and_asks_nobody(yahoo):
    made(yahoo, NOW, US)
    assert later(yahoo, D(1, 26, 22)) == 1
    was = ledger.load("newspaper")
    yahoo["asked"].clear()
    assert newspaper.follow() == 0 and ledger.load("newspaper") == was and not yahoo["asked"]


def test_a_restart_in_the_middle_loses_nothing(yahoo, desk, monkeypatch):  # noqa: F811
    made(yahoo, NOW, US, dict())
    real = scoreboard._outcome

    def killed(tk, *a):
        if tk == "CRT.DE":
            raise SystemExit
        return real(tk, *a)
    monkeypatch.setattr(scoreboard, "_outcome", killed)
    with pytest.raises(SystemExit):
        later(yahoo, D(1, 26, 22))
    assert row(0)["after5"] and none(row(1))
    monkeypatch.setattr(scoreboard, "_outcome", real)
    first = row(0)
    assert newspaper.follow() == 1 and row(0) == first and row(1)["after5"] and len(ledger.load("newspaper")) == 2


def test_an_event_that_waited_for_its_file_keeps_its_hour(yahoo):
    """Stored with the missions, written into the file only after the restart."""
    yahoo["now"] = NOW
    with db.session() as s:
        db.kv_set(s, newspaper.KEY, json.dumps({"events": newspaper._events([newspaper.Find(**find(**US))], "2027-01-12")}))
    yahoo["now"] = D(1, 14)
    newspaper._keep()
    assert later(yahoo, D(1, 19, 22)) == 1 and row()["entry_day"] == "2027-01-12"


def test_find_written_down_while_prices_are_asked_for_is_not_lost(yahoo, monkeypatch):
    made(yahoo, NOW, US)
    real = scoreboard._outcome

    def slow(*a):
        if len(ledger.load("newspaper")) == 1:
            made(yahoo, yahoo["now"], dict(event="A new one"))
        return real(*a)
    monkeypatch.setattr(scoreboard, "_outcome", slow)
    assert later(yahoo, D(1, 26, 22)) == 1 and row(0)["after5"] and row(1)["event"] == "A new one"


def test_the_long_page_says_it_from_ten_on(yahoo):
    rows = [dict(id=f"P{i}", made="2027-01-12", event=str(i), act="deed" if i < 4 else "sentence", after5=3.0 if i < 4 else -1.0) for i in range(9)] + [dict(id="P9", made="2027-01-12", event="no price yet", act="deed")]
    ledger.save("newspaper", rows)
    assert not any("newspaper" in x for x in page._working())
    ledger.save("newspaper", rows + [dict(id="P10", made="2027-01-12", event="10", after5=-3.0)])                 # of the first days: neither deed nor sentence
    assert "- Reader of the whole newspaper: 10 finds followed, average +0.4% after five sessions (deeds +3.0%, sentences -1.0%)" in page._working()
    assert "10 finds followed" in page.build()[page.MORE] and "10 finds followed" not in page.build()["README.md"]


def test_the_daily_review_does_it_and_survives_it(yahoo, monkeypatch, tmp_path):
    ran = []
    for x, name in ((review, "note_equity"), (ledger, "merge_judgements"), (ledger, "auto_resolve"), (ledger, "settle_ideas"), (scoreboard, "update"), (ledger, "check"), (ledger, "report"), (review, "build"), (review, "brief")):
        monkeypatch.setattr(x, name, lambda: "")
    monkeypatch.setattr(telegram, "send", lambda *a, **k: ran.append("sent"))
    ledger.save("newspaper", [])

    def follow():
        ran.append("followed")
        raise RuntimeError("no")
    follow.__name__ = "follow"
    monkeypatch.setattr(newspaper, "follow", follow)
    review.send_daily()
    assert ran == ["followed", "sent"]
