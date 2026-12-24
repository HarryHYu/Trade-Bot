import datetime as dt
import json

import httpx
import pytest

from conftest import REAL_CASH
from test_newshares import item, theses, world, world_rejects  # noqa: F401
from tradebot import cash, datatools, filings, newshares

TODAY = dt.date(2026, 12, 24)


def e(start, end, val, form="10-Q", filed="2026-11-10"):
    return {k: v for k, v in dict(start=start, end=end, val=val, form=form, filed=filed).items() if v is not None}


def facts(**tags):
    return {"us-gaap": {t: {"units": {"USD": v}} for t, v in tags.items()}}


def test_the_last_quarter_decides():
    f = facts(CashAndCashEquivalentsAtCarryingValue=[e(None, "2026-06-30", 90, filed="2026-08-10"), e(None, "2026-09-30", 30)], ShortTermInvestments=[e(None, "2026-09-30", 10)],
              OperatingIncomeLoss=[e("2026-04-01", "2026-06-30", -5, filed="2026-08-10"), e("2026-01-01", "2026-09-30", -100), e("2026-07-01", "2026-09-30", -40)])
    assert cash.read(f, TODAY) == {"left": 1.0, "cash": 40, "loss": 40, "end": "2026-09-30", "filed": "2026-11-10"}


def test_the_fourth_quarter_is_what_the_year_adds_and_a_profit_never_runs_out():
    q = [e("2025-01-01", "2025-03-31", -10), e("2025-04-01", "2025-06-30", -10), e("2025-07-01", "2025-09-30", -10)]
    f = facts(CashAndCashEquivalentsAtCarryingValue=[e(None, "2025-12-31", 100, "10-K")], NetIncomeLoss=q + [e("2025-01-01", "2025-12-31", -80, "10-K")])
    assert cash.read(f, dt.date(2026, 3, 20))["left"] == 2.0
    f["us-gaap"]["NetIncomeLoss"]["units"]["USD"][-1]["val"] = 50
    assert cash.read(f, dt.date(2026, 3, 20))["left"] == cash.PROFIT
    del f["us-gaap"]["NetIncomeLoss"]["units"]["USD"][:3]
    f["us-gaap"]["NetIncomeLoss"]["units"]["USD"][0]["val"] = -80
    assert round(cash.read(f, dt.date(2026, 3, 20))["left"], 2) == 5.0          # no quarters to take off: a quarter of the year


def test_foreign_forms_are_no_numbers_and_unreadable_ones_are_unknown():
    f = facts(CashAndCashEquivalentsAtCarryingValue=[e(None, "2025-12-31", 100, "20-F")], OperatingIncomeLoss=[e("2025-01-01", "2025-12-31", -80, "20-F")])
    assert cash.read(f, TODAY) is None and cash.read({"dei": {}}, TODAY) is None
    f = facts(CashAndCashEquivalentsAtCarryingValue=[e(None, "2024-09-30", 1)], OperatingIncomeLoss=[e("2024-07-01", "2024-09-30", -8)])
    assert cash.read(f, TODAY) == {}                                  # a US filer that has gone quiet
    f = facts(CashAndCashEquivalentsAtCarryingValue=[e(None, "2026-09-30", 1)], SomethingElse=[e("2026-07-01", "2026-09-30", -8)])
    assert cash.read(f, TODAY) == {}
    f = facts(Cash=[e(None, "2026-09-30", 4)], ProfitLoss=[e("2026-07-01", "2026-09-30", -8)])
    assert cash.read(f, TODAY)["left"] == .5
    f = facts(Cash=[e(None, "2026-09-30", 6)], ProfitLoss=[e("2026-09-09", "2026-09-30", -1)])
    assert round(cash.read(f, TODAY)["left"], 1) == 1.4                # three weeks are not a quarter
    q = [e("2026-01-01", "2026-03-31", -10), e("2026-04-01", "2026-06-30", -10)]
    f = facts(Cash=[e(None, "2026-08-31", 60, "10-KT")], NetIncomeLoss=q + [e("2026-01-01", "2026-08-31", -40, "10-KT")])
    assert round(cash.read(f, TODAY)["left"], 1) == 2.1                # a year cut to eight months: 20 lost in the last 63 days


@pytest.fixture
def sec(monkeypatch):
    monkeypatch.setattr(cash, "look", REAL_CASH)
    monkeypatch.setattr(cash, "utcnow", lambda: dt.datetime(2026, 12, 24))          # the figures below are too old to count after 400 days
    cash._cache.clear()
    monkeypatch.setattr(datatools, "_ticker_map", lambda day=None: {"WILD": 1, "CALM": 2})
    monkeypatch.setattr(cash, "_down", [0.0])
    poor = facts(CashAndCashEquivalentsAtCarryingValue=[e(None, "2026-09-30", 30e6)], OperatingIncomeLoss=[e("2026-07-01", "2026-09-30", -40e6)])
    asked = []
    box = {"answer": poor, "asked": asked}

    def get(url):
        asked.append(url)
        if isinstance(box["answer"], Exception):
            raise box["answer"]
        return json.dumps({"facts": box["answer"]})
    monkeypatch.setattr(filings, "_get", get)
    monkeypatch.setattr(cash, "_cfg", lambda: dict(enabled=True, min_quarters=2, min_daily_swing_pct=4, min_dollar_volume_usd=2e6, min_price=1))
    yield box
    cash._cache.clear()


def test_only_wild_stocks_of_poor_companies_are_flagged_and_asked_once(world, sec):  # noqa: F811
    assert "cash for 0.8 quarters" in cash.flag("WILD") and cash.flag("WILD") and cash.flag("CALM") is None and cash.flag("BHP.AX") is None
    assert len(sec["asked"]) == 1


def test_a_silent_sec_is_not_the_same_as_no_numbers(world, sec):  # noqa: F811
    sec["answer"] = httpx.ConnectTimeout("slow")
    assert cash.flag("WILD") is None and cash.no_numbers("WILD") is False
    with pytest.raises(ConnectionError):
        cash.plenty("WILD", 4)
    assert len(sec["asked"]) == 1                                      # and it is left alone for two minutes
    cash._down[0] = 0.0
    sec["answer"] = httpx.HTTPStatusError("x", request=None, response=httpx.Response(404))
    assert cash.no_numbers("WILD") is True and cash.no_numbers("NOTLISTED") is True


def test_one_odd_answer_does_not_stop_the_checks_of_the_others(world, sec, monkeypatch):  # noqa: F811
    good = filings._get
    monkeypatch.setattr(datatools, "_ticker_map", lambda day=None: {"ODD": 7, "WILD": 1})
    monkeypatch.setattr(filings, "_get", lambda u: '{"cik": 7}' if u.endswith("7.json") else good(u))
    assert cash.look("ODD") == {} and cash.no_numbers("ODD") is False and "0.8 quarters" in cash.flag("WILD")


def test_new_shares_of_a_company_that_does_not_need_the_money_are_not_shorted(world, sec):  # noqa: F811
    sec["answer"]["us-gaap"]["CashAndCashEquivalentsAtCarryingValue"]["units"]["USD"][0]["val"] = 400e6
    item("WILD", "S-1")
    assert newshares.run() == [] and theses() == [] and newshares.flag("WILD")          # still nobody buys it
    assert "does not need the money" in str(world_rejects)


def test_a_new_share_filing_waits_for_the_sec(world, sec):  # noqa: F811
    good = sec["answer"]
    sec["answer"] = httpx.ConnectTimeout("slow")
    item("WILD", "S-1")
    assert newshares.run() == [] and newshares.flag("WILD") and not world_rejects
    sec["answer"], cash._down[0] = good, 0.0
    assert len(newshares.run()) == 1


def test_the_ticker_table_is_read_again_each_day(monkeypatch):
    tables = [{"0": {"ticker": "OLD", "cik_str": 1}}, {"0": {"ticker": "OLD", "cik_str": 1}, "1": {"ticker": "NEWCO", "cik_str": 2}}]
    monkeypatch.setattr(datatools.httpx, "get", lambda *a, **k: httpx.Response(200, json=tables.pop(0)))
    datatools._ticker_map.cache_clear()
    monkeypatch.setattr(filings, "FEWEST_COMPANIES", 1)
    assert datatools._ticker_map(dt.date(2026, 12, 24)) == {"OLD": 1}
    assert datatools._ticker_map(dt.date(2026, 12, 24)) == {"OLD": 1}
    assert datatools._ticker_map(dt.date(2026, 12, 25))["NEWCO"] == 2
    datatools._ticker_map.cache_clear()
