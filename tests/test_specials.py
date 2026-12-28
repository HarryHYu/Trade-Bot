import datetime as dt
import itertools

import pytest
from test_newshares import NOW, series, theses, world, world_rejects  # noqa: F401

from tradebot import db, facts, market, scan, specials

SAID = ("RELEASE: Acme Declares Special Dividend. The Board of Directors today declared a special cash dividend of ${a} per share of common stock, payable on January 22, 2027 "
        "to stockholders of record at the close of business on {r}.")
COUNT = itertools.count()


@pytest.fixture
def desk(world, monkeypatch):  # noqa: F811
    world.update(PAYS=series(2, price=20, vol=1e6), CHEAP=series(2, price=3), THIN=series(2, vol=1e4))
    specials._no.clear()
    paid = {}
    monkeypatch.setattr(specials, "utcnow", lambda: NOW)
    monkeypatch.setattr(scan, "last_session", lambda: dt.date(2026, 12, 23))
    monkeypatch.setattr(scan, "_now", lambda: dt.datetime(2026, 12, 23, 20, 0, tzinfo=scan.NY))
    monkeypatch.setattr(market, "chart", lambda s, **k: {"events": {"dividends": {str(i): {"amount": a} for i, a in enumerate(paid.get(s, []))}}})
    monkeypatch.setattr(facts, "no_buy", lambda tk: [])
    monkeypatch.setattr(specials, "_cfg", lambda: dict(enabled=True, min_pct=3, max_pct=25, min_price=5, min_dollar_volume_usd=2e6, max_sessions=30, dedupe_days=365, max_open=4, exits={"stop_pct": 20}))
    world["paid"] = paid
    return world


def paper(tk, a="1.00", r="January 6, 2027", at=dt.datetime(2026, 12, 23, 22, 0), text=None):
    with db.session() as s:
        s.add(db.Item(source="sec/8-K", source_tier=1, external_id=f"sd-{next(COUNT)}", title="8-K", text=text or SAID.format(a=a, r=r), url="https://x", published_at=at,
                      observed_at=NOW, meta={"ticker": tk, "form": "8-K", "items": ["8.01"]}))


def test_the_amount_and_the_day_are_read_from_the_paper():
    day = dt.date(2026, 12, 23)
    assert specials.parse(SAID.format(a="1.00", r="January 6, 2027"), day) == {"amount": 1.0, "record": dt.date(2027, 1, 6)}
    assert specials.parse(SAID.format(a="1.00", r="January 6"), day)["record"] == dt.date(2027, 1, 6)            # no year: the next one
    assert specials.parse("declared a regular quarterly dividend of $0.10 per share and a special dividend of $2.50 per share, both payable to shareholders of record as of January 8th, 2027", day) == {
        "amount": 2.5, "record": dt.date(2027, 1, 8)}
    assert specials.parse("The Board declared a special cash dividend of $1.25 per share to be paid on January 27, 2027, to all holders of record of issued and outstanding shares of the Company as of the close of business on January 9, 2027", day)["record"] == dt.date(2027, 1, 9)
    assert specials.parse(SAID.format(a="1.00", r="December 1, 2026"), day) is None                              # an old one, told again with the results
    assert specials.parse("The company may consider a special dividend of $1.00 per share, holders of record January 6, 2027", day) is None and specials.parse("", day) is None


def test_the_share_leaves_on_the_first_morning_without_the_dividend():
    assert specials.leaves(dt.date(2027, 1, 6)) == dt.date(2027, 1, 6)
    assert specials.leaves(dt.date(2027, 1, 1)) == dt.date(2026, 12, 31) and specials.leaves(dt.date(2027, 1, 10)) == dt.date(2027, 1, 8)       # New Year, a Sunday


def test_only_a_large_new_dividend_of_a_traded_share_is_bought_once(desk):
    for tk in ("PAYS", "CHEAP", "THIN", "FUND"):
        paper(tk)
    assert len(specials.run()) == 1 and theses() == [("PAYS", "long", "special_dividend", "next_open")]
    with db.session() as s:
        assert s.scalars(db.select(db.Thesis)).one().meta["time_stop_days"] == 7      # in on 24 December; 28 to 31 December, 4 and 5 January, out at the opening of the 6th
    paper("PAYS")
    assert specials.run() == []


@pytest.mark.parametrize("a, r", [(".40", "January 6, 2027"), ("9.00", "January 6, 2027"), ("1.00", "December 24, 2026"), ("1.00", "March 30, 2027")])
def test_too_small_too_large_too_late_or_too_far(desk, a, r):
    paper("PAYS", a, r)
    assert specials.run() == []


def test_a_yearly_habit_an_old_paper_and_a_warning(desk, monkeypatch):
    desk["paid"]["PAYS"] = [.9]
    paper("PAYS")
    assert specials.run() == []
    desk["paid"].clear()
    paper("PAYS", at=dt.datetime(2026, 12, 23, 14, 0))           # out before the opening: that opening was its entry
    assert specials.run() == []
    monkeypatch.setattr(facts, "no_buy", lambda tk: ["it files for new shares"])
    paper("PAYS")
    assert specials.run() == [] and world_rejects[-1][:3] == ("PAYS", "long", "special_dividend")


def test_a_price_that_does_not_come_is_asked_for_again(desk, monkeypatch):
    paper("PAYS")
    good = market.bars
    monkeypatch.setattr(market, "bars", lambda *a, **k: (_ for _ in ()).throw(LookupError("no answer")))
    assert specials.run() == []
    monkeypatch.setattr(market, "bars", good)
    assert len(specials.run()) == 1
