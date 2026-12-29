"""The strict half: from a find to two complete answers, and nothing lost on the way."""
import datetime as dt

import pytest
from sqlalchemy import func, select

from tradebot import brain, budget, cards, db, evaluate, explore, ledger, readers, recorder

DAY = lambda n: (db.utcnow().date() + dt.timedelta(days=n)).isoformat()
FULL = lambda **k: dict(what="A glue plant that makes 30% of Europe's cartons' glue burned down in Lemgo", source="https://fire.example/lemgo", seen=DAY(-1),
                        link="PAPER: CartonCo buys its glue there and has two weeks of stock, https://cartonco.example/ar.pdf p. 12", size="22% of its sales, https://cartonco.example/ar.pdf p. 41",
                        against="It may have a second supplier in Italy", settles=f"{DAY(20)} trading update") | k
BIG = dict(ticker="X", price_usd=50, dv=1e8, swing=3.0)


@pytest.fixture
def desk(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/c.db")
    log = {"rejects": [], "calls": [], "prices": {}}
    monkeypatch.setattr(readers, "quote", lambda tk: None if tk == "TINY" else log["prices"].get(tk, ([], dict(BIG, ticker=tk))))
    monkeypatch.setattr(cards, "packet", lambda c: (f"CASE C{c.id} {c.ticker} {c.boxes['what']}", dict(BIG, ticker=c.ticker, full_sessions=1, move=0.4)))
    monkeypatch.setattr(readers, "_backdrop", lambda: "flat")
    monkeypatch.setattr(cards, "_dead", lambda text: False)
    monkeypatch.setattr(cards, "_by_now", lambda most: most)
    monkeypatch.setattr("tradebot.simbroker.next_start", lambda s, now=None: None)          # or what is asked would hang on the hour at which the tests run
    monkeypatch.setattr(cards.budget, "left", lambda g=None: 5.0)
    monkeypatch.setattr(ledger, "reject", lambda tk, d, stage, why, idea, **k: log["rejects"].append((tk, d, stage, why, k)))
    monkeypatch.setattr(recorder, "on_thesis", lambda tid: None)
    return log


def answer(form, cid, **k):
    case = form.model_fields["cases"].annotation.__args__[0]
    base = {q["key"]: f"answer to {q['key']} with 12%" for q in cards.questions()} | dict(
        id=cid, theme="glue", driver="glue plant burned down", already_priced="no", should_happen="CartonCo cuts its delivery forecast by a tenth or more", by_date=DAY(20), p_happens=.6,
        falsifier="CartonCo says it has a second supplier", reason_fails_if="CartonCo says it has a second supplier", direction="short", count_says="for", this_time="", p_beat_5d=.62, exp_move_5d_pct=6, conviction=3, horizon_sessions=8, stop_kind="none", stop_fact="", missing_fact="none", chance_it_turns=0, trade=True, why="w")
    return case(**(base | {'pushes': (base | k)['direction']} | k))


class Reader:
    """Answers per purpose; what is not given is a complete yes."""
    def __init__(self, log, **by):
        self.log, self.by = log, by

    def parse(self, purpose, model, system, user, schema, **k):
        self.log["calls"].append((purpose, user))
        ids = [x.split()[0] for x in user.split("CASE ")[1:]]
        return schema(cases=[answer(schema, i, **self.by.get(purpose, {})) for i in ids])


def ready(**k):
    i = cards.add("CART.DE", "short", FULL(**k), "free", 5)
    cards.advance()
    return i


def get(i):
    with db.session() as s:
        return s.get(db.Card, i)


def test_every_box_and_question_has_what_it_needs():
    assert all(b["must"] in ("url", "date", "number", "sourced", "tie", "text") and b["ask"] for b in cards.boxes()) and len({b["key"] for b in cards.boxes()}) == len(cards.boxes())
    assert all(q["key"].isidentifier() and q["ask"] and q["because"] for q in cards.questions())
    order = list(cards.read_form(form="short").model_fields["cases"].annotation.__args__[0].model_fields)
    tested = list(readers.Read.model_fields)
    assert order == [*tested, "pushes", "stop_kind", "stop_fact", "missing_fact", "chance_it_turns"] and order.index("should_happen") > order.index("trade")      # what is asked after the verdict cannot change it
    order = list(cards.read_form(form="counted").model_fields["cases"].annotation.__args__[0].model_fields)
    asked = [q["key"] for q in cards.questions()]
    assert order[1:1 + len(asked)] == asked and order.index("trade") > order.index("stop_fact") > order.index(asked[-1])      # answers first, verdict last
    import anthropic
    for form in (cards.read_form(), cards.find_form(), cards.lookup_form(["ticker", "size"]), explore.dossier_form(), brain.ThesisOut, brain.Rest, evaluate.Shortlist):
        anthropic.transform_schema(form.model_json_schema())


@pytest.mark.parametrize("key,text,ok", [
    ("source", "a newspaper", False), ("source", "https://x.example/a", True), ("seen", "last week", False), ("seen", DAY(-2), True), ("seen", DAY(3), False), ("seen", "2026-13-40", False),
    ("size", "about 20% of sales", False), ("size", "20% of sales, https://x.example/ar", True), ("size", "https://x.example/2025/ar", False), ("size", "size not found", False),
    ("size", "NOT FOUND, looked in: the annual report", True), ("settles", "none known", True), ("settles", DAY(-3), False), ("settles", f"{DAY(9)} ruling", True),
    ("link", "n/a", False), ("link", "not found", False), ("link", "It buys its glue there", False), ("link", "ASSUMED: it buys its glue there; its yearly report would show it", False),
    ("link", "PAPER: it buys its glue there", False), ("link", "PAPER: it buys its glue there, https://x.example/ar", True), ("link", "Own event: its own plant burned", True), ("link", "**OWN EVENT**: its plant", True)])
def test_a_box_is_filled_only_by_what_it_is_for(key, text, ok):
    assert cards.filled(next(b for b in cards.boxes() if b["key"] == key), text) is ok


def test_a_complete_find_is_ready_at_once_and_a_gap_is_sent_back(desk):
    assert get(ready()).status == "ready"
    i = cards.add("GLUE.MI", "long", FULL(what="Italian rival gains orders after the fire", size="not found", link=""), "link", 3)
    cards.advance()
    c = get(i)
    with db.session() as s:
        m = s.get(db.Mission, c.lookup_id)
        assert c.status == "looking" and m.kind == "lookup" and m.seeds == ["link", "size"] and "money at stake" in m.brief
        m.status, m.dossier = "done", {"boxes": {"link": "PAPER: sells the same glue to the same mills, https://glue.example/ar", "size": "not found", "looked_in": "annual report 2025, exchange notices"}}
    cards.advance()
    c = get(i)
    assert c.status == "ready" and c.boxes["link"].startswith("PAPER: sells") and c.boxes["size"] == "NOT FOUND, looked in: annual report 2025, exchange notices"      # goes on all the same


def test_a_find_without_a_company_is_not_thrown_away(desk):
    i = cards.add("", "unclear", FULL(what="Nobody can buy reading glasses in Porto since Monday"), "free", 5)
    cards.advance()
    with db.session() as s:
        m = s.get(db.Mission, get(i).lookup_id)
        assert m.seeds == ["ticker"] and "ticker" in cards.lookup_form(m.seeds).model_fields
        m.status, m.dossier = "done", {"boxes": {"ticker": "EL.PA", "looked_in": "importer list"}}
    cards.advance()
    assert get(i).ticker == "EL.PA" and get(i).status == "ready"
    j = cards.add("none", "unclear", FULL(what="The bells of a village in Styria ring thirteen"), "free", 5)
    cards.advance()
    with db.session() as s:
        first = get(j).lookup_id
        s.get(db.Mission, first).status, s.get(db.Mission, first).finished_at = "failed", db.utcnow()
        assert cards._today(s, "card_lookups") == 2
    cards.advance()
    assert get(j).status == "looking" and get(j).lookup_id == first               # not at once: what broke it is still there
    with db.session() as s:
        s.get(db.Mission, first).finished_at -= dt.timedelta(hours=2)
    cards.advance()
    cards.advance()
    assert get(j).status == "looking" and get(j).lookup_id != first               # a look-up that failed is no answer: once more, and it does not count
    with db.session() as s:
        assert cards._today(s, "card_lookups") == 2
    with db.session() as s:
        m = s.get(db.Mission, get(j).lookup_id)
        m.status, m.dossier = "done", {"boxes": {"ticker": "none", "looked_in": "the registry"}}
    cards.advance()
    assert get(j).status == "out" and get(j).result == "nothing listed is touched by it"         # on file, with the reason


def test_a_look_up_nobody_gets_to_does_not_hold_the_card_for_ever(desk):
    i = cards.add("GLUE.MI", "long", FULL(size=""), "event")
    cards.advance()
    with db.session() as s:
        s.get(db.Mission, get(i).lookup_id).created_at -= dt.timedelta(hours=9)
    cards.advance()
    assert get(i).status == "ready" and get(i).boxes["size"] == "NOT FOUND, nobody got to look"
    with db.session() as s:
        s.get(db.Card, i).created_at -= dt.timedelta(hours=49)
    cards.advance()
    assert get(i).status == "unread" and desk["rejects"][0][:4] == ("GLUE.MI", "long", "unread", "not read: no room")         # followed on paper, but nobody has refused it


def test_more_finds_than_room_are_compared_side_by_side(desk, monkeypatch):
    ids = [cards.add(f"AB{c}", "long", FULL(what=f"{w} is closed since Monday"), "free", 4) for c, w in zip("CDEFG", ("Bridge", "Harbour", "Refinery", "Airport", "Smelter"))]
    cards.advance()
    asked = []

    class Chooser(Reader):
        def parse(self, purpose, model, system, user, schema, **k):
            if purpose == "reader_choice":
                asked.append(user)
                return schema(order=[ids[2], 999, ids[2], ids[0]])
            return super().parse(purpose, model, system, user, schema, **k)
    monkeypatch.setattr(cards, "claude", lambda: Chooser(desk))
    monkeypatch.setattr(cards, "_room", lambda c: 3)
    cards.read()
    assert [i for i in ids if get(i).status == "traded"] == [ids[0], ids[2], ids[4]] and "Smelter is closed" in asked[0]        # the two it named, then the newest
    monkeypatch.setattr(cards, "_room", lambda c: 2)
    cards.read()
    assert len(asked) == 1 and get(ids[1]).status == get(ids[3]).status == "traded"                         # there was room for all that were left

    class Down(Reader):
        def parse(self, purpose, *a, **k):
            raise RuntimeError("down")
    monkeypatch.setattr(cards, "claude", lambda: Down(desk))
    assert [x.id for x in cards._choose([get(i) for i in ids], 2)] == ids[::-1]


def test_a_find_without_a_company_waits_for_the_next_days_look_ups(desk, monkeypatch):
    monkeypatch.setattr(cards, "_cfg", lambda f=cards._cfg: f() | {"max_lookups_per_day": 0})
    i, j = cards.add("", "unclear", FULL(), "free"), cards.add("CART.DE", "short", FULL(what="Workers strike at both Polish mills", size=""), "free")
    cards.advance()
    assert get(i).status == get(j).status == "new"
    with db.session() as s:
        for k in (i, j):
            s.get(db.Card, k).created_at -= dt.timedelta(hours=25)
    cards.advance()
    assert get(i).status == "new" and get(j).status == "ready" and get(j).boxes["size"].startswith("NOT FOUND")
    with db.session() as s:
        s.get(db.Card, i).created_at -= dt.timedelta(hours=25)
    cards.advance()
    assert get(i).status == "unread" and "nobody got to look" in get(i).result


def test_no_price_is_tried_again_and_too_small_is_said(desk, monkeypatch):
    monkeypatch.setattr(cards, "_dead", lambda text: (_ for _ in ()).throw(AssertionError("no page is asked for every three minutes")))
    i, j = cards.add("TINY", "short", FULL(), "free"), cards.add("CART.DE", "short", FULL(), "free")
    monkeypatch.setattr(readers, "quote", lambda tk: None if tk == "TINY" else (_ for _ in ()).throw(OSError("down")))
    cards.advance()
    assert get(i).status == "out" and "too small" in get(i).result and get(j).status == "new"


def test_an_address_that_does_not_exist_is_an_empty_box(desk, monkeypatch):
    monkeypatch.setattr(cards, "_dead", lambda text: "cartonco.example" in text)
    i = cards.add("CART.DE", "short", FULL(), "free")
    cards.advance()
    with db.session() as s:
        assert s.get(db.Mission, get(i).lookup_id).seeds == ["link", "size"] and "https://cartonco.example/ar.pdf" in s.get(db.Mission, get(i).lookup_id).brief


@pytest.mark.parametrize("answer,dead", [(404, True), (410, True), (200, False), (403, False), (OSError("no route"), False)])
def test_only_a_page_that_is_gone_counts_as_invented(monkeypatch, answer, dead):
    from tradebot import sources

    def get_(url, *a, **k):
        if isinstance(answer, Exception):
            raise answer
        return type("R", (), {"status_code": answer})()
    monkeypatch.setattr(sources, "safe_get", get_)
    assert cards._dead("22% of sales, https://x.example/ar.pdf p. 4") is dead and not cards._dead("no address")


@pytest.mark.parametrize("text,is_one", [("Probably priced in after the 8-K", False), ("Down with the S&P 500 in the last 7 days", False), ("Read the exhibit of the 10-Q first", False),
    ("Q3 was weak", False), ("up 14% since 22 December", True), ("worth $3 million", True), ("known since 4 November", True), ("one anonymous post of December 22", True), ("known since 2026-12-04", True), ("priced in for 2026", False), ("2 weeks of stock", True)])
def test_a_fact_is_an_amount_or_a_date(text, is_one):
    assert cards.a_fact(text) is is_one


@pytest.mark.parametrize("said,symbol", [("RYA.IR (Ryanair Holdings)", "RYA.IR"), ("NASDAQ: AAPL", "AAPL"), ("ASX:CSL", "CSL.AX"), ("KRX: 005930", "005930.KS"), ("BRK.B", "BRK-B"), ("700.HK", "0700.HK"), ("BP.L", "BP.L"),
    ("$lw", "LW"), ("NOT FOUND", ""), ("none (private company)", ""), ("No listed company", ""), ("XYZX:ABC", ""), ("N/A", ""), ("005930.KS", "005930.KS"), ("EssilorLuxottica (EL.PA)", "EL.PA"), ("EL.PA - EssilorLuxottica", "EL.PA"), ("Air (AIR.PA)", "AIR.PA"), ("Gold (GC=F)", ""),
    ("TSE: 7203", "7203.T"), ("TSE: RY", "RY.TO"), ("OTCMKTS: TCEHY", "TCEHY"), ("Lamb Weston (NYSE: LW)", "LW"), ("Lamb Weston (LW)", "LW"), ("CSL (ASX)", "CSL.AX"), ("LW (NYSE)", "LW"), ("Shell (UK)", ""),
    ("Apple", ""), ("gold", ""), ("BA LN", ""), ("ASML Holding", ""), ("NA.TO", "NA.TO"), ("AAPL, MSFT", "AAPL"), ("Kering S.A.", ""), ("00700.HK", "0700.HK"), ("Toyota Motor 7203.T", "7203.T"), ("", ""), ("005930", "")])
def test_the_symbol_in_what_a_model_wrote(said, symbol):
    assert cards._symbol(said) == symbol


def test_dates_and_addresses_in_answers():
    d = dt.date(2026, 12, 24)
    assert all(cards.date_in(t) == d for t in ("2026-12-24", "24 December 2026", "Dec. 24, 2026", "on the 24th December 2026")) and cards.date_in("NOT FOUND, looked in: report of 2025-03-14") is None
    assert cards.address("see <https://en.wikipedia.org/wiki/Hermes_(company)>.") == "https://en.wikipedia.org/wiki/Hermes_(company)" and cards.address("(https://x.example/a).") == "https://x.example/a"
    seen = next(b for b in cards.boxes() if b["key"] == "seen")
    assert cards.filled(seen, DAY(1)) and not cards.filled(seen, DAY(2))               # it is tomorrow in Sydney first


def test_a_symbol_nobody_knows_is_looked_up_once(desk, monkeypatch):
    from tradebot import market
    asked = []

    def quote(tk):
        asked.append(tk)
        raise market.Unknown(tk)
    monkeypatch.setattr(readers, "quote", quote)
    i = cards.add("CARTX", "short", FULL(), "free")
    cards.advance()
    cards.advance()
    with db.session() as s:
        m = s.get(db.Mission, get(i).lookup_id)
        assert m.seeds == ["ticker"] and "CARTX was named" in m.brief and asked == ["CARTX"]
        m.status, m.dossier = "done", {"boxes": {"ticker": "CARTY", "looked_in": "exchange"}}
    cards.advance()
    assert get(i).status == "out" and get(i).result == "there is no such symbol: CARTY" and len(asked) == 2


def looked(i, **got):
    with db.session() as s:
        m = s.get(db.Mission, get(i).lookup_id)
        m.status, m.finished_at, m.dossier = "done", db.utcnow(), {"boxes": {"looked_in": "the registry"} | got}
    cards.advance()


def test_a_company_without_a_readable_symbol_is_asked_for_again(desk):
    i = cards.add("Fielmann of Hamburg", "short", FULL(what="Nobody can buy reading glasses in Porto since Monday"), "free")
    cards.advance()
    with db.session() as s:
        assert "its finder named Fielmann of Hamburg" in s.get(db.Mission, get(i).lookup_id).brief
    looked(i, ticker="Fielmann Group")
    cards.advance()
    with db.session() as s:
        assert get(i).status == "looking" and "named Fielmann Group" in s.get(db.Mission, get(i).lookup_id).brief
    looked(i, ticker="Fielmann, I think")
    assert get(i).status == "unread" and "Fielmann, I think" in get(i).result             # not "nothing listed is touched by it"


ON, OFF = "Ryanair cancels 92 flights at Dublin on Friday because its pilots go on strike", "Ryanair pilots call off Friday's strike at Dublin and all 92 flights go ahead"


def test_the_strike_that_is_called_off_is_another_story(desk):
    i = cards.add("RYA.IR", "short", FULL(what=ON), "event")
    assert cards.add("RYA.IR", "long", FULL(what=OFF), "free") == i and "call off" in get(i).boxes["also"][0] and get(i).boxes["also"][0].endswith("(lean: long)")
    assert cards.add("RYA.IR", "unclear", FULL(what=ON), "free") == i and len(get(i).boxes["also"]) == 1                # told twice in the same words
    with db.session() as s:
        s.get(db.Card, i).status = "read"
    j = cards.add("RYA.IR", "long", FULL(what=OFF + " again"), "free")
    assert j and j != i
    with db.session() as s:
        assert [d.payload["same"] for d in s.scalars(db.select(db.Decision).where(db.Decision.kind == "card_joined"))] == [False, True]


def test_something_new_in_a_story_that_was_read_is_a_new_card(desk):
    i = cards.add("RYA.IR", "short", FULL(what=ON, seen=DAY(-3)), "event")
    with db.session() as s:
        s.get(db.Card, i).status, s.get(db.Card, i).created_at = "read", db.utcnow() - dt.timedelta(days=2)
    assert cards.add("RYA.IR", "short", FULL(what=ON, seen=DAY(-3)), "free") is None and cards.add("RYA.IR", "short", FULL(what=ON, seen=DAY(0)), "sonnet") is None        # an article's date
    assert cards.add("RYA.IR", "short", FULL(what=ON + " and Saturday", seen=DAY(0)), "free")


def test_every_story_told_on_an_open_card_is_kept(desk):
    i = cards.add("CART.DE", "short", FULL(), "free")
    for w in ("Bridge", "Harbour", "Refinery", "Airport", "Quarry"):
        assert cards.add("CART.DE", "short", FULL(what=f"{w} number seven is closed since Monday evening"), "event") == i
    j = cards.add("", "unclear", FULL(what="Every printer in Bavaria runs out of ink"), "free")
    assert cards.add("", "unclear", FULL(what="Every printer in Bavaria runs out of ink, says a dealer from Fulda"), "free") == j
    cards.advance()
    looked(j, ticker="CART.DE")
    also = " ".join(get(i).boxes["also"])
    assert get(j).status == "out" and all(w in also for w in ("Bridge", "Harbour", "Refinery", "Airport", "Quarry", "printer", "Fulda"))


def test_a_story_without_a_stock_that_was_read_for_one_is_not_read_again(desk):
    i = cards.add("CART.DE", "short", FULL(), "free")
    with db.session() as s:
        s.get(db.Card, i).status = "read"
    assert cards.add("", "unclear", FULL(), "event") is None
    j = cards.add("", "unclear", FULL(what="Glue plant burned yesterday"), "event")
    cards.advance()
    looked(j, ticker="CART.DE")
    assert get(j).status == "out" and f"on card {i}" in get(j).result


def test_a_price_that_does_not_come_is_waited_for_from_when_the_stock_is_known(desk, monkeypatch):
    j = cards.add("", "unclear", FULL(what="Every printer in Bavaria runs out of ink"), "free")
    cards.advance()
    with db.session() as s:
        s.get(db.Card, j).created_at -= dt.timedelta(hours=30)
    monkeypatch.setattr(readers, "quote", lambda tk: 1 / 0)
    looked(j, ticker="INK.DE")
    assert get(j).status == "new" and get(j).ticker == "INK.DE"
    with db.session() as s:
        s.get(db.Mission, get(j).lookup_id).finished_at -= dt.timedelta(hours=25)
    cards.advance()
    assert get(j).status == "out" and "no price" in get(j).result


def test_what_is_passed_on_does_not_use_up_the_scouts_look_ups(desk):
    for k in range(10):
        cards.add("", "unclear", {"what": f"Passed on number {k}: {'abcdefghij'[k] * 6} {'klmnopqrst'[k] * 6}"}, "sonnet")
    i = cards.add("", "unclear", FULL(what="Every printer in Bavaria runs out of ink"), "free")
    cards.advance()
    with db.session() as s:
        assert (cards._today(s, "card_lookups_passed"), cards._today(s, "card_lookups")) == (8, 1) and s.get(db.Card, i).status == "looking"


def test_a_bare_headline_waits_for_a_look_up_and_never_reaches_the_readers(desk, monkeypatch):
    monkeypatch.setattr(cards, "_cfg", lambda c=cards._cfg(): c | {"max_lookups_passed_on": 0, "max_lookups_per_day": 0})
    monkeypatch.setattr(readers, "quote", lambda tk: 1 / 0)                     # nothing is fetched for a card that stays where it is
    bare = cards.add("CART.DE", "short", {"what": "Glue is short in Bavaria"}, "sonnet")
    half = cards.add("BOX.DE", "short", FULL(what="Every printer in Bremen runs out of ink", size=""), "free")
    cards.advance()
    assert (get(bare).status, get(half).status) == ("new", "new")               # both wait: the hour's look-ups are used up
    monkeypatch.setattr(readers, "quote", lambda tk: ([], dict(BIG, ticker=tk)))
    with db.session() as s:
        s.get(db.Card, half).created_at -= dt.timedelta(hours=9)
        s.get(db.Card, bare).created_at -= dt.timedelta(hours=25)
    cards.advance()
    assert get(half).status == "ready" and "nobody got to look" in get(half).boxes["size"]
    assert get(bare).status == "unread" and "without an amount" in get(bare).result


def test_the_hours_look_ups_go_to_finds_that_lack_little(desk, monkeypatch):
    share = {"n": 0}
    monkeypatch.setattr(cards, "_by_now", lambda most: share["n"])
    bare = cards.add("CART.DE", "short", {"what": "Glue is short in Bavaria"}, "free", 5)
    half = cards.add("BOX.DE", "short", FULL(what="Every printer in Bremen runs out of ink", size=""), "free", 2)
    cards.advance()
    assert (get(bare).status, get(half).status) == ("new", "new")
    share["n"] = 1
    cards.advance()
    assert (get(bare).status, get(half).status) == ("new", "looking")
    share["n"] = 2
    cards.advance()
    assert get(bare).status == "looking"


def test_a_find_that_touches_nothing_listed_is_last_in_line_for_a_look_up(desk, monkeypatch):
    share = {"n": 1}
    monkeypatch.setattr(cards, "_by_now", lambda most: share["n"])
    none = cards.add("none", "unclear", FULL(what="Glue is short in Bavaria", link="The plant is private; no listed company was found."), "free", 5)
    some = cards.add("", "unclear", FULL(what="Every printer in Bremen runs out of ink", link="Its maker, whoever that is, sells less."), "free", 2)
    cards.advance()
    assert (get(none).status, get(some).status) == ("new", "looking")
    share["n"] = 0
    with db.session() as s:
        s.get(db.Card, none).created_at -= dt.timedelta(hours=25)
    cards.advance()
    assert get(none).status == "out" and "nothing listed" in get(none).result


@pytest.mark.parametrize("link,hopeless", [
    ("not found", True), ("Vivo is Vitol-owned. No listed company is touched.", True), ("Private company; no listed company identified.", True), ("Cargo feeds the corridor; no listed importer or trucker identified.", True),
    ("Owner is Sinokor. Listed company: none identified.", True), ("Nestle is the direct victim. No supplier is named.", False), ("own event", False),
    ("Bank of Maharashtra (NSE/BSE listed) directly; the loss is its own.", False), ("KWS is the listed company most touched; peers' shares not found.", False), ("", False)])
def test_which_finds_say_themselves_that_nothing_listed_is_touched(link, hopeless):
    assert cards._nobody(db.Card(ticker="", via="free", boxes={"link": link})) is hopeless
    assert not cards._nobody(db.Card(ticker="ABC", via="free", boxes={"link": link}))


def test_an_old_story_without_a_day_ahead_is_not_read(desk, monkeypatch):
    old = lambda tk, what, days=40, via="free", **k: cards.add(tk, "short", FULL(what=what) | {"seen": DAY(-days)} | k, via)
    a = old("CART.DE", "Glue is short in Bavaria since the plant burned", settles="none known", size="")       # and no look-up is spent on it
    b = old("BOX.DE", "Every printer in Bremen runs out of ink", settles=f"{DAY(10)} the court decides")
    c = old("INK.DE", "Harbour cranes in Lagos stand still", settles=f"{DAY(90)} the yearly report")
    d = old("SHIP.DE", "Two ferries collide outside Rostock harbour", days=20, settles="none known")
    e = old("RAIL.DE", "Railway sleepers crack in Polish frost", via="diary", settles="none known")
    f = old("MILK.DE", "Dairies stop collecting milk around Kiel", settles="")
    cards.advance()
    assert [get(i).status for i in (a, b, c, d, e, f)] == ["unread", "ready", "unread", "ready", "ready", "looking"] and "no day ahead" in get(a).result
    assert sorted(r[0] for r in desk["rejects"]) == ["CART.DE", "INK.DE"]
    assert old("CART.DE", "Glue is short in Bavaria since the plant burned", settles="none known") is None       # told again: the same old story
    g = cards.add("CART.DE", "short", FULL(what="Glue is short in Bavaria since the plant burned") | {"seen": DAY(0)}, "free")       # dated anew: something has happened
    assert g and g != a


def test_what_was_read_by_hand_meanwhile_stays_read(desk, monkeypatch):
    def hand(i):
        with db.session() as s:
            assert cards.read_by_hand(s, i, "a rival already sells it")
    a = cards.add("CART.DE", "short", FULL(), "free")
    monkeypatch.setattr(readers, "quote", lambda tk: hand(a) or ([], dict(BIG, ticker=tk)))
    cards.advance()
    assert get(a).status == "read"
    monkeypatch.setattr(readers, "quote", lambda tk: ([], dict(BIG, ticker=tk)))
    b = cards.add("BOX.DE", "short", FULL(what="Every printer in Bremen runs out of ink"), "free")
    cards.advance()

    class Slow(Reader):
        def parse(self, purpose, *x, **k):
            if purpose.endswith("_b"):
                hand(b)
            return super().parse(purpose, *x, **k)
    monkeypatch.setattr(cards, "claude", lambda: Slow(desk))
    assert cards.read() == [] and get(b).status == "read" and "rival" in get(b).result and get(b).thesis_id is None


def test_look_ups_are_spread_over_the_day(monkeypatch):
    for hour, n in ((0, 13), (7, 30), (18, 58), (19, 60), (23, 60)):
        monkeypatch.setattr(cards, "utcnow", lambda hour=hour: dt.datetime(2027, 1, 4, hour, 30))
        assert cards._by_now(60) == n
    assert cards._by_now(0) == 0


def test_a_look_up_that_nobody_begins_is_taken_from_the_queue(desk):
    i = cards.add("CART.DE", "short", FULL(size=""), "free")
    cards.advance()
    with db.session() as s:
        s.get(db.Mission, get(i).lookup_id).created_at -= dt.timedelta(hours=9)
    cards.advance()
    with db.session() as s:
        assert s.get(db.Mission, get(i).lookup_id).status == "expired" and get(i).status == "ready"


def test_slow_pages_do_not_hold_up_the_readers(desk, monkeypatch):
    ids = [cards.add(t, "short", FULL(what=f"{t} is closed since Monday"), "free") for t in ("AAA", "BBB", "CCC")]
    clock = [0.0]
    monkeypatch.setattr(cards.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(cards, "_dead", lambda text: clock.__setitem__(0, clock[0] + 130) or False)
    cards.advance()
    assert sorted(get(i).status for i in ids) == ["new", "new", "ready"]
    cards.advance()
    assert [get(i).status for i in ids].count("ready") == 2


def test_the_second_half_is_not_read_when_the_first_cost_too_much(desk, monkeypatch):
    for t in ("AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH"):
        cards.add(t, "short", FULL(what=f"{t} is closed since Monday"), "free")
    cards.advance()

    class Dear(Reader):
        def parse(self, *a, **k):
            out = super().parse(*a, **k)
            if len(self.log["calls"]) == 5:              # the choice, three batches for the first reader, one for the second: no money for the other two
                monkeypatch.setattr(budget, "left", lambda g=None: 0.0)
            return out
    monkeypatch.setattr(cards, "_choose", lambda ready, room: ready)
    desk["calls"].append(("", ""))
    monkeypatch.setattr(cards, "claude", lambda: Dear(desk))
    made = cards.read()
    assert len(made) in (6, 8) and len(desk["calls"]) == 7 and sum(get(i).status == "ready" for i in range(1, 9)) == 8 - len(made)


def test_what_the_finder_wrote_stays_readable(desk):
    i = cards.add("CART.DE", "short", FULL(size="about 22% of its sales, annual report p. 41"), "free")
    cards.advance()
    with db.session() as s:
        m = s.get(db.Mission, get(i).lookup_id)
        m.status, m.dossier = "done", {"boxes": {"size": "not found", "looked_in": "report of 2025-03-14"}}
    cards.advance()
    assert get(i).boxes["size"].startswith("NOT FOUND, looked in: report") and "without a source that holds: about 22%" in get(i).boxes["size"]


def test_a_look_up_that_names_a_stock_with_an_open_card_joins_it(desk):
    i, j = cards.add("EL.PA", "long", FULL(what="A new lens factory opens in Porto"), "event"), cards.add("", "unclear", FULL(what="Nobody can buy reading glasses since Monday"), "free", 5)
    cards.advance()
    with db.session() as s:
        m = s.get(db.Mission, get(j).lookup_id)
        m.status, m.dossier = "done", {"boxes": {"ticker": "EL.PA", "looked_in": "importers"}}
    cards.advance()
    assert get(j).status == "out" and get(i).status == "ready" and "reading glasses" in get(i).boxes["also"][0] and get(i).surprise == 5


def test_a_form_filled_with_nothing_is_no_find(desk):
    assert [cards.add("BA", "long", FULL(what=w), "free") for w in ("", "not found", "NOT FOUND, looked in: news", "none", "n/a")] == [None] * 5


def test_other_news_of_the_same_company_is_a_new_card(desk):
    i = cards.add("BA", "short", FULL(what="Strike at a Wichita supplier halts the Boeing 737 line"), "event")
    with db.session() as s:
        s.get(db.Card, i).status = "read"
    assert cards.add("BA", "long", FULL(what="Boeing wins a 9 billion dollar tanker order, to be built in Wichita"), "free") not in (i, None)
    with db.session() as s:
        for c in s.scalars(db.select(db.Card)):
            c.status = "unread"
    assert cards.add("BA", "short", FULL(what="Strike at a Wichita supplier halts the Boeing 737 line"), "event")          # nobody had read that one


def test_a_case_that_spoils_the_answer_is_asked_alone_and_then_put_aside(desk, monkeypatch):
    ids = [cards.add(t, "short", FULL(what=f"{w} is closed since Monday"), "free") for t, w in (("AAA", "Bridge"), ("BAD", "Harbour"), ("CCC", "Refinery"))]
    cards.advance()

    class Picky(Reader):
        def parse(self, purpose, model, system, user, *a, **k):
            if " BAD " in user:
                raise ValueError("refused")
            return super().parse(purpose, model, system, user, *a, **k)
    monkeypatch.setattr(cards, "claude", lambda: Picky(desk))
    assert len(cards.read()) == 2 and get(ids[1]).status == "ready"
    ok = cards.add("DDD", "short", FULL(what="Airport is closed since Monday"), "free")
    cards.advance()
    assert len(cards.read()) == 1 and get(ok).status == "traded" and get(ids[1]).status == "unread" and desk["rejects"][-1][2:4] == ("unread", "not read: the readers failed on it twice")


def test_when_nobody_answers_no_card_is_blamed(desk, monkeypatch):
    ids = [cards.add(t, "short", FULL(what=f"{w} is closed since Monday"), "free") for t, w in (("AAA", "Bridge"), ("BBB", "Harbour"), ("CCC", "Refinery"))]
    cards.advance()
    calls = []

    class Down:
        def parse(self, purpose, *a, **k):
            calls.append(purpose)
            raise RuntimeError("down")
    monkeypatch.setattr(cards, "claude", lambda: Down())
    for _ in range(3):
        assert cards.read() == []
    assert [get(i).status for i in ids] == ["ready"] * 3 and len(calls) == 3 * 3               # the three together, then two alone; without a first reader there is none to ask


def test_answers_that_fail_do_not_use_up_the_tested_readers_money(desk, monkeypatch):
    for t, w in (("AAA", "Bridge"), ("BBB", "Harbour"), ("CCC", "Refinery")):
        cards.add(t, "short", FULL(what=f"{w} is closed since Monday"), "free")
    cards.advance()
    calls = []

    class CutOff:
        def parse(self, purpose, *a, **k):
            calls.append(purpose)
            monkeypatch.setattr(budget, "left", lambda g=None: 0.0)
            raise ValueError("cut off at 24,000 tokens")
    monkeypatch.setattr(cards, "claude", lambda: CutOff())
    assert cards.read() == [] and len(calls) == 1


def test_a_story_that_comes_in_while_the_card_is_read_gets_its_own(desk, monkeypatch):
    i = ready()

    class Late(Reader):
        def parse(self, *a, **k):
            cards.add("CART.DE", "short", FULL(what="Workers voted to strike from Monday at both Polish mills"), "event")
            return super().parse(*a, **k)
    monkeypatch.setattr(cards, "claude", lambda: Late(desk))
    cards.read()
    with db.session() as s:
        a, b = s.scalars(db.select(db.Card).order_by(db.Card.id)).all()
        assert a.id == i and a.status == "traded" and "also" not in a.boxes and b.status == "new" and "Polish mills" in b.boxes["what"] and b.boxes["source"] == "https://fire.example/lemgo"


def test_the_day_of_the_news_has_no_hour(tmp_path, monkeypatch):
    from tradebot import facts, market, simbroker
    db.init_db(f"sqlite:///{tmp_path}/p.db")
    now = dt.datetime(2026, 12, 23, 21, 50)
    days = [d for d in (dt.date(2026, 9, 1) + dt.timedelta(days=k) for k in range(114)) if d.weekday() < 5]
    b = [dict(t=dt.datetime(d.year, d.month, d.day, 14, 30), o=100, h=101, l=99, c=94.0 if d == days[-1] else 100.0, v=1e6) for d in days]
    assert days[-1] == dt.date(2026, 12, 23)
    for m in (cards, readers, facts, simbroker):
        monkeypatch.setattr(m, "utcnow", lambda: now)
    monkeypatch.setattr(simbroker, "market_open", lambda s: False)
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.0)
    monkeypatch.setattr(market, "bars", lambda *a, **k: b)
    monkeypatch.setattr(market, "name", lambda tk: "Carton Co")
    monkeypatch.setattr(readers, "tape", lambda *a: ["PRICES"])
    monkeypatch.setattr(cards, "_worth", lambda *a: [])
    monkeypatch.setattr(facts, "filings", lambda *a, **k: [])
    card = lambda day: db.Card(id=1, ticker="CART", lean="short", boxes=FULL(seen=day))
    text, info = cards.packet(card("2026-12-23"))
    assert "may have come after the close" in text and "full_sessions" not in info
    text, info = cards.packet(card("2026-12-22"))
    assert info["full_sessions"] == 2 and round(info["move"]) == -6 and "hour is not known" not in text
    assert "full_sessions" not in cards.packet(card("NOT FOUND, looked in: report of 2026-11-02"))[1]
    for x in b:                                          # Sydney opens at 23:00 UTC of the day before: that session belongs to the day of the news
        x["t"] = dt.datetime.combine(x["t"].date() - dt.timedelta(days=1), dt.time(23))
    sydney = card("2026-12-22")
    sydney.ticker = "CART.AX"
    assert cards.packet(sydney)[1]["full_sessions"] == 2


def test_no_market_value_from_the_shares_of_a_foreign_filer(monkeypatch):
    from tradebot import datatools, facts
    monkeypatch.setattr(datatools, "sec_financials", lambda *a, **k: "{}")
    monkeypatch.setattr(facts, "shares_outstanding", lambda tk: "25,932.5M shares outstanding on 2025-12-31 (cover of the 20-F)")
    assert "billion" not in cards._worth("TSM", 300.0)[0]
    monkeypatch.setattr(facts, "shares_outstanding", lambda tk: "100.0M shares outstanding on 2025-12-31 (cover of the 10-Q)")
    assert "$5.00 billion" in cards._worth("CART", 50.0)[0]


def test_cards_leave_the_account_to_the_tested_readers(desk):
    from tradebot import execution
    with db.session() as s:
        for n, (src, sym) in enumerate((("cards", "AAA"), ("cards", "BBB"), ("readers", "CCC"))):
            t = db.Thesis(ticker=sym, security_type="x", driver="d", mechanism="m", direction="long", probability=.6, expected_move_pct=5, horizon_days=7, tier="small", checks=[], catalysts=[],
                          kill_criteria=[], summary="s", meta={"source": src})
            s.add(t)
            s.flush()
            s.add(db.Proposal(thesis_id=t.id, symbol=sym, side="buy", qty=1, entry_ref_price=50, notional=600, state="approved", client_order_id=f"c{n}"))
    th = lambda src: db.Thesis(id=99, ticker="DDD", meta={"source": src})
    own = lambda v: [{"symbol": "ZZZ", "market_value": v}]
    assert execution._card_limit(th("cards"), 250, 10_000, own(1000)) == []
    assert "their share" in execution._card_limit(th("cards"), 400, 10_000, own(1000))[0]              # 12% held and 4% more
    assert "tested readers" in execution._card_limit(th("cards"), 250, 10_000, own(-4500))[0]          # 45% held, 18% on the way
    assert execution._card_limit(th("readers"), 5000, 10_000, own(4500)) == []


def test_the_same_story_is_one_card(desk):
    i = cards.add("CART.DE", "short", FULL(size="", surprise=2), "event", 2)
    assert cards.add("cart.de", "short", FULL(against="not found"), "free", 5) == i
    c = get(i)
    assert c.boxes["size"].startswith("22%") and c.boxes["against"].startswith("It may") and c.surprise == 5
    assert cards.add("CART.DE", "short", FULL(what="Workers voted to strike from Monday at both Polish mills"), "free") == i and "strike" in get(i).boxes["also"][0]     # one card per stock
    with db.session() as s:
        s.get(db.Card, i).status = "read"
    assert cards.add("CART.DE", "short", FULL(), "free") is None                                          # read lately: nothing new
    assert cards.add("CART.DE", "long", FULL(what="Family offers to buy out the minority at a premium"), "free") not in (i, None)     # something new is


def test_both_readers_answer_everything_and_agreement_becomes_a_trade(desk, monkeypatch):
    i = ready()
    monkeypatch.setattr(cards, "claude", lambda: Reader(desk))
    made = cards.read()
    with db.session() as s:
        t = s.get(db.Thesis, made[0])
        assert t.meta["source"] == "cards" and t.meta["enter"] == "next_open" and t.meta["claim"]["by"] == DAY(20) and t.meta["claim"]["p_happens"] == .6 and t.direction == "short"
        assert db.rules_todo(s) == {str(t.id): 0}                                  # the order is not lost by a restart
        d = s.scalars(db.select(db.Decision).where(db.Decision.kind == "card_read")).one().payload
        assert d["agreed"] and d["via"] == "free" and d["holes"] == {} and d["a"]["why"]
        assert not s.scalars(db.select(db.Decision).where(db.Decision.kind == "read_twice")).all()       # the readers' live test stays what it was
    assert get(i).status == "traded" and get(i).thesis_id == made[0] and [p for p, _ in desk["calls"]].count("reader_card_a") == 1
    assert cards.read() == []


def test_an_unknown_size_halves_the_position(desk, monkeypatch):
    ready()
    i = cards.add("GLUE.MI", "long", FULL(what="Italian rival gains orders after the fire", size="NOT FOUND, looked in: annual report"), "free")
    cards.advance()
    monkeypatch.setattr(cards, "claude", lambda: Reader(desk))
    cards.read()
    with db.session() as s:
        by = {t.ticker: t.meta["exits"]["risk_multiplier"] for t in s.scalars(db.select(db.Thesis))}
    assert by == {"CART.DE": .5, "GLUE.MI": .25} and get(i).status == "traded"


def test_a_no_without_a_fact_goes_back_and_a_no_with_one_is_followed(desk, monkeypatch):
    i = ready()
    no = dict(trade=False, stop_kind="odds", stop_fact="probably priced in")
    fact = dict(trade=False, stop_kind="too_small", stop_fact="glue is 1% of its costs (annual report 2025)")
    monkeypatch.setattr(cards, "claude", lambda: Reader(desk, reader_card_a=no, reader_card_a_again=fact, reader_card_b=fact))
    assert cards.read() == []
    again = next(u for p, u in desk["calls"] if p == "reader_card_a_again")
    assert "stop_fact" in again and "probably priced in" in again and "CASE C" in again and "reader_card_b_again" not in dict(desk["calls"])
    tk, side, stage, why, more = desk["rejects"][0]
    assert (tk, side, stage) == ("CART.DE", "short", "cards") and "1% of its costs" in why and more["should"].startswith("CartonCo cuts") and get(i).status == "read"


def test_an_answer_that_keeps_its_holes_does_not_trade(desk, monkeypatch):
    ready()
    hole = dict(should_happen="", by_date="soon")
    monkeypatch.setattr(cards, "claude", lambda: Reader(desk, reader_card_b=hole, reader_card_b_again=hole))
    assert cards.read() == [] and "kept its holes" in desk["rejects"][0][3]


def test_a_chance_in_percent_is_understood():
    form = cards.read_form()
    r = answer(form, "C1", p_happens=60, p_beat_5d=62)
    assert (r.p_happens, r.p_beat_5d) == (.6, .62) and answer(form, "C1", p_happens=1.0).p_happens == 1 and answer(form, "C1", p_beat_5d=.3).p_beat_5d == .5


def test_moved_needs_a_move():
    form = cards.read_form()
    r = answer(form, "C1", trade=False, stop_kind="moved", stop_fact="it fell 9% on 22 December")
    assert any("no full session" in f for f in cards.faults(r, dict(full_sessions=0, move=0.0)))
    assert any("ordinary day" in f for f in cards.faults(r, dict(full_sessions=3, move=-1.1, swing=3.0)))
    assert cards.faults(r, dict(full_sessions=3, move=-9.0, swing=3.0)) == [] and cards.faults(r, {}) == []
    assert cards.faults(answer(form, "C1", by_date=DAY(90)), {})[0].startswith("by_date") and cards.faults(answer(form, "C1"), {}) == []


def test_one_reader_missing_leaves_the_card_for_the_next_run(desk, monkeypatch):
    i = ready()

    class Half(Reader):
        def parse(self, purpose, *a, **k):
            if purpose.startswith("reader_card_b"):
                raise RuntimeError("down")
            return super().parse(purpose, *a, **k)
    monkeypatch.setattr(cards, "claude", lambda: Half(desk))
    assert cards.read() == [] and get(i).status == "ready"


def test_the_tested_readers_money_is_not_touched(desk, monkeypatch):
    monkeypatch.setattr(readers, "_cfg", lambda: {"max_per_day": 40, "max_per_run": 10})
    monkeypatch.setattr(cards, "utcnow", lambda: dt.datetime(2026, 12, 28, 7, 30))        # 02:30 in New York: three more runs today
    assert cards._room(cards._cfg() | {"max_per_run": 50, "max_per_day": 99}) == int((5 - 30 * cards.COST_READ) / cards.COST_CARD)
    monkeypatch.setattr(cards.budget, "left", lambda g=None: .5)
    assert cards._room(cards._cfg()) == 0
    monkeypatch.setattr(cards, "utcnow", lambda: dt.datetime(2026, 12, 28, 22, 0))        # after the last one
    assert cards._room(cards._cfg()) == int(.5 / cards.COST_CARD) > int(.5 / cards.COST_LONG)
    monkeypatch.setattr(cards, "_form", lambda: "questions")
    assert cards._room(cards._cfg()) == int(.5 / cards.COST_LONG)


def test_a_stock_we_hold_is_not_read_again(desk, monkeypatch):
    i = ready()
    with db.session() as s:
        s.add(db.Proposal(symbol="CART.DE", side="sell", qty=1, entry_ref_price=50, notional=50, state="filled", client_order_id="x"))
    monkeypatch.setattr(cards, "claude", lambda: (_ for _ in ()).throw(AssertionError("nothing to read")))
    assert cards.read() == [] and get(i).status == "out"


# ---------- the free half ----------

def test_half_the_explorers_go_out_free_and_repeats_are_struck_out(tmp_path, monkeypatch, desk):
    from test_explore import Fake
    monkeypatch.setattr(explore, "allowance_left", lambda: 9.0)
    monkeypatch.setattr(explore, "_context", lambda: "ctx")
    spec = lambda a, new="": explore.MissionSpec(angle=a, kind="chain", brief="b", seeds=[], whats_new=new)
    with db.session() as s:
        s.add(db.Mission(angle="Hormuz mines and tanker fires", kind="event", status="done"))
    d = explore.Direction(missions=[spec("Tanker rates after the Hormuz mines"), spec("Hormuz tanker insurance", "Lloyd's list of 25 December"), spec("Eel smuggling and sushi chains"),
                                    spec("Sushi chains and eel smuggling again"), spec("Lithium brine permits in Jujuy"), spec("Elevator shortage in Dutch hospitals")])
    monkeypatch.setattr(explore, "claude", lambda: Fake({"direct": d}))
    monkeypatch.setattr(explore, "get_settings", lambda: _settings(12))
    assert explore.direct() == 12
    with db.session() as s:
        ms = s.scalars(db.select(db.Mission).where(db.Mission.status == "queued").order_by(db.Mission.id)).all()
        assert [m.angle for m in ms if m.kind != "free"] == ["Hormuz tanker insurance", "Eel smuggling and sushi chains", "Lithium brine permits in Jujuy", "Elevator shortage in Dutch hospitals"]
        assert sum(m.kind == "free" for m in ms) == 8 and {m.kind for m in ms[:2]} == {"free", "chain"} and "25 December" in next(m for m in ms if "insurance" in m.angle).brief
        assert len({m.angle for m in ms if m.kind == "free"}) == 8


def test_a_link_joins_two_known_stories_and_what_failed_blocks_nobody(tmp_path, desk):
    spec = lambda a, kind="chain": explore.MissionSpec(angle=a, kind=kind, brief="b", seeds=[])
    with db.session() as s:
        s.add_all([db.Mission(angle="KLM cancels 92 long-haul flights for want of spare parts", kind="free", status="done", dossier={"finds": [{}]}), db.Mission(angle="Titanium forge in Verdi closed after fire", kind="free", status="done", dossier={"finds": [{}]}),
                   db.Mission(angle="Swedish battery plant fire at Northvolt Skelleftea", kind="event", status="failed"), db.Mission(angle="Free: cocoa butter, used cars, hotel rooms", kind="free", status="queued"),
                   db.Mission(angle="Iran third tanker mine strike", kind="event", status="done")])
    was = [m.angle for m in explore._stories()]
    assert len(was) == 3
    link = spec("Titanium forge closed at Verdi and KLM flights without spare parts", "link")
    good, struck = explore.fresh([link, spec("Northvolt Skelleftea battery fire"), spec("Cocoa butter shortage in Belgium"), spec("Copper mine strike vote in Peru"), spec("KLM flights and spare parts again")], was, 2)
    assert struck == 1 and [m.angle[:8] for m in good] == ["Titanium", "Northvol", "Cocoa bu", "Copper m"]
    assert explore.fresh([link], was, 2, [link.angle])[1] == 1                      # the same link twice is a repeat


def _settings(n):
    from tradebot.config import Settings
    return Settings(missions_per_direction=n)


def test_the_free_ones_go_out_even_without_the_director(monkeypatch, desk):
    monkeypatch.setattr(explore, "allowance_left", lambda: 9.0)
    monkeypatch.setattr(explore, "claude", lambda: (_ for _ in ()).throw(RuntimeError("down")))
    monkeypatch.setattr(explore, "get_settings", lambda: _settings(4))
    assert explore.direct() == 4


def test_a_finished_mission_hands_over_and_a_look_up_comes_first(monkeypatch, desk):
    seen = []

    class C:
        def agent(self, purpose, model, system, user, tools, run_tool, **k):
            seen.append((purpose, system, user))
            return "notes"

        def parse(self, purpose, model, system, user, schema, **k):
            if "boxes" not in schema.model_fields and "looked_in" in schema.model_fields:
                return schema(size="31% of loans, https://x.example/10k", looked_in="10-K")
            find = schema.model_fields["finds"].annotation.__args__[0]
            return schema(summary="s", findings=[], affected=[], surprises=[], unverified=[], follow_up_angles=[], interest=4,
                          finds=[find(ticker="CART.DE", direction="short", guess="short", surprise=5, **FULL(size="not found"))])
    monkeypatch.setattr(explore, "claude", lambda: C())
    with db.session() as s:
        s.add(db.Mission(angle="Free: job advertisements", kind="free", brief="No assignment. A place to begin: x. A way of looking: y."))
    explore.run_mission(1)
    with db.session() as s:
        m, c = s.get(db.Mission, 1), s.scalars(db.select(db.Card)).one()
        assert m.status == "done" and m.angle.startswith("A glue plant") and c.via == "free" and c.surprise == 5 and c.mission_id == 1
    assert "no assignment" in seen[0][1].lower() and "MISSION" not in seen[0][2] and all(b["ask"] in seen[0][1] for b in cards.boxes())
    cards.advance()
    with db.session() as s:
        s.add(db.Mission(angle="newer", kind="event", brief="b"))
    run = []
    monkeypatch.setattr(explore, "allowance_left", lambda: 9.0)
    monkeypatch.setattr(explore, "_pool", type("P", (), {"submit": lambda self, f, i: run.append(i)})())
    explore.dispatch()
    look = get(1).lookup_id
    assert run[0] == look                                      # a card waits for it
    explore.run_mission(look)
    cards.advance()
    assert seen[-1][0] == "explore_lookup" and get(1).status == "ready" and get(1).boxes["size"].startswith("31%")


def test_what_is_odd_is_kept_whatever_it_seems_worth(monkeypatch, desk):
    out = lambda odd: brain.TriageOut(kind="witness", tickers=[], driver="All pigeons left Leeds station", novelty=.9, materiality=.01, urgency="slow", reason="r", odd=odd, odd_words="all pigeons left")
    for n, odd in enumerate((True, False)):
        with db.session() as s:
            s.add(db.Item(source="forum", source_tier=4, external_id=f"o{n}", title="t", text="x"))
        monkeypatch.setattr(brain, "claude", lambda odd=odd: type("C", (), {"parse": lambda self, *a, **k: out(odd)})())
        brain.triage_pending()
    with db.session() as s:
        assert len(s.scalars(db.select(db.Lead)).all()) == 1
    with db.session() as s:
        s.add(db.Item(source="forum", source_tier=4, external_id="o9", title="Thirteen bells in Styria", text="x"))
    monkeypatch.setattr(brain, "claude", lambda: type("C", (), {"parse": lambda self, *a, **k: out(True).model_copy(update={"driver": ""})})())
    assert brain.triage_pending() == 1                       # nobody can say yet what drives it: kept under its title
    monkeypatch.setattr(ledger, "movers_digest", lambda: "")
    assert "Thirteen bells" in explore._context()
    assert "STRANGE THINGS" in explore._context() and "pigeons" in explore._context()


# ---------- the seniors ----------

def test_a_no_from_opus_without_a_fact_is_asked_again():
    base = dict(has_thesis=False, ticker="X", security_type="t", driver="d", mechanism="m", direction="long", probability=0, expected_move_pct=0, horizon_days=0, checks=[], catalysts=[],
                kill_criteria=[], hedge_idea="", situation_updates=[], summary="priced in", diligence=dict(filings_reviewed="", earnings_quality="", product_scope="", buyer_channel="", materiality="",
                                                                                                      competition="", consensus_and_guidance="", unverified=[]))
    t = brain.ThesisOut(**base)
    assert brain.holes(t) == ["what should happen, other than this share's price", "by which date", "what stops it, with the fact or number"]
    good = t.model_copy(update=dict(should_happen="The ministry signs the contract with X", by_date="2027-01-20", stop_kind="moved", stop_fact="up 14% since 22 December"))
    assert brain.holes(good) == [] and brain.fill_rest(good, "n") is good
    trade = good.model_copy(update=dict(has_thesis=True, count_says="for", kill_criteria=["A close below $23.50"]))
    assert brain.holes(trade) == ["what would show that the reason is wrong, other than this share's price"]
    assert brain.holes(trade.model_copy(update=dict(kill_criteria=["A close below $23.50", "The ministry signs with Y"]))) == []
    assert brain.holes(good.model_copy(update=dict(should_happen="The stock closes above $30 by January"))) == ["what should happen, other than this share's price"]


def test_a_card_answer_that_only_names_the_share_price_is_sent_back():
    for form, field in (("short", "reason_fails_if"), ("questions", "falsifier"), ("counted", "falsifier")):
        r = answer(cards.read_form(form=form), "C1", **{field: "The stock closes below $4.56 within two weeks"}, should_happen="Shares rally above $6 as sellers stop")
        said = " ".join(cards.faults(r, {}))
        assert f"{field}: that is only this share's price" in said and "should_happen: that is only this share's price" in said


def test_opus_answers_to_our_own_count_too():
    base = dict(has_thesis=True, ticker="X", security_type="t", driver="d", mechanism="m", direction="long", probability=.6, expected_move_pct=9, horizon_days=9, checks=[], catalysts=[],
                kill_criteria=["k"], hedge_idea="", situation_updates=[], summary="s", should_happen="The ministry signs the contract with X", by_date="2027-01-20",
                diligence=dict(filings_reviewed="", earnings_quality="", product_scope="", buyer_channel="", materiality="", competition="", consensus_and_guidance="", unverified=[]))
    t = brain.ThesisOut(**base)
    says = lambda **k: t.model_copy(update=k)
    assert len(brain.holes(t)) == 1 and not brain.against_our_count(t)                                            # not stated: asked for once, the trade does not hang on it
    assert brain.holes(says(count_says="none_fits")) == brain.holes(says(count_says="for")) == []
    assert brain.against_our_count(says(count_says="nothing", this_time="a much better story")) and brain.holes(says(count_says="against"))
    assert not brain.against_our_count(says(count_says="nothing", this_time="the contract is 140% of last year's sales, $310M"))
    assert not brain.against_our_count(says(has_thesis=False, count_says="nothing"))


def test_what_the_note_said_about_our_count_is_not_written_over(monkeypatch):
    """Asked for a missing date, the cheap model also filled in a new answer to the count, and with it a trade became a watch, or a watch a trade."""
    base = dict(has_thesis=True, ticker="X", security_type="t", driver="d", mechanism="m", direction="long", probability=.6, expected_move_pct=9, horizon_days=9, checks=[], catalysts=[],
                kill_criteria=["k"], hedge_idea="", situation_updates=[], summary="s", should_happen="The ministry signs the contract with X", by_date="",
                diligence=dict(filings_reviewed="", earnings_quality="", product_scope="", buyer_channel="", materiality="", competition="", consensus_and_guidance="", unverified=[]))
    rest = dict(should_happen="", by_date="2027-01-20", p_happens=.6, kill_criteria=["k"], stop_kind="none", stop_fact="")
    fact = "the contract is 140% of last year's sales, $310M"

    def fill(says, this, new, new_this):
        monkeypatch.setattr(brain, "claude", lambda: type("C", (), {"parse": lambda self, *a, **k: brain.Rest(**rest, count_says=new, this_time=new_this)})())
        return brain.fill_rest(brain.ThesisOut(**base, count_says=says, this_time=this), "n")
    r = fill("nothing", fact, "nothing", "it is much bigger than usual")
    assert r.by_date == "2027-01-20" and r.this_time == fact and not brain.against_our_count(r)
    assert fill("for", "", "nothing", "").count_says == "for"
    assert brain.against_our_count(fill("against", "", "none_fits", "")) and not brain.against_our_count(fill("against", "", "against", fact))
    assert fill("not stated", "", "none_fits", "").count_says == "none_fits"


@pytest.mark.parametrize("before, says, fine", [
    ("None of the lines fits: a glue plant burns down. BASF fell 1% in 2016", "none_fits", True), ("**No line fits**, a dam breaks. Vale fell 24% in January 2019", "none_fits", True),
    ("none: a dam breaks. Vale fell 24% in January 2019", "none_fits", True), ("nordic_notice fits. It then fell 3%", "for", True),
    ("nordic_notice is near, but the size differs. It then fell 3%", "none_fits", False), ("None fits: a dam breaks. Vale fell 24% in 2019", "for", False)])
def test_no_line_fits_may_be_said_in_other_words(before, says, fine):
    assert (cards.faults(answer(cards.read_form(form="counted"), "C1", before=before, count_says=says), {}) == []) == fine


def test_sonnet_passes_on_with_a_fact_or_the_idea_gets_a_card(desk, monkeypatch, tmp_path):
    P = evaluate.Passed
    out = evaluate.Shortlist(candidates=[], passed_on=[
        P(ticker="AAA", lean="long", idea="Ferry line stops and buses take over in Bergen", kind="too_small", reason="2% of sales (annual report 2025)"),
        P(ticker="BBB", lean="short", idea="Supplier of the failed bridge bearings in Riga", kind="size_missing", reason="share of sales not given", from_lead=1),
        P(ticker="CCC", lean="long", idea="Reading glasses sold out in Porto since Monday", kind="odds", reason="no clear edge, see the 8-K"),
        P(ticker="", lean="unclear", idea="A village in Styria rings thirteen bells every night", kind="no_room", reason="cannot place it"),
        P(ticker="DDD", lean="long", idea="Opus judged this very story yesterday", kind="handled", reason="already researched"),
        *[P(ticker="", lean="unclear", idea=w, kind="no_room", reason="cannot place it") for w in ("The bridge to Rügen is closed since Monday", "Cocoa butter is sold out in Ghent",
            "Two refineries in Durban stand still", "Pilots avoid the airport of Funchal", "A quarry in Carrara floods for the third time")]])
    with db.session() as s:
        s.add(db.Item(source="n", source_tier=2, external_id="1", title="t", text="x", url="https://src.example/1", published_at=db.utcnow(), triaged=True, triage={}))
        s.flush()
        s.add(db.Lead(item_id=1, tickers=["BBB"], theme="t", signal_kind="data", priority=.5, urgency="soon"))
    monkeypatch.setattr(evaluate, "_context", lambda since: ("ctx", [1]))
    monkeypatch.setattr(evaluate.budget, "left_now", lambda g: 1.0)
    monkeypatch.setattr(evaluate, "claude", lambda: type("C", (), {"parse": lambda self, *a, **k: out})())
    evaluate.run()
    assert [(r[0], r[2]) for r in desk["rejects"]] == [("AAA", "sonnet"), ("DDD", "sonnet")] and desk["rejects"][0][3].startswith("too_small: 2%")
    with db.session() as s:
        c = {x.ticker: x for x in s.scalars(db.select(db.Card))}
        assert s.scalar(db.select(func.count()).select_from(db.Card).where(db.Card.ticker == "")) == 6             # those without a stock are never cut off: nobody else follows them
        assert set(c) == {"BBB", "CCC", ""} and c["BBB"].via == "sonnet" and c["BBB"].boxes["source"] == "https://src.example/1" and c["BBB"].lead_id == 1


def test_the_page_and_the_status_show_the_way_of_a_find(desk, monkeypatch):
    from tradebot import page
    ready()
    f = cards.funnel()
    assert f["made"] == 1 and f["by"] == {"free": 1} and f["now"] == {"ready": 1}
    text = "\n".join(page._found())
    assert "1 of them by scouts without an assignment" in text and "waiting to be read" in text
    with db.session() as s:                                                              # both readers said yes, then the costs said no
        c = s.scalar(db.select(db.Card))
        s.add(db.Thesis(id=70, ticker=c.ticker, driver="d", mechanism="", direction="long", probability=.55, expected_move_pct=5, horizon_days=10, tier="small"))
        c.status, c.thesis_id, c.result = "traded", 70, "both would trade it"
    assert "traded, found" in "\n".join(page._found()) and cards.funnel()["now"] == {"traded": 1}
    with db.session() as s:
        db.log_decision(s, "proposal_blocked", 70, violations=["not worth its costs: 1.1% left"])
    text = "\n".join(page._found())
    assert "both readers wanted it, but nothing was bought or sold" in text and "Why not: not worth its costs: 1.1% left" in text and "0 traded, 1 read and not traded" in text
    with db.session() as s:                                                              # an order's own number is no thesis: with an order on file it was a trade
        s.add(db.Proposal(thesis_id=70, symbol="AAA", side="buy", qty=1, entry_ref_price=1, notional=1, state="filled", client_order_id="c1"))
    assert cards.funnel()["now"] == {"traded": 1}


def test_cards_are_scored_apart_from_the_readers(monkeypatch):
    from tradebot import scoreboard
    rows = [dict(id=i, ticker=f"T{i}", day="2026-12-28", until="2027-01-04", move=float(i), cost=.2, side=0, score=.1, p=.6, source="", traded=False) for i in range(8)]
    mine = [dict(rows[0], id=100 + i, move=9.0, lane="cards", via=v) for i, v in enumerate(("free", "event", "sonnet"))]
    monkeypatch.setattr(ledger, "load", lambda name: rows + mine)
    text = scoreboard.summary()
    assert "8 ideas scored so far" in text and "Finds read on cards: 3" in text and "found without an assignment: 1, 100% right" in text
    mine[:] = [dict(rows[0], id=200 + i, day=f"2026-12-{10 + i % 2}", move=9.0 if i < 12 else -9.0, side=1, lane="cards", via="free", form="short" if i < 12 else "counted", ticker=f"C{i}", traded=True) for i in range(24)]
    mine += [dict(mine[0], id=300 + i, ticker=f"N{i}", traded=False) for i in range(5)] + [dict(mine[0], id=400)]         # agreed on without a place in the account; the same share twice
    text = scoreboard.summary()
    assert "traded, read the short way (judge at 80, then 160: prereg.md, gate test): 12 on" in text and "of these the buys (judge at 40): 12 on" in text and "traded, read with the nine questions first: 12 on" in text


@pytest.mark.parametrize("said,rows,symbol", [
    ("Vopak", [("AEGISVOPAK.NS", "Aegis Vopak Terminals Limited"), ("VPK.AS", "Koninklijke Vopak N.V.")], "VPK.AS"),
    ("Siemens", [("ENR.DE", "Siemens Energy AG"), ("SIE.DE", "Siemens Aktiengesellschaft")], "SIE.DE"),
    ("AJ Lucas", [("AJL.XA", "AJ Lucas Group Limited"), ("AJL.AX", "AJ Lucas Group Limited")], "AJL.AX"),
    ("Mapp Biopharmaceutical (private)", [("MAPP", "Mapp Digital Inc.")], ""), ("243070", [("243070.KQ", "HUONS CO.,LTD.")], "243070.KQ"),
    ("Air", [("AIR", "AAR Corp."), ("AIR.PA", "Airbus SE")], ""), ("Dangote Cement", [], ""),
    ("Nestle", [("NESTLEIND.NS", "Nestlé India Limited"), ("NESN.SW", "Nestlé S.A."), ("NESR.HM", "Nestle SA")], "NESN.SW"),
    ("Société Générale", [("GLE.PA", "Société Générale Société anonyme"), ("SGE.HA", "Societe Generale")], "GLE.PA"),
    ("243070.KS", [("243070.KQ", "Huons Co., Ltd.")], "243070.KQ"), ("Aramco", [("2222.SR", "Saudi Arabian Oil Company"), ("2223.SR", "Saudi Aramco Base Oil Company - Luberef")], "2222.SR"),
    ("Nakilat", [("QGTS.QA", "Qatar Gas Transport Company Limited (Nakilat) (QPSC)")], "QGTS.QA"), ("Sabadell", [("SAB.MC", "Banco de Sabadell, S.A.")], "SAB.MC")])
def test_a_company_named_in_words_gets_its_symbol_or_none(monkeypatch, said, rows, symbol):
    from tradebot import company
    monkeypatch.setattr(company, "_get", lambda path, **k: {"quotes": [{"symbol": s, "longname": n, "quoteType": "EQUITY", "exchDisp": "X"} for s, n in rows]})
    assert company.symbol_for(said) == symbol


def test_the_ruler_sets_the_money_against_the_company(monkeypatch):
    from tradebot import company, market, simbroker
    day = db.utcnow() - dt.timedelta(days=1)
    b = [{"t": day - dt.timedelta(days=90 - n), "o": 10, "h": 10, "l": 10, "c": 10.0 + n / 10, "v": 1e6} for n in range(90)]
    monkeypatch.setattr(market, "bars", lambda s, r="3mo", i="1d": b)
    monkeypatch.setattr(market, "name", lambda s: "Glue AG")
    monkeypatch.setattr(company, "_rates", {})
    monkeypatch.setattr(market, "chart", lambda s, **k: {"meta": {"regularMarketPrice": .8}} if s in ("EUR=X", "GBP=X") else 1 / 0)
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.25)
    monkeypatch.setattr(readers, "_done", lambda b, s: b)
    row = lambda kind, v, cur="EUR": {"meta": {"type": [kind]}, kind: [None, {"asOfDate": "2026-09-30", "currencyCode": cur, "reportedValue": {"raw": v}}]}
    monkeypatch.setattr(company, "_get", lambda path, **k: {"timeseries": {"result": [row("trailingOperatingRevenue", 80e6), row("annualOperatingRevenue", 70e6), row("quarterlyOrdinarySharesNumber", 1e7),
                                                                                         {"meta": {"type": ["quarterlyTotalDebt"]}}]}})
    said = company.company("GLUE.DE", (day - dt.timedelta(days=4)).strftime("%Y-%m-%d"), 5e6)
    assert "sales of twelve months $100 million" in said and "5% of its yearly sales" in said and "market value $236 million" in said and "since the last close before" in said
    assert "sales of the year" not in said and "yearly sales $100 million" in company.short("GLUE.DE")
    said = company.company("GLUE.DE", amount_usd=4e8, currency="eur")
    assert "400,000,000 EUR = $500 million is " in said and "days of its ordinary trading" in said and "5e+02% of its yearly sales" not in said
    assert "no exchange rate for PESOS" in company.company("GLUE.DE", amount_usd=4e8, currency="pesos")
    assert "4,000,000 GBP = $5.00 million is 5% of its yearly sales" in company.company("GLUE.DE", amount_usd=4e8, currency="GBp")          # pence: not a hundred times as much
    assert "4,000,000 EUR = $5.00 million is 5%" in company.company("GLUE.DE", amount_usd=-4e6, currency="euro")


def test_no_market_value_where_a_us_share_stands_for_several(monkeypatch):
    from tradebot import company, market, simbroker
    monkeypatch.setattr(market, "bars", lambda s, r="3mo", i="1d": [{"t": db.utcnow(), "c": 85.0, "v": 1}] * 30)
    monkeypatch.setattr(market, "chart", lambda s, **k: {"meta": {"regularMarketPrice": .14}})
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.0)
    monkeypatch.setattr(company, "reported", lambda s: {"quarterlyOrdinarySharesNumber": {"value": 2e10, "day": "2026-09-30", "cur": "CNY"}})
    assert "value" not in company.size("BABA") and company.size("BABA")["home_shares"] == 2e10


def test_a_refusal_by_yahoo_is_said_and_not_taken_for_an_unknown_company(monkeypatch):
    from tradebot import company
    monkeypatch.setattr(company.time, "sleep", lambda s: None)
    monkeypatch.setattr(company, "_kept", {})
    monkeypatch.setattr(company.httpx, "get", lambda *a, **k: type("R", (), {"status_code": 429})())
    assert "says nothing about" in company.company("Capstone Copper") and company.symbol_for("Capstone Copper") == ""


def test_nobody_trades_against_our_own_count_without_a_fact_that_makes_this_case_different():
    form = cards.read_form(form="counted")
    say = lambda **k: [x.split(":")[0] for x in cards.faults(answer(form, "C1", **k).model_copy(), {})]
    assert say() == [] and say(count_says="nothing", trade=False, stop_kind="odds", stop_fact="the count says 0.1% in 5,646 cases") == []
    assert say(count_says="nothing") == say(count_says="against", this_time="this time it is really much bigger than usual") == ["this_time"]
    assert say(count_says="nothing", this_time="nobody lends the share: 0 of 1.2 million free shares on 27 December") == []
    assert say(count_says="none_fits")[0].startswith("count_says") and say(before="None fits: a dam breaks. 2019 Vale fell 24%.")[0].startswith("count_says")
    assert say(count_says="none_fits", before="none fits: a dam breaks. Vale, January 2019, fell 24% in a day") == []


def test_an_order_that_was_called_off_is_not_shown_as_a_trade(tmp_path):
    db.init_db(f"sqlite:///{tmp_path}/v.db")
    with db.session() as s:
        for i, states in ((81, ["canceled"]), (82, ["canceled", "filled"]), (83, ["submitted"])):
            s.add(db.Card(id=i, ticker=f"T{i}", boxes={}, status="traded", thesis_id=i))
            for n, state in enumerate(states):
                s.add(db.Proposal(thesis_id=i, symbol=f"T{i}", side="buy", qty=1, entry_ref_price=1, notional=1, state=state, client_order_id=f"{i}{n}", note="a sceptic found the hole" if state == "canceled" else ""))
    with db.session() as s:
        assert cards.stopped(s, s.scalars(select(db.Card)).all()) == {81: "a sceptic found the hole"}


@pytest.mark.parametrize("form", ["short", "questions", "counted"])
def test_every_way_of_reading_ends_in_a_trade_and_only_one_shows_our_table(desk, monkeypatch, form):
    """29 December 2026: with the table of our counts both readers wanted 2 of 30 finds that were about to jump, without it 10. An average of nothing for a KIND of event is no reason against this one."""
    real = cards._cfg
    monkeypatch.setattr(cards, "_cfg", lambda: real() | {"form": form})
    assert ("WHAT WE COUNTED" in cards.read_system()) == (form == "counted") and (cards.read_system() == readers.SYSTEM) == (form == "short")
    assert any("WHAT WE COUNTED" in q["ask"] for q in cards.questions(form)) == (form == "counted")
    fields = cards.read_form().model_fields["cases"].annotation.__args__[0].model_fields
    assert ("count_says" in fields) == (form == "counted") and ("money" in fields) == (form != "short") and list(fields)[-3:] == [*(["stop_fact"] if form == "short" else ["why"]), "missing_fact", "chance_it_turns"]
    i = ready()
    monkeypatch.setattr(cards, "claude", lambda: Reader(desk))
    made = cards.read()
    with db.session() as s:
        t = s.get(db.Thesis, made[0])
        assert t.meta["claim"]["by"] == DAY(20) and t.kill_criteria == ["CartonCo says it has a second supplier"] * 2 and t.mechanism and ("count_says" in t.meta) == (form == "counted")
    assert get(i).status == "traded"


def test_a_no_still_needs_a_fact_in_the_short_form(desk, monkeypatch):
    form = cards.read_form(form="short")
    say = lambda **k: [x.split(":")[0].split(" ")[0] for x in cards.faults(answer(form, "C1", **k), {})]
    assert say() == [] and say(trade=False) == ["stop_kind"] and say(trade=False, stop_kind="old", stop_fact="known for long") == ["stop_fact"]
    assert say(trade=False, stop_kind="old", stop_fact="in the paper since 3 November") == [] and say(reason_fails_if="") == ["reason_fails_if"]


# One reader first, and the one fact that would turn him round.

ASK = "Does the glue contract name a second supplier? CartonCo annual report 2025, note 14"


class Turns(Reader):
    """Says no and asks, until the answer stands on the card."""
    def parse(self, purpose, model, system, user, schema, **k):
        self.log["calls"].append((purpose, user))
        ids = [x.split()[0] for x in user.split("CASE ")[1:]]
        return schema(cases=[answer(schema, i, **({} if get(int(i[1:])).boxes.get("answer") else self.by)) for i in ids])


def said(i, **got):
    with db.session() as s:
        m = s.get(db.Mission, get(i).lookup_id)
        m.status, m.dossier = "done", {"boxes": got}


def test_one_missing_fact_is_looked_up_and_the_card_is_read_again_at_once(desk, monkeypatch):
    monkeypatch.setattr(brain, "claude", lambda: Turns(desk, trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%", missing_fact=ASK, chance_it_turns=.3))
    monkeypatch.setattr(cards, "claude", brain.claude, raising=False)
    i = ready()
    assert cards.read() == [] and [p for p, _ in desk["calls"]] == ["reader_card_a"] and desk["rejects"] == []       # the second reader is not paid for a no
    c = get(i)
    with db.session() as s:
        m = s.get(db.Mission, c.lookup_id)
        assert (c.status, c.boxes["asked"], len(c.reads)) == ("looking", ASK, 1) and m.kind == "lookup" and m.seeds == ["answer"] and ASK in m.brief and "THE ONE QUESTION" in m.brief
        assert "answer" in cards.lookup_form(m.seeds).model_fields
    cards.advance()
    assert get(i).status == "looking"                # the scout is still under way
    said(i, answer="No second supplier: note 14, 28 February 2026, https://cartonco.example/ar.pdf", looked_in="annual report")
    cards.advance()                                  # not in the next of the four runs: now
    c = get(i)
    assert c.status == "traded" and [p for p, _ in desk["calls"]] == ["reader_card_a", "reader_card_a", "reader_card_b"]
    with db.session() as s:
        d = s.scalars(select(db.Decision).where(db.Decision.kind == "card_read")).one().payload
        assert d["agreed"] and d["asked"] == ASK and d["before_answer"]["trade"] is False and d["a"]["trade"] is True and s.query(db.Decision).filter_by(kind="card_asked").count() == 1


def test_an_answer_that_nobody_finds_costs_no_second_reading(desk, monkeypatch):
    monkeypatch.setattr(brain, "claude", lambda: Reader(desk, reader_card_a=dict(trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%", missing_fact=ASK, chance_it_turns=.3)))
    monkeypatch.setattr(cards, "claude", brain.claude, raising=False)
    i = ready()
    cards.read()
    said(i, answer="not found", looked_in="annual report 2025")
    cards.advance()
    c = get(i)
    assert c.status == "read" and len(desk["calls"]) == 1 and c.boxes["answer"] == "NOT FOUND, looked in: annual report 2025"
    assert "the first reader would not trade it" in desk["rejects"][0][3] and "answer" not in desk["rejects"][0][3].split(".")[0]


def test_a_scout_who_never_comes_back_does_not_hold_the_card(desk, monkeypatch):
    monkeypatch.setattr(brain, "claude", lambda: Reader(desk, reader_card_a=dict(missing_fact=ASK, chance_it_turns=.5)))
    monkeypatch.setattr(cards, "claude", brain.claude, raising=False)
    i = ready()
    cards.read()
    with db.session() as s:
        s.get(db.Mission, get(i).lookup_id).created_at = db.utcnow() - dt.timedelta(hours=4)
    cards.advance()                                  # he wanted the trade as it stood: the second reader decides
    assert get(i).status == "traded" and [p for p, _ in desk["calls"]] == ["reader_card_a", "reader_card_b"]


@pytest.mark.parametrize("fact,chance", [("none", .9), ("None: the case has it all already, nothing to add here", .9), (ASK, .1), ("Is it so?", .9)])
def test_only_a_real_question_with_a_real_chance_sends_somebody(desk, monkeypatch, fact, chance):
    monkeypatch.setattr(brain, "claude", lambda: Reader(desk, reader_card_a=dict(trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%", missing_fact=fact, chance_it_turns=chance)))
    monkeypatch.setattr(cards, "claude", brain.claude, raising=False)
    i = ready()
    cards.read()
    assert get(i).status == "read" and "asked" not in get(i).boxes and len(desk["calls"]) == 1


def test_questions_end_with_the_days_pot(desk, monkeypatch):
    monkeypatch.setattr(brain, "claude", lambda: Reader(desk, reader_card_a=dict(trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%", missing_fact=ASK, chance_it_turns=.5)))
    monkeypatch.setattr(cards, "claude", brain.claude, raising=False)
    c = cards._cfg()
    monkeypatch.setattr(cards, "_cfg", lambda: c | {"max_facts_per_day": 1})
    a, b = ready(), cards.add("GLUE.MI", "long", FULL(what="Italian rival gains orders after a flood at another mill"), "link", 3)
    cards.advance()
    cards.read()
    assert sorted(get(x).status for x in (a, b)) == ["looking", "read"]


def test_a_card_read_once_is_scored_and_shown(desk, monkeypatch):
    from tradebot import feed, page
    monkeypatch.setattr(brain, "claude", lambda: Reader(desk, reader_card_a=dict(trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%")))
    monkeypatch.setattr(cards, "claude", brain.claude, raising=False)
    i = ready()
    cards.read()
    assert len(get(i).reads) == 1 and "card_asked" in open(feed.__file__).read() and page


def test_a_reader_who_waits_for_one_fact_does_not_wait_for_the_scouts_next_money(desk, monkeypatch):
    monkeypatch.setattr(brain, "claude", lambda: Reader(desk, reader_card_a=dict(trade=False, stop_kind="unproven", stop_fact="no paper names the plant, 12%", missing_fact=ASK, chance_it_turns=.5)))
    monkeypatch.setattr(cards, "claude", brain.claude)
    ready()
    with db.session() as s:
        s.add(db.Mission(angle="Free: bells", kind="free", brief="b", seeds=[]))
        s.add(db.Mission(angle="Look up: GLUE.MI", kind="lookup", brief="b", seeds=["size"]))
    monkeypatch.setattr(explore, "allowance_left", lambda: -1.0)
    monkeypatch.setattr(budget, "left", lambda g=None: 0.0 if g == "explore" else 5.0)
    cards.read()
    ran = []
    monkeypatch.setattr(explore, "run_mission", ran.append)
    monkeypatch.setattr(explore, "_pool", None)
    assert explore.dispatch() == 1
    explore._pool.shutdown(wait=True)
    with db.session() as s:
        assert [s.get(db.Mission, i).seeds for i in ran] == [["answer"]]
    monkeypatch.setattr(budget, "left", lambda g=None: -1.0 if g == "explore" else 5.0)
    assert explore.dispatch() == 0 and not explore.may_answer()
