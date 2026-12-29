"""The fifth independent check of the code and the check of the prompts, both of 29 December 2026: what they proved, as tests."""
import datetime as dt
import io
import zipfile
from types import SimpleNamespace

import pytest

from test_cards import FULL, desk as cards_desk, get  # noqa: F401
from test_happened import desk as promise_desk, lead  # noqa: F401
from test_hkunlock import HK, bars, desk as unlock_desk, seen  # noqa: F401

from tradebot import brain, cards, db, diary, earnings, explore, happened, hkunlock, ledger, notices, pulse, recorder, simbroker

D = dt.date


# ---------- promises ----------

def test_a_promise_is_looked_up_when_its_last_day_is_over_in_new_york_too(promise_desk):
    """At one in the morning UTC it is still the last day there; a paper of that evening was missed, and a "no" is never asked again."""
    ledger.save("leads", [lead(1, by="2026-12-31"), lead(2, by="2026-12-30")])
    promise_desk.today = "2027-01-01"
    assert happened.run() == 1 and promise_desk.seen() == {"L1": None, "L2": "yes"}
    promise_desk.today = "2027-01-02"
    assert happened.run() == 1 and promise_desk.seen()["L1"] == "yes"


def test_a_report_that_moves_during_the_search_is_asked_again(promise_desk, monkeypatch):
    ledger.save("leads", [lead(1, by="2026-12-30")])
    was = happened._checked

    def moved(*a):
        ledger.save("leads", [lead(1, by="2027-02-01")])
        return was(*a)
    monkeypatch.setattr(happened, "_checked", moved)
    assert happened.run() == 0 and promise_desk.seen() == {"L1": None} and promise_desk.told == []


def test_old_thrown_away_ideas_with_a_mixed_chance_are_not_looked_up(promise_desk):
    ledger.save("leads", [lead(1, stance="rejected", source="cards", outsider=.1, flagged="2026-12-28", by="2026-12-29"), lead(2, stance="rejected", source="cards", outsider=.1, flagged="2026-12-29", by="2026-12-30")])
    assert happened.run() == 1 and promise_desk.seen() == {"L1": None, "L2": "yes"}


@pytest.mark.parametrize("said, day", [
    ("The 10-K for the year ended 2026-12-31, filed by 2027-02-20, shows silver output above 17 million ounces", D(2027, 2, 20)), ("On 5 January 2027 the court rules", D(2027, 1, 5)),
    ("Between 2027-01-04 and 2027-01-08 the agency publishes it", D(2027, 1, 8)), ("The vote passes before 12 January 2027; the deal of 3 March 2027 is another matter", D(2027, 1, 12)),
    ("It never says when", None), ("", None)])
def test_the_last_day_of_a_sentence_is_the_one_after_by(said, day):
    assert cards.last_day(said) == day


@pytest.mark.parametrize("said", ["Futures put the probability of a January cut at 25% or lower on 20 January 2027", "CME FedWatch shows odds of a March cut of 60% or more by 2027-01-28.",
                                  "The panel says the drug lowers the likelihood of relapse by 30% by 2027-01-29."])
def test_the_odds_of_a_market_are_the_event_and_not_our_chance(said):
    assert ledger.event({"should": said, "p_happens": .3}) == said


def test_our_own_chance_still_leaves_the_sentence():
    assert "0.7" not in ledger.event({"should": "Company X wins the vote of its owners (p 0.7). It then files its report (p 0.25).", "p_happens": .7})


def test_the_forecast_of_the_price_moves_along_with_the_report(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path)
    ledger.save("leads", [lead(1, thesis_id=1, by="2027-02-08")])
    ledger.save("predictions", [dict(id="P1", subject="RBLX", question="Rises 20% within 5 days (thesis #1, small)", made="2027-02-05", resolve_by="2027-02-10", status="open", thesis_id=1),
                                dict(id="P2", subject="X", question="q", made="2027-02-05", resolve_by="2027-02-10", status="open", thesis_id=2)])
    recorder.on_report_moved(1, D(2027, 2, 8), D(2027, 2, 16))
    mine, other = ledger.load("predictions")
    assert (mine["resolve_by"], mine["question"], mine["status"]) == ("2027-02-18", "Rises 20% within 13 days (thesis #1, small)", "open") and other["resolve_by"] == "2027-02-10"
    recorder.on_report_moved(1, D(2027, 2, 16), None)
    assert [p["status"] for p in ledger.load("predictions")] == ["withdrawn", "open"]


# ---------- company reports ----------

def _call(**k):
    return SimpleNamespace(**(dict(stance="beat", checks=[], confidence=.7, expected_reaction_pct=20.) | k))


@pytest.mark.parametrize("move, sure, tier", [(3., .6, "watch"), (3., .8, "small"), (5., .6, "small"), (-5., .6, "small"), (2., .9, "watch")])
def test_a_calm_share_is_no_trade_that_the_order_code_then_refuses(move, sure, tier):
    assert earnings._tier(_call(confidence=sure, expected_reaction_pct=move), 2.0) == tier


def test_the_run_at_noon_sees_what_was_corrected_since_the_morning(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/e.db")
    now, hour, asked = [dt.datetime(2027, 1, 29, 6)], ["time-after-hours"], []

    class Day(dt.date):
        @classmethod
        def today(cls):
            return dt.date(now[0].year, now[0].month, now[0].day)

    def ask(url, params, **k):
        asked.append(now[0])
        return SimpleNamespace(json=lambda: {"data": {"rows": [{"symbol": "XOM", "time": hour[0]}] if params["date"] == "2027-01-29" else []}})
    monkeypatch.setattr(earnings, "dt", SimpleNamespace(datetime=dt.datetime, timedelta=dt.timedelta, time=dt.time, UTC=dt.UTC, date=Day))
    monkeypatch.setattr(earnings, "utcnow", lambda: now[0])
    monkeypatch.setattr(earnings, "load_yaml", lambda f: {"core": {"XOM": {}}})
    monkeypatch.setattr(earnings.httpx, "get", ask)
    assert earnings.calendar()["XOM"]["time"] == "time-after-hours"
    n, hour[0], now[0] = len(asked), "time-pre-market", dt.datetime(2027, 1, 29, 8, 59)
    assert earnings.calendar()["XOM"]["time"] == "time-after-hours" and len(asked) == n       # three hours: the steps of one run do not ask again
    now[0] = dt.datetime(2027, 1, 29, 12)
    assert earnings.calendar()["XOM"]["time"] == "time-pre-market"


def test_the_report_of_the_quarter_before_is_no_answer(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/e.db")
    monkeypatch.setattr(earnings, "utcnow", lambda: dt.datetime(2027, 2, 2, 6))
    monkeypatch.setattr(earnings, "reaction", lambda *a: 1.0)
    monkeypatch.setattr(earnings, "load_yaml", lambda f: {"core": {"XOM": {}}})
    monkeypatch.setattr(earnings, "append_lesson", lambda *a, **k: None)
    monkeypatch.setattr(recorder, "on_earnings_scored", lambda i: None)
    day = ["2026-10-30"]
    said = lambda: earnings.Actual(reported=True, eps=1.88, kpis={}, guidance="maintain", reaction_pct=-.3, notes="", report_date=day[0], report_time="pre-market")
    monkeypatch.setattr(earnings, "claude", lambda: SimpleNamespace(research=lambda *a, **k: "n", parse=lambda *a, **k: said()))
    with db.session() as s:
        s.add(db.Prediction(ticker="XOM", event="earnings", event_date=D(2027, 1, 29), consensus={"time": "time-pre-market"}, stage="frozen", payload={"stance": "beat", "expected_reaction_pct": 3.0, "kpis": []}))
    row = lambda: db.session().__enter__().scalars(db.select(db.Prediction)).one()
    earnings._score("XOM", row())
    assert row().stage == "frozen"
    day[0] = "2027-01-29"
    earnings._score("XOM", row())
    assert row().stage == "scored" and row().score["actual_reaction"] == 1.0


# ---------- notices, holidays, Hong Kong ----------

def test_brazils_last_notices_of_december_are_read_in_january(monkeypatch):
    head = "Data_Entrega;Nome_Companhia;Categoria;Assunto;Link_Download\n"
    files = {2026: head + "2026-12-29;OLD;Fato Relevante;too old;u0\n2026-12-31;VALE S.A.;Fato Relevante;dam closed;u2\n"}

    def ask(url, **k):
        year = int(url[-8:-4])
        if year not in files:
            raise LookupError("404")
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("a.csv", files[year].encode("latin-1"))
        return SimpleNamespace(content=b.getvalue())
    monkeypatch.setattr(pulse, "_get", ask)
    today = [D(2027, 1, 3)]
    monkeypatch.setattr(notices, "_day", lambda back=0: today[0] - dt.timedelta(days=back))
    assert [r[1] for r in notices._brazil(2)] == ["VALE S.A."]                    # the new file does not exist yet
    files[2027] = head + "2027-01-02;ITAU;Fato Relevante;x;u3\n"
    assert [r[1] for r in notices._brazil(2)] == ["VALE S.A.", "ITAU"]
    files.pop(2026)
    with pytest.raises(LookupError):                                              # without the file that holds the days asked for the board is out of order, and says so
        notices._brazil(2)
    today[0] = D(2027, 1, 20)
    assert notices._brazil(2) == []


def test_the_holidays_that_were_missing(monkeypatch):
    shut = lambda s, *d: all(x in simbroker.closed_days(s) for x in d)
    assert shut("BBCA.JK", D(2027, 1, 5)) and shut("600519.SS", D(2027, 2, 8), D(2027, 10, 7)) and shut("NOKIA.HE", D(2027, 12, 6)) and shut("AIR.NZ", D(2027, 2, 8)) and shut("EQNR.OL", D(2027, 12, 24))
    assert simbroker.OFF[".PA"][D(2027, 12, 24)] == dt.time(14, 5) and simbroker.OFF[".MC"][D(2027, 12, 31)] == dt.time(14, 0) and D(2027, 1, 4) not in simbroker.closed_days("600519.SS")
    assert all(d.weekday() < 5 for days in simbroker.OFF.values() for d in days if d.year == 2027 and d != D(2027, 1, 1))


def test_the_readers_short_does_not_cost_the_rule_its_trade(unlock_desk, monkeypatch):
    """The two readers were short Zhipu until the very opening at which the rule wanted in: refused once, never asked again, not even counted on paper."""
    ours = {"6082.HK"}
    monkeypatch.setattr(hkunlock, "short_now", lambda s: set(ours))
    assert hkunlock.run() == [] and seen()["6082.HK"]["why"].startswith("already short") and unlock_desk.rejected == []
    ours.clear()
    unlock_desk.now = dt.datetime(2026, 12, 30, 20, 0, tzinfo=HK)                 # that trade is over: a day late still worked in the test
    assert len(hkunlock.run()) == 1


# ---------- finds ----------

def test_a_find_nobody_has_looked_up_is_not_thrown_away_without_a_fact(cards_desk, monkeypatch):
    bare = FULL(link="ASSUMED: it sells the toy", size="not found")
    close = lambda i, why, **k: db.session().__enter__() and _close(i, why, **k)

    def _close(i, why, **k):
        with db.session() as s:
            return cards.read_by_hand(s, i, why, **k)
    i = cards.add("FIVE", "long", bare, "free", 5)
    with db.session() as s:
        c = s.get(db.Card, i)
        c.status, c.boxes = "ready", dict(c.boxes) | {"link": "not found, nobody got to look", "size": "not found, nobody got to look"}
    assert not close(i, "a story, nothing that settles", only_read=True)
    assert get(i).status == "new" and "size" not in get(i).boxes and get(i).boxes["what"].startswith("A glue plant")
    assert close(i, "the toy is 3% of its sales", only_read=True) and get(i).status == "read"             # a fact closes it
    j = cards.add("TOYS", "long", bare, "free", 5)
    with db.session() as s:                                                                               # what its finder wrote comes back to life, and it is sent back once only
        c = s.get(db.Card, j)
        c.status, c.boxes = "ready", dict(c.boxes) | {"link": f"{cards.NOT_FOUND}, nobody got to look. The finder wrote, without a source that holds: ASSUMED: it sells the toy", "size": f"{cards.NOT_FOUND}, nobody got to look"}
    assert not close(j, "a story", only_read=True) and get(j).boxes["link"] == "ASSUMED: it sells the toy" and "size" not in get(j).boxes and get(j).result == "sent back: a story"
    assert not cards._bare(get(j), cards.gaps(get(j))) and close(j, "a story", only_read=True) and get(j).status == "read"
    j = cards.add("TOY2", "long", bare, "free", 5)
    assert close(j, "taken up as idea 7") and get(j).status == "read"                                      # taken up or thrown away as an idea: closed as before


def test_an_assumed_tie_is_looked_up_and_reaches_the_readers(cards_desk):
    i = cards.add("CART.DE", "short", FULL(link="ASSUMED: CartonCo probably buys its glue there; its yearly report would name the plant"), "free", 5)
    cards.advance()
    with db.session() as s:
        m = s.get(db.Mission, get(i).lookup_id)
        assert m.seeds == ["link"] and "ASSUMED: CartonCo probably" in m.brief
        m.status, m.dossier, m.finished_at = "done", {"boxes": {"link": "It sells the same boxes to the same shops", "looked_in": "annual report"}}, db.utcnow()
    cards.advance()
    cards.advance()
    assert get(i).status == "ready" and get(i).boxes["link"].startswith("NOT FOUND") and "ASSUMED: CartonCo probably" in get(i).boxes["link"]
    k = {"link": "ASSUMED: it probably buys its glue from the plant that burned", "size": "not found"}
    assert not cards._bare(SimpleNamespace(via="free", boxes=k), ["link", "size"]) and cards._bare(SimpleNamespace(via="free", boxes={"link": "not found"}), ["link", "size"])


def test_what_a_second_scout_assumed_gets_onto_the_open_card(cards_desk):
    i = cards.add("CART.DE", "short", FULL(link="", size=""), "sonnet", 3)
    assert cards.add("CART.DE", "short", FULL(link="ASSUMED: CartonCo buys its glue in Lemgo; its annual report would show it", size="a fifth of its sales, no address"), "free", 3) == i
    assert get(i).boxes["link"].startswith("ASSUMED: CartonCo") and get(i).boxes["size"].startswith("a fifth") and "link" in cards.gaps(get(i))
    cards.add("CART.DE", "short", FULL(link="ASSUMED: something else altogether"), "free", 3)
    assert get(i).boxes["link"].startswith("ASSUMED: CartonCo")                                          # a guess does not push out a guess


def test_a_paper_that_does_not_exist_proves_no_tie(cards_desk, monkeypatch):
    monkeypatch.setattr(cards, "_dead", lambda text: "made-up" in text)
    i = cards.add("CART.DE", "short", FULL(link="PAPER: buys its glue there, https://made-up.example/404"), "free", 4)
    cards.advance()
    with db.session() as s:
        assert "link" in s.get(db.Mission, get(i).lookup_id).seeds


# ---------- scouts ----------

def test_odd_needs_words_that_do_not_fit(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/o.db")
    words = {"war": "", "bells": "thirteen bells, nobody says why"}
    for k in words:
        with db.session() as s:
            s.add(db.Item(source="x", source_tier=4, external_id=k, title=k, text="x"))
    said = lambda title: brain.TriageOut(kind="witness", tickers=[], driver=f"About {title}", novelty=.9, materiality=.01, urgency="slow", reason="r", odd=True, odd_words=words[title])
    monkeypatch.setattr(brain, "claude", lambda: SimpleNamespace(parse=lambda p, m, sy, user, *a, **k: said("war" if "war" in user else "bells")))
    brain.triage_pending()
    with db.session() as s:
        assert {i.title: i.triage["odd"] for i in s.scalars(db.select(db.Item))} == {"war": False, "bells": True}
        assert [x.theme for x in s.scalars(db.select(db.Lead))] == ["About bells"]


def _mission(angle, **k):
    with db.session() as s:
        m = db.Mission(angle=angle, brief="", seeds=[], **(dict(kind="free", status="done", dossier={}) | k))
        s.add(m)
        s.flush()
        return m.id


def test_an_empty_report_is_no_story_and_what_was_left_lying_is_handed_on(tmp_path, monkeypatch):
    """Within two days the reports of scouts who had found nothing taught the next ones to find nothing: 6% of the free missions came back empty at first, 60 to 70% at the end."""
    db.init_db(f"sqlite:///{tmp_path}/m.db")
    line = "The Szeged car plant stopped on 22 December, no permit | https://a.example/1 | missing: too small"
    _mission("Scout pass found nothing that clears the bar", dossier={"finds": [], "left_lying": [line, "short"]})
    _mission("Glue plant burned down", dossier={"finds": [{"what": "x"}], "left_lying": [line.replace("no permit", "no paper"), "A ferry line in Norway sails without its largest ship since Friday | not found | missing: size"]})
    _mission("Follow the ferry", kind="follow", dossier={"finds": []})
    assert [m.angle for m in explore._stories()] == ["Follow the ferry", "Glue plant burned down"]
    got = explore.left_lying()
    assert len(got) == 2 and "ferry" in got[1] and "Szeged" in got[0]              # each thing once, the newest wording
    assert len(explore.left_lying(n=1)) == 1
    monkeypatch.setattr(ledger, "movers_digest", lambda: "")
    text = explore._context()
    assert "LEFT LYING" in text and "Szeged" in text and "found nothing that clears" not in text


def test_left_lying_keeps_what_is_missing_and_leaves_out_what_is_no_secret(tmp_path):
    db.init_db(f"sqlite:///{tmp_path}/l.db")
    long = "A tannery in Arequipa has stood still since Friday, says its union, " * 5
    _mission("Glue plant in Lemgo burned down with all its presses", dossier={"finds": [{"what": "x"}], "left_lying": [
        f"{long} | https://a.example/{'x' * 200} | missing: who buys its leather", "A strike at the port of Antwerp | https://a.example/3 | missing: nothing, widely told already",
        "The glue plant in Lemgo burned down, presses lost | https://a.example/4 | missing: a listed owner"]})
    got = explore.left_lying()
    assert "missing: who buys its leather" in got[0] and "x" * 200 in got[0] and len(got) == 1


def test_only_free_scouts_are_asked_what_they_left_lying():
    free, other = (explore.dossier_form(k).model_json_schema()["properties"] for k in ("free", "follow"))
    assert "left_lying" in free and "left_lying" not in other and "without a listed company" in free["finds"]["description"] and "everybody knows" in other["finds"]["description"]


def test_a_free_scout_reads_what_the_others_left(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/r.db")
    _mission("Glue plant burned down", dossier={"finds": [{"what": "x"}], "left_lying": ["A ferry line in Norway sails without its largest ship since Friday | https://n.example | missing: size"]})
    asked = []

    def agent(purpose, model, system, task, *a, **k):
        asked.append(task)
        raise RuntimeError("enough")
    monkeypatch.setattr(explore, "claude", lambda: SimpleNamespace(agent=agent))
    mid = _mission("Free: anywhere", status="running")
    explore.run_mission(mid)
    assert "THE DESK HAS THESE STORIES" in asked[0] and "Glue plant" in asked[0] and "LEFT LYING" in asked[0] and "largest ship" in asked[0]


def test_the_diary_is_not_told_the_opposite_of_its_own_rule():
    text = explore.explorer_system("diary")
    assert text.startswith(diary.SYSTEM) and "WHEN COUNTS" not in text and "over all the same" not in text and cards.boxes_text().split("\n")[1] in text
    assert "WHEN COUNTS" in explore.explorer_system("free") and "WHEN COUNTS" in explore.explorer_system("follow")


def test_the_watch_list_forgets(tmp_path, monkeypatch):
    monkeypatch.setattr(explore, "get_settings", lambda: SimpleNamespace(knowledge_dir=tmp_path))
    assert explore.watch_list() == ""
    day = lambda n: (db.utcnow().date() - dt.timedelta(days=n)).isoformat()
    (tmp_path / "watch.md").write_text(f"# Watch\n\n- [{day(40)}] OLD: gone\n  second line\n- [{day(3)}] NEW: look at it\n  its second line\n")
    assert explore.watch_list() == f"- [{day(3)}] NEW: look at it\n  its second line"


def test_one_line_for_each_story_among_the_strange_things():
    """Of 84 items marked odd on 27 and 28 December 54 were the strike on Havana; nine of its lines were still left at 40% of the words in common, three at a quarter."""
    rows = [("Trump says a strike destroyed a missile site", "Trump says U.S. strike destroyed drone and missile site in Port of Havana - Miami Herald"),
            ("The US struck a drone site in Havana", "US strike on Havana drone site: what we know"), ("Thirteen bells", "Thirteen bells rang in Styria")]
    assert [r[0] for r in explore._one_each(rows)] == ["Trump says a strike destroyed a missile site", "Thirteen bells"]
    two = [("Strike on Havana confirmed", "US confirms reported strike on Havana, claims possible disruption"), ("Nscale site collapsed", "Nscale confirms reported collapse at its data centre, claims possible disruption")]
    assert len(explore._one_each(two)) == 2                                                               # words of newspapers are no story
