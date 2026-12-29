import datetime as dt
import json

from tradebot import budget, db, explore
from tradebot.config import Settings


class Fake:
    def __init__(self, parsed=None):
        self.parsed, self.calls = parsed, []

    def parse(self, purpose, model, system, user, schema, **kw):
        self.calls.append(purpose)
        return self.parsed[purpose] if isinstance(self.parsed, dict) else self.parsed

    def agent(self, purpose, model, system, user, tools, run_tool, **kw):
        self.calls.append(purpose)
        assert {t["name"] for t in tools} >= {"news_search", "fetch_url", "gdelt_search"}
        return "notes: found X at https://src"


def _setup(tmp_path, monkeypatch, **kw):
    db.init_db(f"sqlite:///{tmp_path}/e.db")
    s = Settings(**kw)
    from tradebot import budget
    monkeypatch.setattr(explore, "get_settings", lambda: s)
    monkeypatch.setattr(budget, "get_settings", lambda: s)
    return s


def test_allowance_spreads_monthly_budget(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, pipeline_budget_usd_month=300)
    monkeypatch.setattr(budget, "RELEASE", {"explore": ((0, 1.0),)})
    full = explore.allowance_left()
    assert 2 < full <= 300 * 0.3   # explore's share of a day's allowance, not the whole month
    with db.session() as s:
        s.add(db.ApiUsage(key_index=0, model="m", purpose="explore", cost_usd=full + 1))
    assert explore.allowance_left() < 0


def test_auto_budget_uses_all_key_credit_minus_reserve():
    s = Settings(anthropic_api_keys="a,b", anthropic_key_credits_usd="350,200", monthly_spend_cap_usd=600)
    assert s.pipeline_budget == 535
    assert Settings(anthropic_api_keys="a,b", monthly_spend_cap_usd=600).pipeline_budget == 385   # normal month: 200+200
    assert Settings(anthropic_api_keys="a,b", anthropic_key_credits_usd="350,200",
                    monthly_spend_cap_usd=300).pipeline_budget == 285   # never above the hard cap


def test_director_queues_missions_and_dispatch_runs_them(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, missions_per_direction=2, explorer_concurrency=1, knowledge_dir=str(tmp_path))
    direction = explore.Direction(missions=[explore.MissionSpec(angle=f"a{i}", kind="theme", brief="b", seeds=["q"])
                                            for i in range(3)])
    dossier = explore.Dossier(summary="s", findings=[explore.Finding(fact="f", source="https://src")], affected=["X: y"],
                              surprises=[], unverified=[], follow_up_angles=["next"], interest=4)
    fake = Fake({"direct": direction, "dossier": dossier})
    monkeypatch.setattr(explore, "claude", lambda: fake)
    assert explore.direct() == 2
    with db.session() as s:
        assert len(s.scalars(db.select(db.Mission)).all()) == 2   # capped at missions_per_direction
    ids = [1]
    explore.run_mission(ids[0])
    with db.session() as s:
        m = s.get(db.Mission, 1)
    assert m.status == "done" and m.dossier["interest"] == 4
    assert "a0" in explore.recent_dossiers(dt.datetime(2000, 1, 1))


def test_no_spend_when_allowance_used(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, monthly_spend_cap_usd=0)
    monkeypatch.setattr(explore, "claude", lambda: (_ for _ in ()).throw(AssertionError("should not call")))
    assert explore.direct() == 0 and explore.dispatch() == 0


def test_tool_output_is_capped(monkeypatch):
    monkeypatch.setitem(explore._FUNCS, "news_search", lambda q: "x" * 50000)
    assert len(explore.run_tool("news_search", {"q": "a"})) == 12000


def test_a_page_that_leads_into_our_own_network_is_an_error_for_the_explorer(monkeypatch):
    import pytest
    from tradebot import sources
    monkeypatch.setattr(sources, "_addresses", lambda host, port: ["169.254.169.254"])
    with pytest.raises(ValueError, match="not a public address"):
        explore.run_tool("fetch_url", {"url": "http://innocent.example/latest/meta-data"})


def test_the_word_search_of_the_sec_names_company_paper_and_address(monkeypatch):
    from tradebot import datatools
    hit = lambda i, day, who, form, kind: {"_id": f"0001-26-{i}:a{i}.htm", "_source": {"display_names": [f"{who}  (CIK 0000000007)"], "form": form, "file_type": kind, "file_date": day, "ciks": ["0000000007"]}}
    pages, asked = [OSError("500"), json.dumps({"hits": {"total": {"value": 340, "relation": "eq"}, "hits": [
        hit(1, "2026-12-20", "Glue Co  (GLUE)", "8-K", "EX-99.1"), hit(2, "2026-12-24", "Glue Co  (GLUE)", "8-K", "8-K"), hit(3, "2026-12-22", "Ink Inc", "10-Q", "10-Q")]}}), json.dumps({"hits": {"total": {"value": 0}, "hits": []}})], []

    def get(url):
        asked.append(url)
        if isinstance(p := pages.pop(0), Exception):
            raise p
        return p
    monkeypatch.setattr(datatools.filings, "_get", get)
    monkeypatch.setattr(datatools.time, "sleep", lambda s: None)
    out = explore.run_tool("sec_search", {"q": '"sole supplier"', "days": 10, "forms": ["8-K", "10-Q"]}).split("\n")
    assert out[0] == "340 papers in 10 days, 2 companies on this page" and out[1] == "[more: call again with start=3]"
    assert out[2] == "- 2026-12-24 | Glue Co  (GLUE) | 8-K | https://www.sec.gov/Archives/edgar/data/7/0001262/a2.htm (and 1 more of its papers)" and "Ink Inc" in out[3]
    assert len(asked) == 2 and "forms=8-K%2C10-Q" in asked[1] and "%22sole+supplier%22" in asked[1]
    assert "No paper" in datatools.sec_search('"nothing at all"')
    many = [hit(i, "2026-12-20", f"A company with a rather long name, number {i} of many, Incorporated", "8-K", "8-K") for i in range(100)]
    monkeypatch.setattr(datatools.filings, "_get", lambda url: json.dumps({"hits": {"total": {"value": 100}, "hits": many}}))
    out = explore.run_tool("sec_search", {"q": "x"}).split("\n")                 # more than an explorer is given: the rest is the next page
    assert out[1] == f"[more: call again with start={len(out) - 2}]" and 40 < len(out) < 100 and out[-1].endswith(".htm")
    monkeypatch.setattr(datatools.filings, "_get", lambda url: 1 / 0)
    assert "no sign that there is nothing" in datatools.sec_search("x")


def test_the_director_sees_what_happened_to_somebody_our_filter_called_private():
    t = lambda why, **k: dict(kind="official", tickers=[], driver="", reason=why) | k
    rows = [("Over 31 million Nutribullet blenders recalled over burn hazards", "https://a.example/1", t("a privately held appliance brand")),
            ("Is my Nutribullet blender recalled? 31 million burn hazards", "https://a.example/2", t("privately held brand owner")),                    # the same story
            ("NJ fines Vineland data center $1M over unpermitted generation", "https://a.example/3", t("no identified listed operator")),
            ("Ford recalls 300,000 trucks", "https://a.example/4", t("no listed company beyond it", tickers=["F"])),
            ("Ten blenders we love", "https://a.example/5", t("private brand")), ("Bakery recalled bread", "https://a.example/6", t("private bakery", kind="recap_or_promo")),
            ("Port shut by storm", "https://a.example/7", t("shipping lines wait")), (None, None, t("private"))]
    out = explore._whose(rows)
    assert [x.split(" | ")[1] for x in out] == ["https://a.example/1", "https://a.example/3"]
