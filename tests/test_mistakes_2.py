"""Small deliberate mistakes in the newest code that no other test noticed. One test for each real gap."""
import datetime as dt
import json

import pytest

from tradebot import db, ledger, newspaper
from test_newspaper import NOW, desk, find, item, missions  # noqa: F401


def state():
    with db.session() as s:
        return json.loads(db.kv_get(s, newspaper.KEY) or "{}")


def papers(rows, **k):
    db.init_db("sqlite://")
    with db.session() as s:
        for src, title, *text in rows:
            item(s, src, title, text=text[0] if text else "", url=f"https://p.example/{len(title)}")
    return newspaper.paper(NOW - dt.timedelta(hours=24), **k)[0]


def fill(n, at, word="story"):
    with db.session() as s:
        for i in range(n):
            item(s, "news/x", f"Later {word} {i} of {i * 13}", at=at)


def age_missions():
    with db.session() as s:
        for m in s.scalars(db.select(db.Mission)):
            m.created_at = NOW


def test_exactly_a_hundred_papers_are_a_day(desk, monkeypatch):
    monkeypatch.setattr(newspaper, "utcnow", lambda: NOW + dt.timedelta(days=2))
    fill(100, NOW + dt.timedelta(days=2, hours=-1))
    newspaper.run()
    assert len(desk["calls"]) == 1


def test_an_ordinary_day_is_read_in_full():
    text = papers([("news/x", f"{i} " + "a" * 140) for i in range(1500)])
    assert len(text.split("\n")) == 1501


def test_amended_insider_filings_and_the_edgar_browser_are_left_out():
    text = papers([("sec/4", "Insider one"), ("sec/4/A", "Insider two"), ("sec/browse-edgar", "Edgar page"), ("news/x", "A story")])
    assert "Insider" not in text and "Edgar" not in text and "A story" in text


def test_a_news_story_that_begins_alike_is_the_same_story():
    start = "Regulator orders immediate recall of all batteries "
    text = papers([("news/x", start + "made in Ulsan"), ("news/x", start + "made in Debrecen")])
    assert "Ulsan" in text and "Debrecen" not in text


def test_a_few_words_more_than_the_headline_are_not_printed():
    text = papers([("notices/AU", "Trading halt of XYZ", "Trading halt of XYZ today")])
    assert "::" not in text


def test_thinning_leaves_no_feed_out():
    text = papers([("news/x", f"{i} " + "a" * 100) for i in range(200)] + [("news/y", "The only one")], room=1000)
    assert "The only one" in text


def test_a_paper_named_twice_stands_once_and_the_side_is_right(desk):
    desk["finds"] = [find(papers=[2, 2])]
    newspaper.run()
    brief = missions()[0][2]
    assert brief.count("https://p.example/2") == 1 and "should lose" in brief


def test_what_was_found_six_days_ago_is_still_named(desk):
    with db.session() as s:
        s.add(db.Mission(angle="Old AG: the bridge", kind="paper", brief="b", seeds=[], created_at=NOW - dt.timedelta(days=5, hours=12)))
    newspaper.run()
    assert "Old AG: the bridge" in desk["calls"][0][3]


def test_a_certain_event_keeps_its_chance(desk):
    desk["finds"] = [find(p=1.0)]
    newspaper.run()
    assert ledger.load("newspaper")[0]["p"] == 1.0


def test_an_event_already_in_the_file_is_not_written_again(desk):
    newspaper.run()
    with db.session() as s:
        db.kv_set(s, newspaper.KEY, json.dumps(state() | {"events": [dict(made="2027-01-12", event=find()["event"])]}))
    newspaper._keep()
    assert len(ledger.load("newspaper")) == 1


def test_yesterdays_tries_do_not_count_today(desk):
    with db.session() as s:
        db.kv_set(s, newspaper.KEY, json.dumps({"day": "2027-01-11", "tries": 3, "done": False}))
    assert newspaper.run() == 1


def test_it_never_reads_back_more_than_three_days(desk):
    fill(1, NOW - dt.timedelta(days=5), "ancient")
    with db.session() as s:
        db.kv_set(s, newspaper.KEY, json.dumps({"read_to": (NOW - dt.timedelta(days=10)).isoformat()}))
    newspaper.run()
    assert "ancient" not in desk["calls"][0][3]


def test_events_not_yet_written_outlive_the_next_days_reading(desk, monkeypatch):
    monkeypatch.setattr(ledger, "save", lambda *a: (_ for _ in ()).throw(OSError("full")))
    newspaper.run()
    later = NOW + dt.timedelta(days=1)
    monkeypatch.setattr(newspaper, "utcnow", lambda: later)
    fill(110, later - dt.timedelta(hours=1))
    desk["finds"] = [find(company="Mast AG", what="A crane fell on the pier of Nordenham and shut it", event="The pier stays shut")]
    desk["raise"] = RuntimeError("down")
    with pytest.raises(RuntimeError):
        newspaper.run()
    assert len(state()["events"]) == 1
    desk["raise"] = None
    newspaper.run()
    assert [e["event"] for e in state()["events"]] == [find()["event"], "The pier stays shut"]


def test_a_restart_in_the_middle_of_the_call_counts_as_a_try(desk):
    desk["raise"] = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        newspaper.run()
    assert state()["tries"] == 1


def test_only_an_answer_that_was_cut_off_is_asked_with_less_thinking(desk):
    desk["raise"] = RuntimeError("odd")
    for _ in range(2):
        with pytest.raises(RuntimeError):
            newspaper.run()
    assert [c[4]["effort"] for c in desk["calls"]] == ["high", "high"]


def test_six_at_most_each_cut_to_what_is_kept_and_none_empty(desk):
    names = "Alpha Bravo Charlie Delta Echo Foxtrot Golf".split()
    desk["finds"] = [find(company=n, what=" ".join(f"{n.lower()}{j}word" for j in range(40))) for n in names]
    assert newspaper.run() == 6 and len(missions()) == 6 and max(len(m[1]) for m in missions()) == 240


def test_a_find_without_facts_is_dropped(desk):
    desk["finds"] = [find(what="   ")]
    assert newspaper.run() == 0


@pytest.mark.parametrize("old,new,sent", [
    ("alpha bravo charlie delta echoes", "alpha bravo charlie hotel india", 0),      # three of five words: the same story
    ("alpha bravo charlie delta echoes", "alpha bravo hotel india", 1),              # two words are not enough
    ("alpha bravo", "alpha bravo", 1),                                               # nor are all of only two
])
def test_when_is_a_story_old(desk, old, new, sent):
    with db.session() as s:
        s.add(db.Mission(angle=old, kind="paper", brief="b", seeds=[], created_at=NOW))
    company, rest = new.split(" ", 1)
    desk["finds"] = [find(company=company, what=rest)]
    assert newspaper.run() == sent


def test_the_same_story_twice_in_one_answer_is_sent_once(desk):
    desk["finds"] = [find(), find()]
    assert newspaper.run() == 1


def test_the_strongest_find_is_queued_last_and_eight_seeds_at_most(desk):
    desk["finds"] = [find(company="First AG", papers=list(range(1, 12))), find(company="Second AG", what="A crane fell on the pier of Nordenham and shut it")]
    newspaper.run()
    assert [m[1].split(":")[0] for m in missions()] == ["Second AG", "First AG"] and len(missions()[1][3]) == 8


def test_a_paper_without_address_is_seeded_by_its_headline(desk):
    with db.session() as s:
        item(s, "news/x", "The glue plant has no address", url="")
    desk["finds"] = [find(papers=[121])]
    newspaper.run()
    assert missions()[0][3] == ["The glue plant has no address"]


def test_after_a_day_is_done_new_papers_wait_for_tomorrow(desk, monkeypatch):
    newspaper.run()
    monkeypatch.setattr(newspaper, "utcnow", lambda: NOW + dt.timedelta(hours=2))
    fill(110, NOW + dt.timedelta(hours=1))
    newspaper.run()
    assert len(desk["calls"]) == 1


def test_the_next_reading_begins_where_the_last_one_ended(desk, monkeypatch):
    newspaper.run()
    age_missions()
    later = NOW + dt.timedelta(days=1, hours=3)
    monkeypatch.setattr(newspaper, "utcnow", lambda: later)
    fill(1, NOW + dt.timedelta(hours=1), "afternoon")
    fill(110, later - dt.timedelta(hours=1))
    newspaper.run()
    assert "afternoon" in desk["calls"][-1][3]


# ---------- the first answer of a search ----------

def searched(monkeypatch, feeds, entries, broken=()):
    """feeds: names; entries: what every feed brings, (id, hours old or None). Returns id -> was it set aside."""
    import types
    from email.utils import format_datetime

    from tradebot import collectors, sources

    def get(url, *a, **k):
        if url.rsplit("/", 1)[1] in broken:
            return types.SimpleNamespace(status_code=400, content=b"bad", headers={})
        body = "".join(f"<item><guid>{url}-{i}</guid><title>{i}</title><link>{url}/{i}</link>"
                       + (f"<pubDate>{format_datetime(db.utcnow().replace(tzinfo=dt.UTC) - dt.timedelta(hours=h))}</pubDate>" if h is not None else "") + "</item>" for i, h in entries)
        return types.SimpleNamespace(status_code=200, content=f'<rss version="2.0"><channel><title>t</title>{body}</channel></rss>'.encode(), headers={})
    monkeypatch.setattr(sources, "safe_get", get)
    collectors.rss([{"name": n, "url": f"https://one.example/{n.replace('/', '-')}"} for n in feeds])
    with db.session() as s:
        return {x.title: bool(x.triaged) for x in s.scalars(db.select(db.Item))}


def test_the_first_answer_of_a_search_keeps_only_the_last_twelve_hours_unread(monkeypatch):
    db.init_db("sqlite://")
    got = searched(monkeypatch, ["news/a"], [("fresh", 11), ("older", 12.5), ("undated", None)])
    assert got == {"fresh": False, "older": True, "undated": False}
    got = searched(monkeypatch, ["news/a"], [("late", 20)])
    assert got["late"] is False                                  # the search is known now


def test_a_feed_that_is_no_search_has_all_of_its_first_answer_read(monkeypatch):
    db.init_db("sqlite://")
    assert searched(monkeypatch, ["rss/a"], [("older", 20)]) == {"older": False}


def test_a_search_stays_known_when_it_fails_once(monkeypatch):
    db.init_db("sqlite://")
    searched(monkeypatch, ["news/a"], [("one", 1)])
    searched(monkeypatch, ["news/a", "news/b"], [("two", 1)], broken=("news-a",))
    assert searched(monkeypatch, ["news/a"], [("three", 20)])["three"] is False


def test_only_three_failures_in_a_row_silence_an_address(monkeypatch):
    db.init_db("sqlite://")
    names = [f"news/{i}" for i in range(7)]
    got = searched(monkeypatch, names, [("x", 1)], broken=("news-0", "news-2", "news-4"))
    with db.session() as s:
        assert s.scalar(db.select(db.Item).where(db.Item.source == "news/6")) is not None and got


# ---------- Japan's list ----------

def japan(monkeypatch, items, days=1):
    import types

    from tradebot import notices
    asked = []

    def get(url, **k):
        asked.append((url, k.get("limit")))
        return types.SimpleNamespace(json=lambda: {"items": items})
    monkeypatch.setattr(notices.pulse, "_get", get)
    return notices._japan(days), asked


LINE = {"pubdate": "2026-12-28 15:00:00", "company_name": "Zuiko", "company_code": "62790", "title": "Forecast", "document_url": "https://a.example/a.pdf"}


def test_every_day_asked_for_is_fetched_and_whole(monkeypatch):
    rows, asked = japan(monkeypatch, [LINE], days=2)
    assert len({u for u, _ in asked}) == len(asked) == 2 and all(n >= 1500 for _, n in asked)
    assert rows[0][0] == "2026-12-28 15:00"


def test_one_bad_line_does_not_silence_japan(monkeypatch):
    rows, _ = japan(monkeypatch, [None, "text", {"pubdate": "x"}, LINE])
    assert len(rows) == 1


def test_a_list_of_which_no_line_can_be_read_is_a_fault(monkeypatch):
    with pytest.raises(LookupError):
        japan(monkeypatch, [{"pubdate": "x"}])


# ---------- the one missing fact ----------
from test_cards import ASK, FULL, Reader, desk as card_desk, get, ready, said  # noqa: E402,F401
from tradebot import brain, cards, explore  # noqa: E402

NO = dict(trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%")


@pytest.fixture
def one(card_desk, monkeypatch):
    """A card read by a first reader who says no and asks; `by` changes his answer."""
    def go(missing_fact=ASK, chance_it_turns=.5, **no):
        monkeypatch.setattr(brain, "claude", lambda: Reader(card_desk, reader_card_a=NO | dict(missing_fact=missing_fact, chance_it_turns=chance_it_turns)))
        monkeypatch.setattr(cards, "claude", brain.claude, raising=False)
        i = ready()
        cards.read()
        return i
    return go


def mission(i, **set_):
    with db.session() as s:
        m = s.get(db.Mission, get(i).lookup_id)
        for k, v in set_.items():
            setattr(m, k, v)
        s.flush()
        return m.status


def test_one_card_asks_one_question_only(one):
    i = one()
    said(i, answer="No second supplier: note 14, 28 February 2026, https://cartonco.example/ar.pdf", looked_in="annual report")
    cards.advance()
    cards.read()
    assert get(i).status == "read"


@pytest.mark.parametrize("fact,chance", [("Who else supplies Lemgo", .2)])
def test_the_shortest_question_with_the_least_chance_is_still_asked(one, fact, chance):
    fact = fact.ljust(25, "?")
    assert get(one(fact, chance)).boxes.get("asked") == fact


def test_a_long_question_is_cut(one):
    assert len(get(one(ASK + " and more" * 100)).boxes["asked"]) == 600


def test_nobody_is_sent_when_there_is_no_money_for_an_answer(one, monkeypatch):
    monkeypatch.setattr(explore, "may_answer", lambda: False)
    assert "asked" not in get(one()).boxes


def test_a_card_read_by_hand_meanwhile_sends_nobody(one):
    i = one(missing_fact="none")
    cards._send(get(i), None, ASK)
    assert get(i).status == "read" and "asked" not in get(i).boxes


def test_a_scout_at_work_is_waited_for_three_hours(one):
    i = one()
    mission(i, status="running", created_at=db.utcnow() - dt.timedelta(hours=2))
    cards.advance()
    assert get(i).status == "looking"


def test_a_scout_who_never_left_is_called_back(one):
    i = one()
    mission(i, created_at=db.utcnow() - dt.timedelta(hours=4))
    lookup = get(i).lookup_id
    cards.advance()
    with db.session() as s:
        assert s.get(db.Mission, lookup).status == "expired"


def test_a_long_answer_is_cut(one):
    i = one()
    said(i, answer="Note 14 names 2 suppliers. " * 100)
    cards.advance()
    assert len(get(i).boxes["answer"]) == 900


# ---------- a share that trades without its dividend ----------
from test_account_audit import exday, world  # noqa: E402,F401
from test_pipeline import _thesis  # noqa: E402
from tradebot import execution, market, simbroker  # noqa: E402


def test_a_hedge_has_no_stop_to_lower(exday):
    exday.hold()
    with db.session() as s:
        s.scalars(db.select(db.Proposal)).one().role = "hedge"
    exday.off["XYZ"] = [(exday.today, 5.0)]
    simbroker.SimBroker().adjust_dividends()
    assert not exday.logged()


def test_no_dividend_is_taken_off_while_the_price_may_hide_a_split(exday, monkeypatch):
    was = exday.hold()
    exday.off["XYZ"] = [(exday.today, 5.0)]
    monkeypatch.setattr(simbroker, "_unsure", {"XYZ"})
    simbroker.SimBroker().adjust_dividends()
    assert _stop() == was.stop_price


def test_nothing_is_done_while_the_market_is_shut(exday, monkeypatch):
    was = exday.hold()
    exday.off["XYZ"] = [(exday.today, 5.0)]
    monkeypatch.setattr(simbroker, "tradable_now", lambda s: False)
    simbroker.SimBroker().adjust_dividends()
    assert _stop() == was.stop_price and "XYZ" in simbroker._unsure


def test_a_fill_that_was_booked_late_still_gets_the_dividend(exday):
    was = exday.hold()
    with db.session() as s:
        s.scalars(db.select(db.Proposal)).one().filled_at = db.utcnow()
    exday.off["XYZ"] = [(exday.today, 5.0)]
    simbroker.SimBroker().adjust_dividends()
    assert _stop() == pytest.approx(was.stop_price - 5)


def test_the_list_is_asked_again_on_the_next_day_even_after_noon(exday, monkeypatch):
    exday.hold()
    asked = []
    monkeypatch.setattr(market, "dividends", lambda s: asked.append(s) or [])
    exday.clock = dt.time(14)
    simbroker.SimBroker().adjust_dividends()
    exday.today += dt.timedelta(days=1)
    simbroker.SimBroker().adjust_dividends()
    assert len(asked) == 2


def test_before_noon_the_list_is_asked_every_quarter_of_an_hour(exday, monkeypatch):
    exday.hold()
    asked = []
    monkeypatch.setattr(market, "dividends", lambda s: asked.append(s) or [])
    for exday.clock in (dt.time(10, 0), dt.time(10, 14), dt.time(10, 15)):
        simbroker.SimBroker().adjust_dividends()
    assert len(asked) == 2


def _stop():
    with db.session() as s:
        return s.scalars(db.select(db.Proposal)).one().stop_price


# ---------- orders and exits ----------

def test_without_a_stop_or_best_price_the_entry_less_the_dividend_stands_in(exday, monkeypatch):
    exday.hold()
    with db.session() as s:
        p = s.scalars(db.select(db.Proposal)).one()
        p.stop_price = p.peak_price = None
        db.kv_set(s, "sim_ex_days", json.dumps({str(p.id): {"paid": .1, "day": exday.today.isoformat(), "until": exday.today.isoformat(), "stop": None, "peak": 1.0}}))
        entry = p.fill_price * .9
    seen = []
    monkeypatch.setattr(simbroker.SimBroker, "adjust_dividends", lambda self: None)
    monkeypatch.setattr(execution, "exit_decision", lambda side, e, stop, tp, peak, *a, **k: seen.append((e, stop, peak)) or (None, None, peak))
    execution.manage_exits()
    assert seen[0] == pytest.approx((entry, entry * .97, entry))


def test_a_dividend_of_next_week_is_not_taken_off_yet(exday):
    was = exday.hold()
    exday.off["XYZ"] = [(exday.today + dt.timedelta(days=7), 5.0)]
    simbroker.SimBroker().adjust_dividends()
    assert _stop() == was.stop_price


def test_three_open_market_days_make_an_order_stale(monkeypatch):
    from tradebot import market
    seen = []
    monkeypatch.setattr(market, "sessions_later", lambda day, n, **k: seen.append(n) or day)
    execution._stale("XYZ", db.utcnow() - dt.timedelta(days=6))
    assert seen == [3]
