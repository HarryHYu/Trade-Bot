import json

import httpx
import pytest
import respx

from tradebot import db, evaluate, execution, feed, brain, ledger, market, page
from test_pipeline import world  # noqa: F401

API = "https://api.github.com/repos/HarryHYu/Trade-Bot"


def test_the_page_shows_what_is_held_and_why(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr("tradebot.review._spy_change", lambda since: 0.0)
    empty = "".join(page.build()[x] for x in ("README.md", page.MORE))
    assert "Nothing right now." in empty and "None this week." in empty and "Not available" not in empty
    with db.session() as s:
        s.add(db.Item(source="steam", source_tier=1, external_id="1", title="XYZ game record", text="players 170k"))
    brain.triage_pending()
    evaluate.run()
    tid = brain.research_top()[0]
    execution.propose_for_thesis(tid)
    execution.execute_approved()
    execution.sync_fills()
    with db.session() as s:
        s.get(db.Thesis, tid).driver = "Record | players\n![x](https://evil.example/a?token=1) <img src=x> @someone"
        s.get(db.Thesis, tid).meta = {**(s.get(db.Thesis, tid).meta or {}), "claim": dict(should="Valve shows more than 200k players", by="2027-01-20", p_happens=.4)}
        s.add(db.Thesis(ticker="XYZ", driver="an older look", mechanism="", direction="short", probability=0, expected_move_pct=5, horizon_days=10, tier="watch", opened_at=db.utcnow() - db.dt.timedelta(days=2)))
        s.add(db.Thesis(ticker="QQQQ", driver="no numbers", mechanism="", direction="short", probability=0, expected_move_pct=5, horizon_days=10, tier="watch"))
    ledger.reject("ABC", "short", "sonnet", "too thin | really", "a rumour")
    text = page.build()[page.MORE]
    row = text.split("- **XYZ rises**")[1].splitlines()
    assert "bought at" in row[0] and row[0].endswith("  ") and row[1].startswith("  Opus: Record \\| players !") and "evil" not in text and "<img" not in text.replace("\\<", "") and "@someone" not in text
    assert "Our reason was right if by 20 Jan: Valve shows more than 200k players" in text
    assert "an older look" not in text and "- **QQQQ falls**: watching, Opus, " in text and "chance 0%" not in text
    assert "- **ABC**, by Sonnet" in text and "too thin \\| really" in text and "Not available" not in text


def test_no_key_and_no_link_gets_through_the_escaping(world, monkeypatch):  # noqa: F811
    from tradebot.telegram import get_settings
    mine = "zz_custom_key_with_underscores_1"
    monkeypatch.setattr(get_settings(), "github_feed_token", mine)
    keys = ["github_pat_11ABCDEFG0_MNOPQRSTUVWX", "ghp_abcdefghij_klmnop", "sk-ant-api03-AAAA_BBBBBBBBBB_CCC", mine]
    for k in keys:
        plain = page._t(f"the key {k} leaked").replace("\\", "")
        assert k not in plain and k.split("_")[-1] not in plain and "leaked" in plain
    assert page._t("see www.evil.example/login HTTPS://evil.example/x ftp://evil.example/x jane.doe@example.com now") == "see now"
    assert "evil" not in page._t("_https://evil.example/x 1https://evil.example/x _www.evil.example/x")


def test_an_idea_that_is_over_is_not_called_watching(world):  # noqa: F811
    with db.session() as s:
        for i, (tier, status, order) in enumerate((("watch", "open", None), ("watch", "killed", None), ("watch", "closed", None), ("small", "open", None), ("small", "open", "approved"),
                                                   ("small", "open", "filled"), ("small", "closed", "closed"), ("small", "killed", "rejected"))):
            s.add(db.Thesis(id=50 + i, ticker=f"T{i}", driver="d", mechanism="", direction="short", probability=.5, expected_move_pct=5, horizon_days=10, tier=tier, status=status))
            if order:
                s.add(db.Proposal(thesis_id=50 + i, symbol=f"T{i}", side="sell", qty=1, entry_ref_price=1, notional=1, state=order, client_order_id=f"c{i}"))
    got = {r[4:6]: r.split("**: ")[1].split(", Opus")[0] for r in page._ideas() if r.startswith("- **T")}
    assert got == {"T0": "watching", "T1": "dropped", "T2": "over", "T3": "not traded", "T4": "order waiting", "T5": "in it", "T6": "traded, over", "T7": "dropped"}


def test_what_was_judged_here_shows_without_asking_for_prices(world, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(ledger, "history", lambda *a, **k: asked.append(a) or 1 / 0)
    J = lambda signal, verdict, **k: dict(verdict=verdict, signal=signal, cause="driver", notes="n", judged="2026-12-24", actual_driver="the port reopened | for real") | k
    row = lambda i, t, stance, j=None, **k: dict(id=i, ticker=t, flagged="2026-12-20", stance=stance, idea="ships wait", source="sonnet", benchmark="SPY", ref=1.0) | ({"judgement": j} if j else {}) | k
    ledger.save("leads", [row("L1", "AAA", "watch_long"), row("L2", "BBB", "watch_short", J("failed", "lucky")), row("L3", "CCC", "rejected", J("played_out", "right_reason")),
                          row("L4", "DDD", "watch_short", J("unclear", "unrelated")), row("L5", "EEE", "short", J("played_out", "signal_missed")),
                          row("L6", "FFF", "rejected", J("unclear", "unrelated", notes="[no real reason] only repeats the filing")),
                          row("L7", "GGG", "rejected", J("played_out", "right_reason", notes="[right but already priced] it was in the paper the day before"))])
    ledger._judgements_file().write_text(json.dumps({"L1|AAA|2026-12-20": J("played_out", "right_reason", notes="[right] the port reopened | for real", actual_driver="rose with the market") | {"ticker": "AAA", "flagged": "2026-12-20"}}))
    text = page.build()[page.MORE]
    assert "**1 of 3 (33%)** of the ideas we kept" in text and "threw away, 1 of 1 (100%) came true. Too close to say anything." in text and "Another 1 cannot be told yet, and 2 named nothing that could still happen" in text
    assert "- **AAA: right**, 20 Dec  \n  We said: ships wait  \n  What happened: the port reopened \\| for real\n" in text and "BBB: wrong" in text and "**CCC:" not in text and not asked


def test_the_page_draws_no_conclusion_from_an_unfair_comparison(world):  # noqa: F811
    def says(kept, thrown):
        j = lambda ok: dict(verdict="right_reason" if ok else "reasoning_error", signal="played_out", cause="driver", notes="n", judged="2026-12-24", actual_driver="")
        ledger.save("leads", [dict(id=f"L{i}", ticker=f"T{i}", flagged="2026-12-20", stance=st, idea="x", source="sonnet", benchmark="SPY", ref=1.0, judgement=j(k < right))
                              for i, (st, k, right) in enumerate([("long", k, kept[0]) for k in range(kept[1])] + [("rejected", k, thrown[0]) for k in range(thrown[1])])])
        return page._reasons()[0].split(". ")[-1]
    assert says((28, 65), (52, 132)) == says((3, 4), (0, 9)) == "Too close to say anything."
    assert says((60, 80), (40, 120)) == says((20, 80), (80, 120)) == 'A clear difference, but no fair one: what we throw away is often a safe guess ("nothing will change").'


def test_a_broken_part_leaves_the_rest(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(page, "PARTS", (("A", lambda: 1 / 0), ("B", lambda: ["fine"])))
    monkeypatch.setattr(page, "SHORT", page.PARTS)
    for x in ("README.md", page.MORE):
        assert "Not available right now." in page.build()[x] and "fine" in page.build()[x]


@respx.mock
def test_only_the_page_is_written_without_a_past(monkeypatch):
    from tradebot.config import get_settings
    monkeypatch.setattr(get_settings(), "github_feed_token", "ghp_test")
    with pytest.raises(ValueError):
        feed.push({"a": "b"}, "m", "desk-raw", "raw", fresh=True)
    respx.get(f"{API}/git/ref/heads/desk-page").mock(return_value=httpx.Response(200, json={"object": {"sha": "old"}}))
    tree = respx.post(f"{API}/git/trees").mock(return_value=httpx.Response(201, json={"sha": "t1"}))
    commit = respx.post(f"{API}/git/commits").mock(return_value=httpx.Response(201, json={"sha": "c1"}))
    ref = respx.patch(f"{API}/git/refs/heads/desk-page").mock(return_value=httpx.Response(200, json={}))
    assert feed.push({"README.md": "hi"}, "m", page.BRANCH, "", fresh=True) == "c1"
    sent = [json.loads(x.calls[0].request.content) for x in (tree, commit, ref)]
    assert sent[0]["tree"][0]["path"] == "README.md" and "base_tree" not in sent[0] and sent[1]["parents"] == [] and sent[2] == {"sha": "c1", "force": True}
    respx.get(f"{API}/git/ref/heads/desk-raw").mock(return_value=httpx.Response(502))
    with pytest.raises(httpx.HTTPStatusError):          # not "the branch is gone, start it anew"
        feed.push({"status.json": "{}"}, "m", "desk-raw", "raw")


def test_a_trade_no_real_account_of_this_size_could_place_says_so(world, monkeypatch):  # noqa: F811
    from tradebot import review
    monkeypatch.setattr("tradebot.review._spy_change", lambda since: 0.0)
    with db.session() as s:
        s.add(db.Thesis(id=60, ticker="7203.T", driver="d", mechanism="", direction="long", probability=.5, expected_move_pct=5, horizon_days=10, tier="small"))
        s.add(db.Proposal(thesis_id=60, symbol="7203.T", side="buy", qty=8, entry_ref_price=18, notional=144, state="approved", client_order_id="lot"))
    assert "7203.T rises (only on paper: the smallest order there is 100 shares, $1,800)" in page.build()[page.MORE] and "that it rises (only on paper: a real order would have to be bigger)" in page.build()["README.md"]
    assert "Only possible on paper, a real order there would be too large for this account: 7203.T" in review.brief()


def test_the_daily_message_knows_a_closed_market():
    from tradebot import review
    assert not review._us_day(db.dt.date(2027, 1, 1)) and not review._us_day(db.dt.date(2027, 1, 2)) and review._us_day(db.dt.date(2027, 1, 4)) and review._us_day(db.dt.date(2026, 12, 31))


@pytest.mark.parametrize("name, shown", [
    ("TeraWulf Inc.", "TeraWulf (X)"), ("Knowledge Atlas Technology Joint Stock Company Limited", "Knowledge Atlas Technology (X)"), ("The Walt Disney Company", "The Walt Disney (X)"),
    ("CVR Energy, Inc.", "CVR Energy (X)"), ("Company", "Company (X)"), ("X", "X"), ("Liberty All-Star Equity Fund", "Liberty All-Star Equity Fund (X)")])
def test_people_read_names_not_symbols(monkeypatch, name, shown):
    monkeypatch.setattr(market, "name", lambda s: name)
    assert market.called("X") == shown


def test_no_answer_about_a_name_is_not_remembered(monkeypatch):
    monkeypatch.setattr(market, "_down", [9, __import__("time").time()])
    monkeypatch.setattr(market, "name", lambda s: 1 / 0)
    assert market.called("WULF") == "WULF"
    monkeypatch.setattr(market, "_down", [0, 0.0])
    monkeypatch.setattr(market, "name", lambda s: "TeraWulf Inc.")
    assert market.called("WULF") == "TeraWulf (WULF)"


def test_a_sentence_is_never_cut_in_the_middle_of_a_remark():
    from tradebot import page
    long = "US shares down 50% or more in 2026 do better than all other US shares by 1% or more from the opening of 29 December to the close of 8 January (this reason is shared by five trades and judged once)"
    assert page._half(long) == "US shares down 50% or more in 2026 do better than all other US shares by 1% or more from the opening of 29 December to the close of 8 January ..."
    assert page._half("The board (all nine) says yes.") == "the board (all nine) says yes."
    assert [page._half(x) for x in ("A.P. Moller cuts", "Will it?", 'It says "yes."', "https://x.com/a ", "It is over...")] == ["A.P. Moller cuts.", "Will it?", 'it says "yes."', "", "it is over..."]
    assert page._t("word " * 50, 30) == "word word word word word word ..."


def test_a_bet_called_off_at_the_opening_does_not_vanish_without_a_word(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(market, "called", lambda s: f"Name of {s}")
    with db.session() as s:
        s.add(db.Thesis(id=90, ticker="3317.HK", driver="d", mechanism="", direction="short", probability=.5, expected_move_pct=5, horizon_days=10, tier="small"))
        s.add(db.Proposal(thesis_id=90, symbol="3317.HK", side="sell", qty=1, entry_ref_price=1, notional=100, state="canceled", client_order_id="gone", note="borrowing costs 140% a year by now, the rule allows 100%"))
        s.add(db.Proposal(symbol="OLD", side="buy", qty=1, entry_ref_price=1, notional=100, state="canceled", client_order_id="old", note="x", created_at=db.utcnow() - db.dt.timedelta(days=9)))
    got = page.build()
    for text in (got["README.md"], got[page.MORE]):
        assert "Called off: **Name of 3317.HK**, that it falls. Why: borrowing costs 140% a year by now, the rule allows 100%" in text and "OLD" not in text
    assert "called off at the opening" in got[page.MORE]


def test_one_line_for_each_company_and_the_real_reason_in_plain_words(world, monkeypatch):  # noqa: F811
    """On 29 December 2026 the page said "Why: its idea was dropped" three times, and one company stood there twice."""
    monkeypatch.setattr(market, "called", lambda s: f"Name of {s}")
    with db.session() as s:
        put = lambda i, tk, note, side="sell", state="canceled": s.add(db.Proposal(thesis_id=i, symbol=tk, side=side, qty=1, entry_ref_price=1, notional=100, state=state, client_order_id=f"c{i}", note=note))
        for i, tk in ((90, "3317.HK"), (91, "3317.HK"), (92, "DGXX"), (93, "CCOI"), (94, "NEW"), (95, "NEW")):
            s.add(db.Thesis(id=i, ticker=tk, driver="d", mechanism="", direction="short", probability=.5, expected_move_pct=5, horizon_days=10, tier="small"))
        put(90, "3317.HK", "its idea was dropped")
        put(91, "3317.HK", "cannot be borrowed: 0 shares available at Interactive Brokers")
        put(92, "DGXX", "its idea was dropped meanwhile", "buy")
        put(93, "CCOI", "its idea was dropped")
        put(94, "NEW", "price moved")
        s.add(db.Thesis(id=96, ticker="FEW", driver="d", mechanism="", direction="short", probability=.5, expected_move_pct=5, horizon_days=10, tier="small"))
        put(96, "FEW", "only 1,200 shares to borrow by now, the rule asks for 10,000")
        put(95, "NEW", "", state="filled")
        for i, why in ((90, "replaced"), (92, "The contracts start in June, not in January.")):
            db.log_decision(s, "thesis_killed", i, reason=why)
    text = page.build()["README.md"]
    lines = [x for x in text.splitlines() if x.startswith(("- Called off", "- Dropped by us"))]
    assert lines == ["- Called off: **Name of FEW**, that it falls. Why: too few of its shares were lent that day, and only borrowed shares can be bet on a fall",
                     "- Dropped by us: **Name of DGXX**, that it rises. Why: the contracts start in June, not in January.",
                     "- Called off: **Name of 3317.HK**, that it falls. Why: nobody lent its shares that day, and only borrowed shares can be bet on a fall"]
