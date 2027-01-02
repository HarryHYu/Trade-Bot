"""The slow bets (hunch.py): one free thinker a day, a notebook, bets held for months."""
import datetime as dt
import json

import httpx
import pytest
from test_pipeline import world  # noqa: F401

from tradebot import brain, budget, cards, company, db, execution, explore, feed, hedge, hunch, ledger, llm, market, page, pulse, review, risk, simbroker, sources

NOW = dt.datetime(2027, 1, 5, 12, 20)
NAMES = {"RBLX": "Roblox Corporation", "POP.HK": "Pop Mart International Group Limited", "UNG": "United States Natural Gas Fund, LP", "AAA": "Triple A Inc.", "SPY": "SPDR S&P 500 ETF"}


def bet(**k):
    return dict(thing="Roblox players", company="Roblox", ticker="RBLX", direction="long", driver="Every child plays it, and the company is paid for each hat.", links="players SEEN -> sales GUESS", number="45 million players a day",
                should="Roblox reports bookings up more than 40% for the first quarter", by="2027-05-10", p=.55, over_if="players fall two weeks running", weeks=30, move_pct=80, sources=["https://a.example/1"]) | k


@pytest.fixture
def desk(world, monkeypatch):  # noqa: F811
    _, prices = world
    prices.update({"RBLX": 60.0, "POP.HK": 20.0, "UNG": 12.0, "AAA": 10.0})
    log = {"asked": [], "page": dict(seen=[dict(thing="Roblox players", number="45 million players a day", source="https://a.example/1", company="Roblox", ticker="RBLX")], bets=[bet()]), "raise": None,
           "notes": "SEEN TODAY: many things. " * 20, "now": NOW, "prices": prices, "said": []}

    class Fake:
        def agent(self, purpose, model, system, user, tools, run_tool, **k):
            log["asked"].append((purpose, model, system, user, k))
            if log["raise"]:
                raise log["raise"]
            return log["notes"]

        def parse(self, purpose, model, system, user, schema, **k):
            log["asked"].append((purpose, model, system, user, k))
            return schema(**log["page"])
    monkeypatch.setattr(hunch, "claude", lambda: Fake())
    monkeypatch.setattr(hunch, "utcnow", lambda: log["now"])
    monkeypatch.setattr(budget, "left", lambda g=None: 1.2)
    monkeypatch.setattr(market, "name", lambda s: NAMES.get(s, s))
    monkeypatch.setattr(market, "called", lambda s: f"{NAMES.get(s, s).split(' Corp')[0]} ({s})")
    monkeypatch.setattr(company, "symbol_for", lambda t: {"Pop Mart": "POP.HK"}.get(t, ""))
    monkeypatch.setattr(hunch, "charts", lambda today: "")
    monkeypatch.setattr("tradebot.telegram.send_later", lambda text, topic="Alerts": log["said"].append(text))
    return log


def ideas():
    with db.session() as s:
        return [(t.ticker, t.direction, t.status) for t in s.scalars(db.select(db.Thesis).order_by(db.Thesis.id))]


def state():
    with db.session() as s:
        return json.loads(db.kv_get(s, hunch.KEY) or "{}")


def buy(monkeypatch=None):
    """What the ten-minute and the one-minute jobs do with a new idea."""
    with db.session() as s:
        todo = list(db.rules_todo(s))
    for tid in todo:
        execution.propose(int(tid))
        with db.session() as s:
            db.rules_todo(s, {int(tid): None})
            th = s.get(db.Thesis, int(tid))
            th.opened_at = db.utcnow() - dt.timedelta(days=1)                 # the next opening has come
    execution.execute_approved()
    execution.sync_fills()


def test_once_a_day_it_thinks_notes_and_buys(desk):
    assert hunch.run() == 1 and hunch.run() == 0
    (who, model, system, ask, kw), form = desk["asked"]
    assert who == "hunch" and "opus" in model and "haiku" in form[1] and form[0] == "hunch_form" and kw["max_fetches"] == 0
    assert all(budget.GROUPS["hunch"][1][0] in x[0] for x in desk["asked"])                        # both are paid from its own share
    assert "0 of 10 places" in ask and "this is the first day" in ask and "05 January 2027" in ask and "LOOK AT THESE" not in ask
    assert ideas() == [("RBLX", "long", "open")]
    with db.session() as s:
        t = s.scalars(db.select(db.Thesis)).one()
        assert t.meta["source"] == "hunch" and t.meta["time_stop_days"] == 150 and t.meta["exits"]["trail_pct"] == 35 and t.meta["claim"] == {"should": bet()["should"], "by": "2027-05-10", "p_happens": .55}
        assert list(db.rules_todo(s)) == [str(t.id)] and t.kill_criteria == ["players fall two weeks running"]
    lead = next(x for x in ledger.load("leads") if x.get("thesis_id") == t.id)
    assert lead["source"] == "hunch" and lead["by"] == "2027-05-10" and not ledger.load("predictions")           # judged by what it said would be seen
    assert [(r["thing"], r["ticker"], len(r["seen"])) for r in ledger.load(hunch.FILE)] == [("Roblox players", "RBLX", 1)]
    assert state() | {"day": ""} == {"day": "", "tries": 1, "done": True, "seen": 1, "bets": 1, "refused": [], "watching": 1}


def test_a_bet_is_small_has_no_target_and_rides(desk, monkeypatch):
    hunch.run()
    buy()
    with db.session() as s:
        p = s.scalars(db.select(db.Proposal)).one()
        assert p.state == "filled" and 240 < p.qty * p.fill_price < 260 and p.stop_price == pytest.approx(p.fill_price * .7, rel=.01) and p.take_profit > 20 * p.fill_price
        assert (p.hold_until - p.filled_at).days > 200
    assert hedge.exposure(simbroker.SimBroker().positions()) == 0                                # it rides with the market, too
    for px, left in ((58, 1), (200, 1), (140, 1), (129, 0)):                                     # 35% below the best price
        desk["prices"]["RBLX"] = px
        execution.manage_exits()
        assert len(simbroker.SimBroker().positions()) == left, px
    with db.session() as s:
        assert s.scalars(db.select(db.Proposal)).one().exit_reason == "trailing_stop"
    assert hunch.bets()[0]["state"] == "over" and hunch.bets()[0]["gain"] > 100


def test_the_trail_in_per_cent_works_both_ways_and_only_where_asked():
    st, now = dict(stop_atr_mult=1.5, breakeven_at_r=99, trail_activate_r=1.0, trail_pct=35), dt.datetime(2027, 1, 5)
    assert risk.exit_decision("buy", 100, 70, None, 100, 129, now, None, True, st, r=30) == (None, 70, 129)
    assert risk.exit_decision("buy", 100, 70, None, 129, 300, now, None, True, st, r=30) == (None, 195, 300)
    assert risk.exit_decision("buy", 100, 195, None, 300, 194, now, None, True, st, r=30)[0] == "trailing_stop"
    assert risk.exit_decision("sell", 100, 130, None, 100, 40, now, None, True, st, r=30) == (None, pytest.approx(54), 40)
    assert risk.exit_decision("buy", 100, 97, None, 104, 104, now, None, True, {k: v for k, v in st.items() if k != "trail_pct"}, r=3)[1] == pytest.approx(102)           # one R = 3, so an ATR is 2, and everybody else's trail is measured in those


def test_it_waits_for_its_hour_and_for_money_and_stops_after_two_tries(desk, monkeypatch):
    desk["now"] = NOW.replace(hour=11)
    assert hunch.run() == 0 and not desk["asked"]
    desk["now"] = NOW
    monkeypatch.setattr(budget, "left", lambda g=None: .2)
    assert hunch.run() == 0 and not desk["asked"]
    monkeypatch.setattr(budget, "left", lambda g=None: 1.2)
    monkeypatch.setattr(market, "is_down", lambda: True)                                       # without prices every bet would be refused
    assert hunch.run() == 0 and not desk["asked"]
    monkeypatch.setattr(market, "is_down", lambda: False)
    desk["raise"] = llm.BudgetExceeded("the month's money is spent")
    for _ in range(3):                                                                        # not taken at all: costs nothing, tried again and again
        with pytest.raises(llm.BudgetExceeded):
            hunch.run()
    desk["raise"] = ValueError("nonsense")
    for _ in range(2):
        with pytest.raises(ValueError):
            hunch.run()
    assert hunch.run() == 0 and state()["tries"] == 2 and not state()["done"]
    desk.update({"now": NOW + dt.timedelta(days=1), "raise": None, "notes": "nothing"})
    with pytest.raises(LookupError):                                                          # an empty answer is no quiet day
        hunch.run()
    desk["notes"] = "SEEN " * 100
    assert hunch.run() == 1


def test_another_company_is_not_bought_and_it_is_told_why(desk, monkeypatch):
    desk["page"]["bets"] = [bet(ticker="AAA"), bet(company="Pop Mart", ticker="AAA", thing="Labubu", number="queues in 30 cities")]
    assert hunch.run() == 1 and ideas() == [("POP.HK", "long", "open")]                       # the name counts, not the letters
    assert state()["refused"] == ["no share found under 'Roblox' AAA"]
    desk["now"] += dt.timedelta(days=1)
    desk["page"]["bets"] = [bet(should="The share closes above $90")]
    hunch.run()
    assert "no share found under 'Roblox' AAA" in desk["asked"][2][3] and "nothing but the price" in state()["refused"][0]
    monkeypatch.setattr(brain, "untradable", lambda t, since=None, least=None: "illiquid: ~$0.1M traded a day")
    desk["now"] += dt.timedelta(days=1)
    desk["page"]["bets"] = [bet(), bet(company="Pop Mart", ticker="POP.HK"), bet(company="Triple A", ticker="AAA")]
    hunch.run()
    assert state()["refused"] == ["RBLX: illiquid: ~$0.1M traded a day", "POP.HK: the desk has it already"]           # a third one is not even looked at


def test_what_it_says_is_put_into_bounds(desk):
    desk["page"]["bets"] = [bet(p=70, by="some day", weeks=300, move_pct=-5, over_if=""), bet(company="United States Natural Gas Fund", ticker="UNG", direction="short", weeks=1, by="2031-01-01")]
    assert hunch.run() == 2
    with db.session() as s:
        a, b = s.scalars(db.select(db.Thesis).order_by(db.Thesis.id))
        assert (a.probability, a.meta["time_stop_days"], a.expected_move_pct, a.meta["claim"]["by"]) == (.7, 260, 10, "2028-01-04") and a.kill_criteria == ["The number stops growing: 45 million players a day"]
        assert (b.direction, b.meta["time_stop_days"], b.meta["claim"]["by"]) == ("short", 20, "2027-02-02")


def test_no_more_than_its_places(desk, monkeypatch):
    monkeypatch.setattr(hunch, "_cfg", lambda: dict(enabled=True, max_open=1, max_new_a_day=2, min_dollar_volume_usd=3e5, exits={"stop_pct": 30}))
    desk["page"]["bets"] = [bet(), bet(company="Pop Mart", ticker="POP.HK")]
    assert hunch.run() == 1 and state()["refused"] == ["Pop Mart: all 1 places are taken"]
    monkeypatch.setattr(hunch, "_cfg", lambda: dict(enabled=False))
    desk["now"] += dt.timedelta(days=1)
    assert hunch.run() == 0


def test_the_desk_itself_keeps_the_places_too(desk):
    hunch.run()
    with db.session() as s:
        for i in range(10):
            s.add(db.Thesis(id=900 + i, ticker=f"T{i}", driver="d", mechanism="", direction="long", probability=.5, expected_move_pct=5, horizon_days=10, tier="small", meta={"source": "hunch"}))
            s.add(db.Proposal(thesis_id=900 + i, symbol=f"T{i}", side="buy", qty=1, entry_ref_price=1, notional=1, state="filled", client_order_id=f"c{i}"))
    assert execution.propose(1) == []
    assert "already 10 open positions from hunch" in next(x["reason"] for x in ledger.load("leads") if x["stance"] == "rejected")


def test_it_sells_when_the_number_turns(desk):
    hunch.run()
    buy()
    with db.session() as s:
        p = s.scalars(db.select(db.Proposal)).one()
        p.filled_at = NOW
    desk["page"] = dict(seen=[], bets=[], held=[])
    desk["now"] = NOW + dt.timedelta(days=5)
    hunch.run()
    assert "LOOK AT THESE" not in desk["asked"][2][3] and "Why: Every child plays it" in desk["asked"][2][3] and "1 of 10 places" in desk["asked"][2][3]
    desk["now"] = NOW + dt.timedelta(days=6)
    desk["page"]["held"] = [dict(ticker="Roblox", verdict="hold", number="52 million", why="still growing")]
    hunch.run()
    assert "LOOK AT THESE TODAY, before anything else (the number now, then hold or sell): Roblox (RBLX)" in desk["asked"][4][3]
    assert hunch.bets()[0]["thesis"].meta["looked"] == [{"day": "2027-01-11", "number": "52 million (hold)"}] and ideas()[0][2] == "open"
    desk["now"] = NOW + dt.timedelta(days=12)
    desk["page"]["held"] = [dict(ticker="RBLX", verdict="sell", number="31 million", why="players have fallen for three weeks"), dict(ticker="XYZ", verdict="sell")]
    hunch.run()
    assert "2027-01-11: 52 million (hold)" in desk["asked"][6][3] and ideas()[0][2] == "killed" and "players have fallen" in desk["said"][-1]
    execution.manage_exits()
    with db.session() as s:
        assert s.scalars(db.select(db.Proposal)).one().exit_reason == "thesis_killed"


def test_a_bet_nobody_bought_is_closed_and_told(desk, monkeypatch):
    hunch.run()
    with db.session() as s:
        db.rules_todo(s, {1: None})
    ledger.reject("RBLX", "long", "risk", "up 31% in a day: not bought for five sessions", "d", thesis_id=1)
    assert hunch.bets()[0]["state"] == "refused"
    desk["now"] += dt.timedelta(days=1)
    with db.session() as s:
        s.get(db.Thesis, 1).opened_at = NOW
    desk["page"]["bets"] = []
    n = len(desk["said"])
    hunch.run()
    assert "RBLX: up 31% in a day: not bought for five sessions" in desk["asked"][2][3] and ideas() == [("RBLX", "long", "killed")] and len(desk["said"]) == n
    desk["now"] += dt.timedelta(days=1)
    desk["page"]["bets"] = [bet()]
    assert hunch.run() == 1                                                                 # said again, tried again


def test_an_order_that_was_not_sent_goes_with_its_idea(desk):
    hunch.run()
    execution.propose(1)
    hunch._end(1, "over")
    with db.session() as s:
        assert s.scalars(db.select(db.Proposal)).one().state == "canceled" and not db.rules_todo(s)


def test_the_notebook_remembers_merges_and_forgets(desk):
    day = lambda n: (dt.date(2027, 1, 5) + dt.timedelta(days=n)).isoformat()
    seen = lambda thing, number, **k: hunch.Page(seen=[dict(thing=thing, number=number, **k)])
    hunch._note(seen("Labubu dolls", "12 shops sold out", source="https://a.example"), day(0))
    hunch._note(seen("labubu dolls", "19 shops sold out", company="Pop Mart", ticker="POP.HK", source="a newspaper"), day(7))
    hunch._note(seen("Labubu resale prices in Japan", "4x"), day(7))
    a, b = hunch.watching()
    assert {a["thing"], b["thing"]} == {"Labubu dolls", "Labubu resale prices in Japan"}
    row = next(r for r in (a, b) if r["thing"] == "Labubu dolls")
    assert hunch._told(row) == "Labubu dolls [Pop Mart POP.HK], since 2027-01-05: 2027-01-05: 12 shops sold out; 2027-01-12: 19 shops sold out" and row["seen"][1]["source"] == ""
    for i in range(8, 18):
        hunch._note(seen("Labubu dolls", f"{i} shops"), day(i))
    assert hunch._told(row := next(r for r in hunch.watching() if r["thing"] == "Labubu dolls")).count("shops") == 6 and "12 shops sold out" in hunch._told(row)         # the first and the last five
    hunch._note(hunch.Page(cross_out=["Labubu dolls"]), day(18))
    assert [r["thing"] for r in hunch.watching()] == ["Labubu resale prices in Japan"]
    hunch._note(hunch.Page(), day(7 + hunch.FORGET + 1))
    assert hunch.watching() == [] and len(ledger.load(hunch.FILE)) == 2                       # kept in the file, with the reason
    hunch._note(hunch.Page(seen=[dict(thing=f"thing{i} number{i}", number=str(i)) for i in range(20)]), day(60))
    for d in range(61, 64):
        hunch._note(hunch.Page(seen=[dict(thing=f"more{d}x{i} other{d}x{i}", number=str(i)) for i in range(20)]), day(d))
    assert len(hunch.watching()) == hunch.ROOM


def test_one_thing_has_one_line(desk):
    """The first day of the notebook: the thinker took the company in brackets for a part of the name, and a bet wrote its thing down a second time."""
    old = [dict(thing="Home chargers for electric cars [Zaptec ZAP.OL]", first="2027-01-02", company="Zaptec", ticker="", seen=[dict(day="2027-01-02", number="sales +39%", source="")]),
           dict(thing="Zaptec home chargers", first="2027-01-01", company="Zaptec ASA", ticker="ZAP.OL", seen=[dict(day="2027-01-01", number="orders NOK 288 million", source="")]),
           dict(thing="Labubu dolls", first="2027-01-02", company="Pop Mart", ticker="POP.HK", seen=[]), dict(thing="Labubu resale prices in Japan", first="2027-01-02", company="Pop Mart", ticker="POP.HK", seen=[]),
           dict(thing="Zaptec home chargers", first="2026-01-01", company="Zaptec", ticker="ZAP.OL", seen=[], out="2026-05-01", why="turned out to be nothing")]
    ledger.save(hunch.FILE, old)
    hunch._note(hunch.Page(seen=[dict(thing="Power sold by Fastned's fast chargers", number="67 GWh", company="Fastned", ticker="FAST.AS"), dict(thing="Fastned fast-charger power [Fastned FAST.AS]", number="margin down", company="Fastned")]), "2027-01-03")
    rows = {r["thing"]: r for r in hunch.watching()}
    assert set(rows) == {"Home chargers for electric cars", "Labubu dolls", "Labubu resale prices in Japan", "Power sold by Fastned's fast chargers"} and len(ledger.load(hunch.FILE)) == 5
    z, f = rows["Home chargers for electric cars"], rows["Power sold by Fastned's fast chargers"]
    assert (z["first"], z["ticker"], [x["number"] for x in z["seen"]]) == ("2027-01-01", "ZAP.OL", ["orders NOK 288 million", "sales +39%"]) and [x["number"] for x in f["seen"]] == ["67 GWh", "margin down"]


def test_neither_a_weak_market_nor_a_dear_exchange_stops_it(desk, monkeypatch):
    """Both did on the first day: half the size because the index stood below its average, and then the fees were too much for the half."""
    monkeypatch.setattr(risk, "regime_multiplier", lambda *a, **k: (.5, "index below 50-day average: size cut"))
    monkeypatch.setattr(simbroker, "round_trip", lambda symbol, notional, px: .045)
    hunch.run()
    buy()
    with db.session() as s:
        p = s.scalars(db.select(db.Proposal)).one()
        assert 240 < p.qty * p.entry_ref_price < 260
    monkeypatch.setattr(simbroker, "round_trip", lambda symbol, notional, px: .055)
    desk["now"] += dt.timedelta(days=1)
    desk["page"]["bets"] = [bet(company="Pop Mart", ticker="POP.HK")]
    hunch.run()
    buy()
    assert "they take 5.5%" in hunch.bets()[1]["why_not"]


def test_notes_put_in_by_hand(desk, monkeypatch, tmp_path):
    from tradebot import inbox
    hunch._note(hunch.Page(seen=[dict(thing="Labubu dolls", number="19 shops sold out")]), "2027-01-04")
    monkeypatch.setattr(inbox, "INBOX", tmp_path)
    (tmp_path / "1-notebook.json").write_text(json.dumps({"notebook": [dict(thing="labubu dolls", day="2026-12-20", number="12 shops sold out", source="https://a.example", company="Pop Mart", ticker="pop.hk"), dict(thing="Glue", day="2027-01-01", number="3 weeks' wait")]}))
    (tmp_path / "2-notebook.json").write_text(json.dumps({"notebook": [dict(thing="Good", day="2027-01-01", number="1"), dict(thing="Bad", day="2027-03-01", number="1")]}))
    assert inbox.import_inbox() == [] and inbox.import_inbox() == []
    assert [hunch._told(r) for r in hunch.watching()] == ["Labubu dolls [Pop Mart POP.HK], since 2026-12-20: 2026-12-20: 12 shops sold out; 2027-01-04: 19 shops sold out", "Glue, since 2027-01-01: 2027-01-01: 3 weeks' wait"]
    assert any("2-notebook.json was invalid" in x for x in desk["said"])                        # all of a file or none
    hunch.run()
    assert "- Glue, since 2027-01-01" in desk["asked"][0][3]


def test_a_little_traded_share_will_do(desk, monkeypatch):
    asked = []
    monkeypatch.setattr(brain, "untradable", lambda t, since=None, least=None: asked.append(least))
    assert hunch.run() == 1 and asked == [300_000]


def test_the_money_stands_beside_the_market(desk, monkeypatch):
    assert hunch.line() == ""
    hunch.run()
    assert hunch.line() == ""                                                                 # nothing bought yet
    buy()
    desk["prices"]["RBLX"] = 90.0
    monkeypatch.setattr(ledger, "last_close", lambda s: ("2027-02-05", 110.0))
    monkeypatch.setattr(ledger, "close_on", lambda s, day: 100.0)
    said = hunch.line()
    assert said.startswith("Slow bets: 1 held, 0 over, +$12") and said.endswith("days: +$25")
    text = "\n".join(page._watching())
    assert said[:40] in text and "- **Roblox players** (Roblox): 45 million players a day" in text
    assert said in review.build() and "hunch" not in ledger.source_summary() and "slow" not in review.rule_record()
    assert "(a slow bet, for months)" in "\n".join(page._owns()) and review._who(hunch.bets()[0]["thesis"]) == "the slow bets"


def test_the_page_says_when_there_is_nothing(desk):
    assert page._watching()[0].startswith("Nothing yet.")
    hunch._note(hunch.Page(seen=[dict(thing="Cold in Texas", number="heating need +20%")]), "2027-01-05")
    hunch._note(hunch.Page(seen=[dict(thing="Cold in Texas", number="heating need +35%")]), "2027-01-06")
    assert "- **Cold in Texas**: heating need +35%. On 5 Jan: heating need +20%." in page._watching()


def test_our_own_counts_week_by_week(desk):
    with db.session() as s:
        for w in range(3):
            for h in range(2):
                at = NOW - dt.timedelta(weeks=w, hours=h + 1)
                s.add(db.Item(source="roblox/top-playing-now", external_id=f"r{w}{h}", title="Roblox top-playing-now snapshot", text=f"1. [FREE 🎁] Blox Fruits ({700_000 - w * 100_000}), 2. Brookhaven 🎁RP ({400_000}), 3.  Steal (an) Egg [X] (5)", observed_at=at))
                s.add(db.Item(source="steam/players", external_id=f"s{w}{h}", title="AION 2", text=f"AION 2 (036570.KS): {60_000 + w * 1000} playing on Steam", observed_at=at))
    text = hunch.players(NOW)
    assert "- Roblox, its most played games together: -, -, -, -, -, 900,005, 1,000,005, 1,100,005" in text and "- Roblox: Blox Fruits: -, -, -, -, -, 500,000, 600,000, 700,000" in text
    assert "- Steam: AION 2 (036570.KS): -, -, -, -, -, 62,000, 61,000, 60,000" in text and text.index("together") < text.index("Blox Fruits")
    assert hunch.players(NOW + dt.timedelta(weeks=30)) == ""


def test_apps_that_stay_in_the_charts(world, monkeypatch):  # noqa: F811
    top = {"us": ["Chat", "Maps"], "jp": ["Maps"]}

    def get(url, **k):
        land = url.split("/v2/")[1].split("/")[0]
        if land not in top:
            raise httpx.ConnectError("no")
        return httpx.Response(200, json={"feed": {"results": [{"name": n, "artistName": "Maker"} for n in top[land]]}}, request=httpx.Request("GET", url))
    monkeypatch.setattr(pulse, "_get", get)
    day = lambda n: (dt.date(2027, 1, 5) + dt.timedelta(days=n)).isoformat()
    assert hunch.charts(day(0)) == ""
    top["us"] = ["Chat", "Maps", "Craze"]
    assert all(hunch.charts(day(n)) == "" for n in range(1, 7)) and hunch.charts(day(6)) == ""            # a second look on the same day is no second day
    assert hunch.charts(day(7)) == "- Craze (Maker): us since 2027-01-06, now 3"                           # what was there from the start is no news
    top["us"] = ["Chat"]
    assert hunch.charts(day(8)) == "" and hunch.charts(day(40)) == ""


def test_a_source_that_fails_does_not_cost_the_day(desk, monkeypatch):
    monkeypatch.setattr(hunch, "players", lambda now: 1 / 0)
    monkeypatch.setattr(explore, "left_lying", lambda *a: ["Glue | nobody knows who makes it"])
    hunch.run()
    assert "PLAYERS" not in desk["asked"][0][3] and "- Glue | nobody knows who makes it" in desk["asked"][0][3]


def test_two_weeks_without_a_bet(desk):
    hunch.run()
    with db.session() as s:
        s.get(db.Thesis, 1).opened_at = NOW - dt.timedelta(days=20)
    assert "no bet for two weeks" in hunch.ask(hunch.bets(), NOW) and "no bet for two weeks" not in hunch.ask(hunch.bets(), NOW - dt.timedelta(days=10))


def test_its_notebook_is_kept_outside_the_server_and_its_state_is_seen(desk):
    hunch.run()
    assert feed.status()["hunch"]["watching"] == 1 and "Roblox players" in str(feed.bundle()["ledger/hunches.json"])


def reply(code, text="", js=None):
    req = httpx.Request("GET", "https://x.example")
    return httpx.Response(code, json=js, request=req) if js is not None else httpx.Response(code, text=text, request=req)


def test_two_years_of_one_thing(monkeypatch):
    asked = []
    monkeypatch.setattr(pulse, "PAUSE", 0)
    monkeypatch.setattr(pulse, "_kept", {})
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: asked.append(url) or reply(200, js={"items": [{"timestamp": f"2026{m:02d}{d:02d}00", "views": m * 100 + d} for m in (10, 11) for d in (1, 3)]}))
    assert pulse.whats_moving("interest", "star Wars: Andor").endswith("by month (the last one is not over): 2026-10 1,002, 2026-11 1,102")
    assert "/en.wikipedia/all-access/user/Star_Wars%3A_Andor/daily/" in asked[0]
    pulse.whats_moving("interest", "ja:ちいかわ")
    assert "/ja.wikipedia/" in asked[1] and "%E3%81%A1" in asked[1]
    assert "not available right now" in pulse.whats_moving("interest", "")
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: reply(404, js={}))
    assert "has no page called 'nix'" in pulse.whats_moving("interest", "nix")


def test_the_weather_against_normal(monkeypatch):
    monkeypatch.setattr(pulse, "PAUSE", 0)
    monkeypatch.setattr(pulse, "_kept", {})

    class Day(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2027, 1, 5, 13, tzinfo=tz)
    monkeypatch.setattr(pulse.dt, "datetime", Day)
    table = lambda days, v: "Product: x\nRegion|" + "|".join(days) + "|Total\n1|" + "|".join("9" for _ in days) + "|63\nCONUS|" + "|".join(map(str, v)) + "|1\n"
    week = [f"202701{d:02d}" for d in range(4, 11)]
    early = [f"202612{d}" for d in range(30, 32)]

    def get(url, *a, **k):
        if "climatology" in url:
            return reply(200, table(["0104", "0105", "0106", "0107", "0108", "0109", "0110", "1230", "1231"], [30] * 9))
        return reply(404, "") if "2027/01/05" in url else reply(200, table(week, [36] * 7)) if "2027/01/04" in url else reply(200, table(early, [27, 27]))
    monkeypatch.setattr(sources, "safe_get", get)
    text = pulse.whats_moving("weather")
    assert "heating in the seven days from 2027-01-04" in text and ": +20% against the normal" in text and "said -10% for its own seven days" in text and "01/04 36 (30)" in text and "no reason" in text


def test_the_prompt_and_the_tools_agree():
    for name in ("whats_moving", "news_search", "company"):
        assert f"`{name}`" in hunch.SYSTEM and any(t["name"] == name for t in explore.EXPLORER_TOOLS)
    assert {"interest", "weather"} <= set(pulse.LISTS) and "'interest'" in pulse.TOOL["description"] and "'weather'" in pulse.TOOL["description"]
    c = hunch._cfg()
    assert c["enabled"] and c["max_open"] == 10 and c["exits"]["target_r_min"] >= 99 and cards._symbol("RBLX") == "RBLX"
