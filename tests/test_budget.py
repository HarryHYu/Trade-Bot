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
    monkeypatch.setattr(budget, "left", lambda g=None: 3.8)
    for hour, want in ((1, 1.33), (12, 2.85), (21, 3.8)):
        monkeypatch.setattr(budget, "utcnow", lambda: dt.datetime(2026, 12, 24, hour))
        assert budget.left_now("research") == pytest.approx(want)
