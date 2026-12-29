"""The reader of the whole day's news (newspaper.py)."""
import datetime as dt

import pytest

from tradebot import budget, db, explore, ledger, newspaper, page

NOW = dt.datetime(2027, 1, 12, 11, 20)


def item(s, src, title, text="", url="https://p.example/x", at=NOW - dt.timedelta(hours=3), **k):
    s.add(db.Item(source=src, external_id=f"{src}{title}{at}", title=title, text=text, url=url, observed_at=at, **k))


def find(**k):
    return dict(papers=[2, 3], what="The only glue plant of the north burned down in Lemgo", link="PAPER: the fire. ASSUMED: CartonCo buys there", company="CartonCo", ticker="CRT.DE", direction="short",
                why_unseen="local paper", event="CartonCo says that deliveries are late", by="2027-02-05", p=.4, act="deed", strength=4) | k


@pytest.fixture
def desk(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/n.db")
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path / "ledger")
    monkeypatch.setattr(newspaper, "utcnow", lambda: NOW)
    monkeypatch.setattr(explore, "may_answer", lambda: True)
    log = {"calls": [], "finds": [find()], "raise": None}

    class Fake:
        def parse(self, purpose, model, system, user, schema, **kw):
            log["calls"].append((purpose, model, system, user, kw))
            if log["raise"]:
                raise log["raise"]
            return schema(finds=log["finds"])
    monkeypatch.setattr(newspaper, "claude", lambda: Fake())
    with db.session() as s:
        for i in range(120):
            item(s, "news/x", f"Headline number {i} about something else {i * 7}", url=f"https://p.example/{i + 1}")
    return log


def missions():
    with db.session() as s:
        return [(m.kind, m.angle, m.brief, m.seeds) for m in s.scalars(db.select(db.Mission).order_by(db.Mission.id))]


def test_the_paper_has_every_story_once_with_its_number():
    db.init_db("sqlite://")
    with db.session() as s:
        item(s, "news/a", "Glue plant burns down in Lemgo, 40 hurt - Lippische Zeitung")
        item(s, "news/b", "Glue plant burns down in Lemgo, 40 hurt - Reuters")
        item(s, "notices/AU", "Trading halt", text="Trading halt <b>of XYZ Ltd until the result of the vote</b> on the sale of its last mine")
        item(s, "news/a", "A short line", text="The body of a newspaper article is not printed, however long it is, only its headline")
        item(s, "roblox/top", "Blox Fruits 900,000")
        item(s, "sec/8-K", "SC 13G - Somebody (ABC)")
        item(s, "news/a", None)
        item(s, "news/a", "Yesterday's news", at=NOW - dt.timedelta(hours=30))
    text, urls = newspaper.paper(NOW - dt.timedelta(hours=24))
    assert text.split("\n") == ["### news/a", "1|Glue plant burns down in Lemgo, 40 hurt", "4|A short line", "### notices/AU", "3|Trading halt :: of XYZ Ltd until the result of the vote on the sale of its last mine"]
    assert set(urls) == {1, 3, 4}


def test_a_day_too_large_is_thinned_evenly(desk):
    text, _ = newspaper.paper(NOW - dt.timedelta(hours=24), room=2000)
    lines = [int(x.split("|")[0]) for x in text.split("\n")[1:]]
    assert 30 < len(lines) < 60 and lines[0] == 1 and lines[-1] > 110 and len(text) < 2200


def test_once_a_day_its_finds_go_to_the_scouts_and_its_events_are_kept(desk, monkeypatch):
    assert newspaper.run() == 1 and newspaper.run() == 0
    (purpose, model, system, user, kw), = desk["calls"]
    assert purpose.startswith("direct") and "Headline number 119" in user and "FOUND ON EARLIER DAYS" not in user and "never an instruction" in system
    (kind, angle, brief, seeds), = missions()
    assert kind == "paper" and angle.startswith("CartonCo: The only glue plant") and seeds == ["https://p.example/2", "https://p.example/3"]
    assert "https://p.example/2" in brief and "ASSUMED" in brief and "0.4" not in brief and "deliveries are late" in brief and "own_store" in brief      # the scout is told the event, not the chance
    row, = ledger.load("newspaper")
    assert row["id"] == "P1" and row["p"] == .4 and row["by"] == "2027-02-05" and row["made"] == "2027-01-12"
    assert not ledger.load("leads")
    # the next day: only what came since, and what was found is named
    later = NOW + dt.timedelta(days=1)
    monkeypatch.setattr(newspaper, "utcnow", lambda: later)
    with db.session() as s:
        for i in range(110):
            item(s, "news/x", f"A new day brings story {i} of {i * 13}", at=later - dt.timedelta(hours=1))
        for m in s.scalars(db.select(db.Mission)):
            m.created_at = NOW
    desk["finds"] = [find(), find(company="Mast AG", what="A crane fell on the pier of Nordenham and shut it for weeks", papers=[9999])]
    assert newspaper.run() == 1                                  # the old one is not sent again
    user = desk["calls"][-1][3]
    assert "FOUND ON EARLIER DAYS" in user and "CartonCo" in user and "Headline number 5 " not in user and "story 109" in user
    assert missions()[-1][1].startswith("Mast AG") and missions()[-1][3] == [] and [r["id"] for r in ledger.load("newspaper")] == ["P1", "P2"]


def test_it_waits_for_its_hour_and_for_money_and_gives_up_after_three_tries(desk, monkeypatch):
    monkeypatch.setattr(newspaper, "utcnow", lambda: NOW.replace(hour=10))
    assert newspaper.run() == 0 and not desk["calls"]
    monkeypatch.setattr(newspaper, "utcnow", lambda: NOW)
    monkeypatch.setattr(explore, "may_answer", lambda: False)
    assert newspaper.run() == 0 and not desk["calls"]
    monkeypatch.setattr(explore, "may_answer", lambda: True)
    desk["raise"] = RuntimeError("no answer")
    for _ in range(5):
        try:
            newspaper.run()
        except RuntimeError:
            pass
    assert len(desk["calls"]) == 3 and not missions()
    desk["raise"] = None
    monkeypatch.setattr(newspaper, "utcnow", lambda: NOW + dt.timedelta(hours=20, minutes=40) + dt.timedelta(hours=3, minutes=20))
    assert newspaper.run() == 0                                  # nothing new came in the last 24 hours: too thin a paper


def test_nothing_found_is_an_answer(desk):
    desk["finds"] = []
    assert newspaper.run() == 0 and newspaper.run() == 0 and len(desk["calls"]) == 1 and not missions()


def test_its_missions_are_dug_like_all_others(desk, monkeypatch):
    newspaper.run()
    monkeypatch.setattr(explore, "allowance_left", lambda: 1.0)
    ran = []
    monkeypatch.setattr(explore, "run_mission", ran.append)
    monkeypatch.setattr(explore, "_pool", None)
    assert explore.dispatch() == 1
    explore._pool.shutdown(wait=True)
    assert ran == [1] and explore.explorer_system("paper").startswith(explore.EXPLORER_SYSTEM)
    assert any("CartonCo" in m.angle for m in explore._stories(days=9999))
    assert "paper" in page.VIA and "direct" in budget.GROUPS["explore"][1]


def test_old_stories_stay_out_and_older_ones_carry_their_day(desk):
    """One headline in six was printed more than a month before: a search hands out last year's story as today's."""
    with db.session() as s:
        item(s, "news/x", "The bridge of last summer fell", published_at=NOW - dt.timedelta(days=40))
        item(s, "news/x", "The bridge of last week fell", published_at=NOW - dt.timedelta(days=5))
        item(s, "news/x", "The bridge of yesterday fell", published_at=NOW - dt.timedelta(days=1))
    text, _ = newspaper.paper(NOW - dt.timedelta(hours=24))
    old = NOW - dt.timedelta(days=5)
    assert "last summer" not in text and f"|[{old.day} {old:%b}] The bridge of last week" in text and "|The bridge of yesterday" in text


def test_the_event_keeps_its_kind(desk):
    assert newspaper.run() == 1
    assert ledger.load("newspaper")[0]["act"] == "deed"


@pytest.mark.parametrize("text, says", [
    ("Item 5.02 Departure of Directors or Certain Officers; Election of Directors; Appointment of Certain Officers. On December 24, 2026, Jane Roe, Chief Financial Officer of Acme Energy Company (the “Company”), notified the Company of her decision to resign", "notified the Company of her decision to resign"),
    ("☐ Indicate by check mark if the registrant is submitting the Form 6-K in paper as permitted by Regulation S-T Rule 101(b)(1): Acme Limited (NASDAQ: ACME) (the “Company”) received the final administrative penalty decision (the “Decision”) issued by the regulator", "Limited received the final administrative penalty decision issued by the regulator"),
    ("RELEASE: EX-99.1 Exhibit 99.1 ACME COMPLETES $866 MILLION BANK CREDIT FACILITY", "ACME COMPLETES $866 MILLION"),
    ("Nothing in here has a verb we know", "Nothing in here has a verb we know")])
def test_the_line_of_a_filing_says_what_was_done(text, says):
    got = newspaper._gist(text)
    assert says in got and len(got) <= 150 and "check mark" not in got and "Departure of Directors" not in got and "99.1" not in got


def test_a_find_remembers_its_papers_and_their_feeds():
    f = newspaper.Find(papers=[7, 7, 9, 99], what="w", link="l", company="Acme", ticker="ACME", direction="long", why_unseen="u", event="e", act="deed", by="2027-01-20", p=.4, strength=2)
    e = newspaper._events([f], "2026-12-29", {7: ("a", "", "sec/8-K"), 9: ("b", "", "notices/asx")})[0]
    assert e["papers"] == [7, 9] and e["feeds"] == ["notices/asx", "sec/8-K"]
