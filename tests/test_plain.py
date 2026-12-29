import pytest
from sqlalchemy import select

from test_pipeline import world  # noqa: F401
from tradebot import db, page, plain


def idea(i, tk, meta=None, state="filled", way="long"):
    with db.session() as s:
        s.add(db.Thesis(id=i, ticker=tk, driver="Fund X files a 13D", mechanism="m", direction=way, probability=.5, expected_move_pct=5, horizon_days=10, tier="small", meta=meta or {}))
        s.add(db.Proposal(thesis_id=i, symbol=tk, side="buy" if way == "long" else "sell", qty=1, entry_ref_price=10, notional=10, state=state, client_order_id=tk))


SAID = dict(why="A big investor wants changes.", right_if="Right if it makes demands.", counted="new_holder_above_5_percent_smaller", agrees=True, old="0.0% since December 2024")


def test_the_verdict_comes_from_the_table_and_not_from_the_model():
    v = lambda **k: plain.verdict(SAID | k)
    assert v() == ("no", "no, it made next to nothing (0.0% since December 2024)") and v(counted="year_end_city_bond_funds", old="")== ("yes", "yes") and v(counted="year_end_losers_us", old="")[0] == "maybe"
    assert v(counted="year_end_city_bond_funds", agrees=False, old="")== ("no", "no, they speak against it") and v(counted="", old="") == plain.verdict(None) == ("untested", "never tested")


def test_a_line_that_nobody_can_look_up_is_refused():
    assert plain.check(SAID)["right_if"] == "it makes demands"
    for bad in (dict(counted="made_up"), dict(why=""), dict(why="x" * 201)):
        with pytest.raises(ValueError):
            plain.check(SAID | bad)
    for src, (why, cid, old) in plain.RULES.items():
        assert plain.check(dict(why=why, right_if="", counted=cid, old=old)), src


def test_every_trade_gets_its_words_once_and_rules_need_no_model(world, monkeypatch):  # noqa: F811
    asked = []

    class C:
        def parse(self, purpose, model, system, user, schema, **k):
            asked.append(user)
            return schema(**SAID | dict(counted="no_such_line" if "BBB" in user else SAID["counted"], why="long word " * 40 if "BBB" in user else SAID["why"]))
    monkeypatch.setattr(plain, "claude", lambda: C())
    monkeypatch.setattr(plain, "_tries", {})
    idea(71, "AAA"), idea(72, "BBB", way="short"), idea(73, "RULE", {"source": "hk_unlock"}), idea(74, "DONE", state="closed"), idea(75, "WAIT", {"source": "readers"}, "approved")
    assert plain.fill() == 3 and plain.fill() == 0 and len(asked) == 3 and any("BBB falls" in x for x in asked)
    with db.session() as s:
        got = {t.ticker: plain.of(t) for t in s.scalars(select(db.Thesis).where(db.Thesis.id > 70))}
    assert got["AAA"]["right_if"] == "it makes demands" and got["BBB"]["counted"] == got["BBB"]["old"] == "" and len(got["BBB"]["why"]) <= 200 and got["DONE"] is None
    assert plain.verdict(got["RULE"])[0] == "yes"


def test_a_model_that_fails_is_asked_three_times_and_no_more(world, monkeypatch):  # noqa: F811
    n = []
    monkeypatch.setattr(plain, "claude", lambda: n.append(1) or 1 / 0)
    monkeypatch.setattr(plain, "_tries", {})
    idea(76, "AAA")
    assert [plain.fill() for _ in range(5)] == [0] * 5 and len(n) == 3


def test_words_written_by_hand_come_in_through_the_inbox(world):  # noqa: F811
    from tradebot import inbox
    idea(77, "AAA")
    inbox._words("f.json", {"plain": [SAID | {"ticker": "aaa"}]})
    with db.session() as s:
        assert plain.of(s.get(db.Thesis, 77))["why"] == SAID["why"]
    for bad in ({"ticker": "ZZZ"}, {"ticker": "AAA", "counted": "made_up"}):
        with pytest.raises(ValueError):
            inbox._words("g.json", {"plain": [SAID | bad]})


def test_the_headline_claims_no_more_than_the_trades_show():
    say = lambda v, gain=1: page._headline(gain, [(x, x) for x in v])
    assert "no proof" in say([9] * 29) and "ahead so far" in say([]) and "No profit yet" in say([], -5)
    assert "more than luck" in say([3, 5, 4] * 10) and "still be luck" in say([9, -9, 1] * 10) and "bad luck" in say([-3, -5, -4] * 10)


def test_the_short_page_stays_short_and_says_what_old_cases_say(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr("tradebot.review._spy_change", lambda since: 0.01)
    idea(78, "AAA", {"plain": plain.check(SAID), "claim": dict(should="long words", by="2027-01-20", p_happens=.35)})
    pos = [dict(symbol=k, qty=q, avg_entry_price="10", current_price="11", unrealized_pl=p) for k, q, p in (("AAA", "2", "2"), (page.hedge.symbol(), "-1", "-1"))]
    monkeypatch.setattr(page, "get_broker", lambda: type("B", (), dict(account=lambda s: dict(equity="9950", last_equity="9940"), positions=lambda s: pos))())
    text = page.build()["README.md"]
    assert "Not available" not in text and "**20 Jan: AAA**, $22 that it rises, now +$2  \n  A big investor wants changes.  \n  Right if it makes demands. 35% sure.  \n  Did this kind of reason work before? **No, it made next to nothing (0.0% since December 2024)**" in text
    assert "1 made next to nothing or worse." in text and "$22 says that shares go up. Another $11 bets against the whole US market" in text and "(MORE.md)" in text and "**-$50**" in text and len(text.split()) < 450
