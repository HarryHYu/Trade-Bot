import datetime as dt
import itertools

import pytest
from test_newshares import NOW, item, theses, world, world_rejects  # noqa: F401

from tradebot import cash, db, facts, filings, insiders, market, newshares, scan

XML = """<ownershipDocument><reportingOwner><isDirector>{d}</isDirector><isOfficer>{o}</isOfficer><isTenPercentOwner>1</isTenPercentOwner></reportingOwner>
<nonDerivativeTransaction><transactionDate><value>{day}</value></transactionDate><transactionCode>{c}</transactionCode><transactionShares><value>{n}</value></transactionShares>
<transactionPricePerShare><value>{p}</value></transactionPricePerShare></nonDerivativeTransaction></ownershipDocument>"""


def xml(n=5000, p=25, c="P", d=1, o=0, day="2026-12-22"):
    return XML.format(**locals())


def rising(end=1.3, swing=.035, vol=1e6, n=100):
    days = [d for i in range(200) if (d := dt.datetime(2026, 12, 23, 14, 30) - dt.timedelta(days=i)).weekday() < 5][:n][::-1]
    out = []
    for i, d in enumerate(days):
        c = 20 * (1 + (end - 1) * max(0, i - (n - 61)) / 60) * (1 + swing / 2 * (-1) ** i)
        out.append(dict(t=d, o=c, h=c, l=c, c=c, v=vol))
    return out


@pytest.fixture
def desk(world, monkeypatch):  # noqa: F811
    world.update(UP=rising(), FLAT=rising(1.0), HUGE=rising(vol=1e7), QUIET=rising(swing=.005))
    insiders._no.clear()
    monkeypatch.setattr(insiders, "utcnow", lambda: NOW)
    monkeypatch.setattr(scan, "last_session", lambda: dt.date(2026, 12, 23))
    monkeypatch.setattr(scan, "_now", lambda: dt.datetime(2026, 12, 23, 22, 30, tzinfo=scan.NY))
    monkeypatch.setattr(insiders, "_cfg", lambda: dict(enabled=True, min_usd=1e5, min_rise_pct=20, min_daily_swing_pct=3, min_dollar_volume_usd=2e6, max_dollar_volume_usd=5e7,
                                                       min_price=1, dedupe_days=28, max_open=6, time_stop_days=20, exits={"stop_pct": 40}))
    return world


COUNT = itertools.count()


def bought(tk, at=dt.datetime(2026, 12, 23, 22, 0), **k):
    with db.session() as s:
        s.add(db.Item(source="sec/4", source_tier=1, external_id=f"f4-{next(COUNT)}", title="4", text="t", published_at=at, observed_at=NOW, triaged=True,
                      meta={"ticker": tk, "form": "4", "items": [], "trade": insiders.parse(xml(**k))}))


def test_one_report_is_read_as_it_is():
    assert insiders.parse(xml()) == {"usd": 125000, "shares": 5000.0, "price": 25.0, "inside": True, "traded": "2026-12-22"}
    assert insiders.parse(xml(c="S")) is None and insiders.parse(xml(p=0)) is None and insiders.parse("") is None
    assert insiders.parse(xml(d=0, o=0))["inside"] is False and insiders.parse(xml(d="false", o="true"))["inside"] is True


def test_only_a_risen_lively_middling_stock_is_bought_once(desk):
    for tk in ("UP", "FLAT", "HUGE", "QUIET"):
        bought(tk)
    assert len(insiders.run()) == 1 and theses() == [("UP", "long", "insiders", "next_open")]
    bought("UP")
    assert insiders.run() == []


def test_the_reports_of_one_day_count_together_but_not_an_outsiders_or_an_old_trade(desk):
    bought("UP", d=0, o=0)                                       # a fund with 10%
    bought("UP", day="2026-12-01")                               # reported three weeks late
    bought("UP", at=dt.datetime(2026, 12, 22, 22, 0))            # the day before: too late to buy at the tested price
    assert insiders.run() == []
    bought("UP", p=8, n=20000)                                            # $8 for a $26 stock: not a purchase in the market
    assert insiders.run() == []
    bought("UP")                                                          # and it does not hide a good one
    assert len(insiders.run()) == 1
    with db.session() as s:
        assert "$125,000 at about $25.00" in s.scalars(db.select(db.Thesis)).one().driver


def test_small_purchases_add_up(desk):
    for i in range(3):
        bought("UP", n=1600)                                              # $40,000 each
        assert len(insiders.run()) == (i == 2)


def test_todays_reports_wait_until_the_day_is_over(desk, monkeypatch):
    monkeypatch.setattr(scan, "_now", lambda: dt.datetime(2026, 12, 24, 8, 0, tzinfo=scan.NY))
    bought("UP", at=dt.datetime(2026, 12, 24, 12, 0))                     # seven in the morning in New York
    assert insiders.run() == []
    monkeypatch.setattr(scan, "last_session", lambda: None)               # the market is open
    assert insiders.run() == []
    monkeypatch.setattr(scan, "last_session", lambda: dt.date(2026, 12, 24))
    monkeypatch.setattr(scan, "_now", lambda: dt.datetime(2026, 12, 24, 17, 0, tzinfo=scan.NY))
    assert insiders.run() == []                                           # filings and bans arrive until ten
    monkeypatch.setattr(scan, "_now", lambda: dt.datetime(2026, 12, 24, 22, 20, tzinfo=scan.NY))
    assert len(insiders.run()) == 1


def test_a_stock_nobody_buys_is_only_tracked_and_a_failed_look_is_repeated(desk, monkeypatch):
    bought("UP")
    bars = market.bars
    monkeypatch.setattr(market, "bars", lambda *a, **k: 1 / 0)
    assert insiders.run() == []
    monkeypatch.setattr(market, "bars", bars)
    monkeypatch.setattr(facts, "no_buy", lambda t: ["cash for 0.8 quarters"])
    assert insiders.run() == [] and insiders.run() == [] and len(world_rejects) == 1 and "0.8 quarters" in world_rejects[0][3]


@pytest.mark.parametrize("value, n, d, want", [(3e6, 5000, 1, "rule"), (3e6, 5000, 0, None), (1e6, 5000, 1, None), (9e6, 5000, 1, "model"), (9e6, 1000, 1, "rule"), (9e6, 100, 1, None)])
def test_small_companies_and_small_purchases_reach_the_rule_but_no_model(monkeypatch, value, n, d, want):
    monkeypatch.setattr(filings, "ticker_for", lambda cik: "ABC")
    monkeypatch.setattr(filings, "traded_value", lambda tk: value)
    monkeypatch.setattr(filings, "documents", lambda u: [("4", "https://www.sec.gov/x/form4.xml")])
    monkeypatch.setattr(filings, "_get", lambda u: xml(n=n, d=d))
    why, it = filings._one("4", {"id": "i", "link": "l", "summary": ""}, "Abc", "1", {})
    assert (it is None) == (want is None)
    if it:
        assert it.get("triaged", False) == (want == "rule") and it["meta"]["trade"]["usd"] == n * 25


def test_a_small_purchase_is_no_reason_to_research_a_company_again():
    def add(i, **m):
        with db.session() as s:
            s.add(db.Item(source="sec/4", source_tier=1, external_id=f"n{i}", title=f"4 - {i}", text="Insider bought", observed_at=NOW, meta={"ticker": "ABC", "form": "4"} | m))
    add(0, rule_only=True)
    assert facts.new_since("ABC", NOW - dt.timedelta(days=1)) is None
    add(1)
    assert facts.new_since("ABC", NOW - dt.timedelta(days=1)) == "4 - 1"
