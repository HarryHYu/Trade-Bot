import json

import pytest

from tradebot import db, execution, inbox, risk  # noqa: F401  (loaded before a test puts other settings in place, or they would keep those)


def _good(**over):
    d = {"ticker": "osur", "security_type": "diagnostics", "direction": "long", "driver": "d", "mechanism": "m",
         "probability": 0.6, "expected_move_pct": 20, "horizon_days": 14, "tier": "standard",
         "checks": [{"name": n, "verdict": "pass", "reasoning": ""} for n in
                    ["real_and_size", "noticed", "transmission", "reversal", "override", "reaction"]],
         "monitor": [], "summary": "s",
         "diligence": {k: "x" for k in ["filings_reviewed", "earnings_quality", "product_scope", "buyer_channel",
                                        "materiality", "competition", "consensus_and_guidance"]} | {"unverified": []}}
    return d | over


def test_inbox_import_caps_and_dedupes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    db.init_db(f"sqlite:///{tmp_path}/i.db")
    monkeypatch.setattr("tradebot.telegram.send", lambda *a, **k: None)
    (tmp_path / "inbox").mkdir()
    (tmp_path / "inbox" / "a.json").write_text(json.dumps(_good()))
    (tmp_path / "inbox" / "b.json").write_text(json.dumps(_good(tier="big", diligence=_good()["diligence"] | {"unverified": ["buyer_channel"]})))
    (tmp_path / "inbox" / "bad.json").write_text("{not json")
    ids = inbox.import_inbox()
    assert len(ids) == 2
    with db.session() as s:
        tiers = sorted(s.get(db.Thesis, i).tier for i in ids)
    assert tiers == ["small", "standard"]   # session's 'big' was capped: unverified diligence
    assert inbox.import_inbox() == []        # never re-imported


def test_one_broken_file_does_not_stop_the_next(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    db.init_db(f"sqlite:///{tmp_path}/i2.db")
    said = []
    monkeypatch.setattr("tradebot.telegram.send", lambda text, **k: said.append(text))
    monkeypatch.setattr("tradebot.sources.add", lambda *a, **k: 1 / 0)          # and what is filed around a thesis does not cost the thesis
    (tmp_path / "inbox").mkdir()
    for name, body in (("a", _good(tier="huge")), ("b", ["a", "list"]), ("c", _good(checks=5)), ("d", _good(monitor=["https://x.example"])), ("e", _good())):
        (tmp_path / "inbox" / f"{name}.json").write_text(json.dumps(body))
    assert len(inbox.import_inbox()) == 2 and len(said) == 3
    assert inbox.import_inbox() == [] and len(said) == 3


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    db.init_db(f"sqlite:///{tmp_path}/i3.db")
    said = []
    monkeypatch.setattr("tradebot.telegram.send", lambda text, **k: said.append(text))
    monkeypatch.setattr("tradebot.telegram.send_later", lambda text, topic=None: said.append(text))
    (tmp_path / "inbox").mkdir()

    def put(name, body):
        (tmp_path / "inbox" / f"{name}.json").write_text(json.dumps(body))
        return inbox.import_inbox()
    return put, said


def test_an_idea_thrown_away_twice_in_a_night_counts_once(box, monkeypatch):
    from tradebot import ledger
    monkeypatch.setattr(ledger, "last_close", lambda t: ("2026-12-24", 26.5))
    put, _ = box
    one = {"ticker": "IONS", "direction": "long", "idea": "a payment", "reason": "a swap"}
    put("a", {"rejected": [one]})
    put("b", {"rejected": [one | {"reason": "checked again"}, one | {"direction": "short"}]})
    assert [(r["ticker"], r["implied"]) for r in ledger.load("leads")] == [("IONS", "long"), ("IONS", "short")]


def test_an_idea_brings_its_worst_price_its_exits_and_its_triggers(box):
    put, _ = box
    trig = {"kind": "price", "direction": "short", "op": "close_below", "level": 9.5, "description": "breaks the floor"}
    [tid] = put("a", _good(entry_limit=12.5, time_stop_days=6, exits={"stop_pct": 9, "target_r_min": 2}, triggers=[trig]))
    with db.session() as s:
        m = s.get(db.Thesis, tid).meta
        o = s.scalars(db.select(db.ArmedOrder)).one()
    assert (m["source"], m["entry_limit"], m["time_stop_days"], m["exits"]) == ("claude_code", 12.5, 6, {"stop_pct": 9.0, "target_r_min": 2.0})
    assert (o.thesis_id, o.ticker, o.direction, o.level) == (tid, "OSUR", "short", 9.5)


def test_a_short_names_the_most_a_loan_may_cost(box):
    put, _ = box
    [tid] = put("a", _good(direction="short", max_borrow_fee_pct=10))
    with db.session() as s:
        assert s.get(db.Thesis, tid).meta["max_borrow_fee_pct"] == 10


def test_a_case_the_bot_missed_gets_the_size_of_its_rule(box, monkeypatch):
    import pathlib

    import yaml
    from tradebot import config
    real = yaml.safe_load((pathlib.Path(__file__).parent.parent / "config" / "strategy.yaml").read_text())
    monkeypatch.setattr(config, "load_yaml", lambda name: real)
    put, _ = box
    rule = real["hk_unlock"]
    [tid] = put("a", _good(direction="short", tier="small", rule="hk_unlock", exits={"target_r_min": 2}))
    with db.session() as s:
        m = s.get(db.Thesis, tid).meta
    assert m["rule"] == "hk_unlock" and m["max_borrow_fee_pct"] == rule["max_borrow_fee_pct"] and m["exits"] == rule["exits"] | {"target_r_min": 2.0}
    assert m["time_stop_days"] == rule["sessions"]                                          # and it is held as long as the rule was tested
    [tid] = put("c", _good(ticker="MSFT", direction="short", tier="small", rule="hk_unlock", time_stop_days=6))
    with db.session() as s:
        assert s.get(db.Thesis, tid).meta["time_stop_days"] == 6
    assert put("b", _good(ticker="AAPL", direction="short", rule="doubled")) == []          # that rule only watches
    assert put("d", _good(ticker="AAPL", rule="hk_unlock")) == [] and put("e", _good(ticker="AAPL", direction="short", rule="insiders")) == []          # the other way round it was never tested


@pytest.mark.parametrize("wrong", [{"entry_limit": -1}, {"entry_limit": "cheap"}, {"time_stop_days": 90}, {"exits": {"stop_pct": 0}}, {"exits": {"risk_multiplier": 3}}, {"max_borrow_fee_pct": 10}, {"max_borrow_fee_pct": 0, "direction": "short"}, {"rule": "a hunch"}, {"rule": "doubled", "direction": "short"}, {"rule": ["hk_unlock"]},
                                   {"triggers": [{"kind": "price"}]}, {"close": "NVDA", "reason": "never held"}, {"close": "OSUR"}])
def test_a_mistake_in_the_plan_opens_nothing_and_is_said(box, wrong):
    put, said = box
    assert put("a", wrong if "close" in wrong else _good(**wrong)) == [] and len(said) == 1 and "invalid" in said[0]


def test_a_close_file_drops_every_open_idea_on_that_stock(box):
    put, said = box
    ids = put("a", _good()) + put("b", _good(ticker="AAPL"))
    assert put("c", {"close": "osur", "reason": "the order went to a rival"}) == []
    with db.session() as s:
        assert [s.get(db.Thesis, i).status for i in ids] == ["killed", "open"]
    assert said == ["DROPPED OSUR: the order went to a rival"] and put("c", {}) == []


def test_a_better_idea_takes_the_place_of_a_waiting_order(box):
    put, _ = box
    [old] = put("a", _good())
    with db.session() as s:
        for n, state in enumerate(("approved", "filled")):
            s.add(db.Proposal(thesis_id=old, symbol="OSUR", side="buy", qty=1, entry_ref_price=10, notional=10, client_order_id=f"t{n}", state=state))
    put("b", {"close": "OSUR", "reason": "handed over again with the size of its rule"})
    with db.session() as s:
        assert [p.state for p in s.scalars(db.select(db.Proposal).order_by(db.Proposal.id))] == ["canceled", "filled"]       # what is bought is sold by the next pass


def test_what_was_thrown_away_is_followed_on_paper(box, monkeypatch):
    put, said = box
    from tradebot import ledger
    rows = []
    monkeypatch.setattr(ledger, "reject", lambda *a, **k: rows.append(a) or {"id": 1})
    one = {"ticker": "hubg", "direction": "short", "idea": "the auditor left", "reason": "already fell 12%"}
    assert put("r", {"rejected": [one, one | {"ticker": "EXEL"}]}) == [] and said == []
    assert rows == [("HUBG", "short", "claude_code", "already fell 12%", "the auditor left"), ("EXEL", "short", "claude_code", "already fell 12%", "the auditor left")]
    assert put("s", {"rejected": [one, {"ticker": "X"}]}) == [] and len(said) == 1 and len(rows) == 2       # a mistake: nothing of the file counts


def test_a_find_read_by_hand_is_not_paid_for_again(box, monkeypatch):
    put, said = box
    from tradebot import db, ledger
    monkeypatch.setattr(ledger, "reject", lambda *a, **k: {"id": 1})
    with db.session() as s:
        for i, state in ((1, "ready"), (2, "read"), (3, "new"), (4, "ready"), (5, "ready")):
            s.add(db.Card(id=i, ticker=f"T{i}", status=state, result="the readers said no" if state == "read" else "", boxes={"what": "w"}))
    one = {"direction": "short", "idea": "i", "reason": "in the price"}
    put("cards", {"rejected": [one | {"ticker": f"T{i}", "card": i} for i in (1, 2, 3, 99)] + [one | {"ticker": "T5"}]})
    with db.session() as s:
        assert [(s.get(db.Card, i).status, s.get(db.Card, i).result) for i in (1, 2, 3, 4)] == [
            ("read", "read by hand: in the price"), ("read", "the readers said no"), ("read", "read by hand: in the price"), ("ready", "")]
        assert s.scalars(db.select(db.Decision).where(db.Decision.ref == "cards.json")).one().payload["cards"] == 2
    put("seen", {"read": [{"card": 5, "why": "no amount, no day"}, {"card": 2, "why": "again"}]})
    with db.session() as s:
        assert s.get(db.Card, 5).result == "read by hand: no amount, no day" and s.get(db.Card, 2).result == "the readers said no"
    made = put("idea", _good(card=4))
    with db.session() as s:
        assert s.get(db.Card, 4).status == "read" and s.get(db.Card, 4).result.startswith(f"read by hand: taken up as idea {made[0]}")
    assert said == []


def test_a_file_waits_for_its_moment_and_is_void_after_its_last(box, monkeypatch):
    import datetime as dt
    put, said = box
    clock = [dt.datetime(2026, 12, 29, 5, 0)]
    monkeypatch.setattr(inbox, "utcnow", lambda: clock[0])
    when = {"not_before": "2026-12-29T13:05+08:00", "enter_by": "2026-12-29T05:30Z"}         # Taipei and UTC
    assert put("a", _good(**when)) == [] and put("b", _good(ticker="LATE", **when)) == [] and said == []
    clock[0] = dt.datetime(2026, 12, 29, 5, 6)
    (inbox.INBOX / "b.json").rename(inbox.INBOX / "b.off")
    assert len(inbox.import_inbox()) == 1
    clock[0] = dt.datetime(2026, 12, 29, 5, 31)
    (inbox.INBOX / "b.off").rename(inbox.INBOX / "b.json")
    assert inbox.import_inbox() == [] and len(said) == 1 and "too late" in said[0]
    assert put("c", {"close": "OSUR", "reason": "its days are over", "not_before": "2027-01-04T05:05Z"}) == [] and len(said) == 1
    clock[0] = dt.datetime(2027, 1, 4, 5, 6)
    assert inbox.import_inbox() == [] and said[1] == "DROPPED OSUR: its days are over"
    assert put("d", _good(not_before="2026-12-29T05:05")) == [] and "time zone" in said[2]


def test_an_open_idea_gets_a_reason_that_can_be_judged_on_its_day(box, monkeypatch):
    from tradebot import ledger
    put, sent = box
    monkeypatch.setattr(ledger, "last_close", lambda t: ("2026-12-24", 10.0))
    [tid] = put("a", _good())
    said = dict(ticker="osur", should="Quidel files a higher bid for the company with the SEC", by="2027-01-20", p=.4)
    n = len(sent)
    put("b", {"promise": [said, said | {"ticker": "NOTHERE"}]})
    put("c", {"promise": [said | {"should": "It closes above $130"}]})
    assert len(sent) == n + 2 and not any(l.get("should") for l in ledger.load("leads"))                    # one mistake and nothing of the file counts
    put("d", {"promise": [said]})
    [lead] = [l for l in ledger.load("leads") if l.get("thesis_id") == tid]
    assert (lead["by"], lead["p_happens"]) == ("2027-01-20", .4) and "Quidel" in lead["should"]
    with db.session() as s:
        assert s.get(db.Thesis, tid).meta["claim"]["should"] == lead["should"]
    assert ledger.due("2027-01-19") == [] and [l["ticker"] for l in ledger.due("2027-01-20")] == ["OSUR"]
    ledger.judge(lead["id"], "right_reason", "played_out", "driver", "It did", when="2027-01-20")
    assert ledger.due("2027-01-21") == [] and "40% expected on average, 100% came (1 ideas)" in ledger.thesis_summary("2027-01-21")


def test_the_checker_refuses_the_promises_the_bot_refuses():
    from pathlib import Path
    good = {"ticker": "xyz", "should": "Engine names its own candidates for the board", "by": "2027-01-20", "p": .35}
    assert inbox._said({"promise": [good]}) == [("XYZ", {"should": good["should"], "by": "2027-01-20", "p_happens": .35})]
    with pytest.raises(ValueError, match="XYZ: needs a chance"):
        inbox._said({"promise": [good, good | {"should": "The share closes above $12"}]})
    assert "inbox._said" in (Path(__file__).parent.parent / "scripts" / "check_inbox.py").read_text()
