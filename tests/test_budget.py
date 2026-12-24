import datetime as dt

import pytest

from tradebot import budget, db
from tradebot.config import Settings


def test_groups_get_their_share_and_cannot_starve_others(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/b.db")
    s = Settings(pipeline_budget_usd_month=300)
    monkeypatch.setattr(budget, "get_settings", lambda: s)
    day = budget.daily_allowance()
    assert 300 / 31 <= day <= 300
    assert abs(budget.left("research") - day * budget.GROUPS["research"][0]) < 1e-6
    with db.session() as x:
        x.add(db.ApiUsage(key_index=0, model="m", purpose="explore", cost_usd=day * 0.30))
    assert budget.left("explore") <= 1e-9          # explore used its share
    assert budget.left("research") > 0             # research untouched
    with db.session() as x:
        x.add(db.ApiUsage(key_index=0, model="m", purpose="diligence_red_team", cost_usd=day))
    assert budget.left("research") < 0 and budget.left() < 0


def test_deep_dives_get_their_money_in_three_parts(monkeypatch):
    monkeypatch.setattr(budget, "daily_allowance", lambda: 10.0)
    share = {"research": 3.8, "explore": 2.5}
    monkeypatch.setattr(budget, "left", lambda g=None: share[g])
    for hour, dives, explorers in ((1, 1.33, .375), (12, 2.85, 1.5), (21, 3.8, 2.5)):
        monkeypatch.setattr(budget, "utcnow", lambda: dt.datetime(2026, 12, 24, hour))
        assert budget.left_now("research") == pytest.approx(dives) and budget.left_now("explore") == pytest.approx(explorers)


def test_a_full_diligence_is_paid_from_the_day_and_not_from_the_research_share(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/b2.db")
    monkeypatch.setattr(budget, "daily_allowance", lambda: 18.57)
    with db.session() as x:
        x.add(db.ApiUsage(key_index=0, model="m", purpose="full_diligence_judge", cost_usd=5.5))
    assert budget.left("research") == pytest.approx(18.57 * .38) and budget.left() == pytest.approx(13.07)
    with db.session() as x:
        x.add(db.ApiUsage(key_index=0, model="m", purpose="triage", cost_usd=8.0))
    assert budget.left("readers") == pytest.approx(18.57 * .2) and budget.left("research") == budget.left("explore") == pytest.approx(5.07 - 18.57 * .2)
    from tradebot import diligence
    asked = []

    class Model:
        def agent(self, purpose, *a, **k): asked.append(purpose) or 1 / 0
        def parse(self, purpose, *a, **k): asked.append(purpose) or 1 / 0
    monkeypatch.setattr(diligence, "claude", Model)
    for fast in (True, False):
        with pytest.raises(ZeroDivisionError):
            diligence.run("brief", fast=fast)
    assert {p.split("_")[0] for p in asked} == {"diligence", "full"} and "full_diligence_judge" in asked
