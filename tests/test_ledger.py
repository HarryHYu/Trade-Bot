import datetime as dt

import pytest

from tradebot import ledger, market

BARS = (("2026-11-02", 10, 10.5, 9.8, 10.2), ("2026-11-03", 10.2, 10.4, 8.9, 9.0), ("2026-11-04", 9.0, 9.5, 8.8, 9.2))


def _setup(tmp_path, monkeypatch, bars=BARS):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ledger, "history", lambda s: bars)


def test_stop_is_applied_from_daily_bars(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    t = ledger.open_trade("XYZ", "long", entry=10, stop=9.5, target=12, opened="2026-11-01")
    events = ledger.check(today="2026-11-04")
    rows = ledger.load("trades")
    assert rows[0]["exit_reason"] == "stop" and rows[0]["exit"] == 9.5 and rows[0]["closed"] == "2026-11-03"
    assert t["id"] in events[0]


def test_short_target_and_exit_by(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    ledger.open_trade("XYZ", "short", entry=10.2, stop=11, target=9.0, opened="2026-11-01")
    ledger.open_trade("XYZ", "long", entry=10, opened="2026-11-01", exit_by="2026-11-02")
    ledger.check(today="2026-11-04")
    a, b = ledger.load("trades")
    assert a["exit_reason"] == "target" and a["exit"] == 9.0
    assert b["exit_reason"] == "exit_by" and b["exit"] == 10.2


def test_predictions_score_ranges_directions_and_probabilities(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    r = ledger.predict("X", "bookings", "range", "2026-11-01", low=1600, high=1680, point=1640, consensus=1630)
    d = ledger.predict("Oil", "falls", "direction", "2026-11-06", direction="down")
    p = ledger.predict("SPX", "10% drop", "probability", "2027-02-13", probability=0.3)
    assert ledger.resolve(r["id"], actual=1697)["score"] == {"hit": False, "error_pct": 3.48, "beat_consensus_call": True}
    assert ledger.resolve(d["id"], outcome="down")["score"]["hit"] is True
    assert ledger.resolve(p["id"], outcome="no")["score"]["brier"] == 0.09


def test_report_scores_leads_against_benchmark(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    ledger.add_lead("XYZ", "avoid", "2026-11-02", "lottery", ref=10.2)
    ledger.open_trade("XYZ", "long", entry=10, opened="2026-11-02")
    text = ledger.report(today="2026-11-04", chart=False)
    assert "Directional leads" in text and "| L1 |" in text and "Paper equity" in text


def test_earnings_calls_are_recorded_and_scored(tmp_path, monkeypatch):
    from tradebot import db, recorder
    _setup(tmp_path, monkeypatch)
    db.init_db(f"sqlite:///{tmp_path}/e.db")
    with db.session() as s:
        p = db.Prediction(ticker="RBLX", event="earnings", event_date=dt.date(2026, 10, 29), stage="predicted",
                          payload={"kpis": [{"name": "bookings", "ours_low": 1600, "ours_mid": 1640, "ours_high": 1680,
                                             "consensus": 1630}], "expected_reaction_pct": -5})
        s.add(p)
        s.flush()
        pid = p.id
    recorder.on_earnings_call(pid)
    assert len(ledger.load("predictions")) == 2
    with db.session() as s:
        s.get(db.Prediction, pid).actual = {"kpis": {"bookings": 1697}, "reaction_pct": -17.0}
    recorder.on_earnings_scored(pid)
    rows = {r["kpi"]: r for r in ledger.load("predictions")}
    assert rows["bookings"]["score"]["hit"] is False and rows["_reaction"]["score"]["hit"] is True


def test_auto_resolve_price_conditions(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)   # closes 10.2, 9.0, 9.2 on Nov 2-4
    a = ledger.predict("XYZ", "drops below 9.5", "probability", "2026-12-31", made="2026-11-01", probability=0.3,
                       auto={"symbol": "XYZ", "op": "close_below", "level": 9.5, "mode": "any"})
    b = ledger.predict("XYZ", "above 11 on Nov 4", "probability", "2026-11-04", made="2026-11-01", probability=0.2,
                       auto={"symbol": "XYZ", "op": "close_above", "level": 11, "mode": "on"})
    c = ledger.predict("XYZ", "up 10% by Dec", "probability", "2026-12-31", made="2026-11-01", probability=0.5,
                       auto={"symbol": "XYZ", "op": "move_pct_ge", "level": 10, "ref": 10, "mode": "any"})
    assert sorted(ledger.auto_resolve(today="2026-11-05")) == sorted([a["id"], b["id"]])
    rows = {r["id"]: r for r in ledger.load("predictions")}
    assert rows[a["id"]]["outcome"] == "yes" and rows[a["id"]]["resolved"] == "2026-11-03"
    assert rows[b["id"]]["outcome"] == "no" and rows[c["id"]]["status"] == "open"


def test_judged_calls_rank_by_reasoning_not_just_price(tmp_path, monkeypatch):
    rising = tuple((f"2026-10-{d:02d}", 100, 101, 99, 100 + (d % 2) * 0.5) for d in range(1, 31)) + \
             tuple((f"2026-11-{d:02d}", 120, 121, 119, 120) for d in range(1, 5))
    _setup(tmp_path, monkeypatch, bars=rising)
    a = ledger.add_lead("AAA", "rejected", "2026-10-30", "idea a", ref=100, implied="long", stage="sonnet", reason="priced in")
    b = ledger.add_lead("BBB", "rejected", "2026-10-30", "idea b", ref=100, implied="long", stage="sonnet", reason="no data")
    ledger.judge(a["id"], "signal_missed", "played_out", "driver", "the report confirmed it", 0.8)
    ledger.judge(b["id"], "unrelated", "failed", "other_news", "takeover rumour, nothing to do with the idea")
    lines = ledger.biggest_calls(today="2026-11-04", n=2)
    assert lines[0].startswith("  SIGNAL_MISSED AAA") and "UNRELATED BBB" in lines[1]


def test_judgement_files_the_real_cause_in_the_movers_bank(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    lead = ledger.add_lead("XYZ", "avoid", "2026-11-02", "rebound fading", ref=10.2)
    ledger.judge(lead["id"], "lucky", "failed", "other_news", "fell, but not for our reason",
                 actual_driver="Short report on Nov 3 alleging channel stuffing", driver_type="fraud_or_short_report",
                 early_signs="Receivables up 40% q/q in the 10-Q; short interest doubled", look_for="receivables outrunning revenue",
                 sources=["https://example.com/short"])
    text = (tmp_path / "knowledge" / "movers" / "fraud_or_short_report.md").read_text()
    assert "Short report on Nov 3" in text and "receivables outrunning revenue" in text
    assert "receivables outrunning revenue" in ledger.movers_digest()
    ledger.judge(lead["id"], "lucky", "failed", "other_news", "re-judged", actual_driver="Updated cause",
                 driver_type="fraud_or_short_report", look_for="x")
    text = (tmp_path / "knowledge" / "movers" / "fraud_or_short_report.md").read_text()
    assert text.count("## XYZ from 2026-11-02") == 1 and "Updated cause" in text
    f = tmp_path / "knowledge" / "movers" / "fraud_or_short_report.md"
    f.write_text(text + "- For the models: receivables that grow faster than sales\n\n## ZZZ from 2026-11-05: +5%\n- For the models: another company's line\n")
    ledger.judge(lead["id"], "lucky", "failed", "other_news", "again", actual_driver="Third cause", driver_type="fraud_or_short_report", look_for="y")
    text = f.read_text()
    assert "Updated cause" not in text and text.count("receivables that grow faster than sales") == 1 and text.count("another company's line") == 1
    assert "receivables that grow faster than sales" in ledger.movers_digest()


def test_a_fixed_rule_counts_a_stock_once_in_ten_sessions(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    add = lambda day, src: ledger.add_lead("XYZ", "rejected", day, "doubled", ref=22.0, implied="short", source=src, stage=src)["id"]
    first = add("2026-11-02", "doubled")
    assert add("2026-11-06", "doubled") == add("2026-11-13", "doubled") == first != add("2026-11-16", "doubled")      # the tenth session after it
    assert add("2026-11-02", "haiku") != add("2026-11-06", "haiku")


def test_the_models_get_the_sorted_lesson_and_not_the_note_on_the_single_case(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    d = tmp_path / "knowledge" / "movers"
    d.mkdir(parents=True)
    (d / "trial_data.md").write_text(
        "# Movers: trial data\nReal causes.\n"
        "\n## AAA from 2026-11-01: +50%\n- Look for next time: AAA's call on 8 Dec\n- For the models: the date of the results call, in the 8-K: it fixes the day, not the direction\n- Our call: none\n"
        "\n## BBB from 2026-11-02: +50%\n- Look for next time: BBB before 18 Dec\n- For the models: -\n"
        "\n## CCC from 2026-11-03: +50%\n- Look for next time: not sorted yet\n")
    assert ledger.movers_digest() == "trial data: the date of the results call, in the 8-K: it fixes the day, not the direction | not sorted yet"


def test_thesis_accuracy_counts_reasons_not_prices(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    a = ledger.add_lead("XYZ", "long", "2026-11-02", "game hit", ref=10.2)
    b = ledger.add_lead("XYZ", "short", "2026-11-02", "costs rise", ref=10.2)
    ledger.judge(a["id"], "unlucky", "played_out", "other_news", "hit confirmed, sold the news",
                 external_factor="positioning: already priced")
    ledger.judge(b["id"], "lucky", "failed", "other_news", "fell on a short report, costs fell")
    s = ledger.thesis_summary(today="2026-11-04")
    assert "1/2 of the ideas we kept" in s and "external factor): 1" in s
    assert "positioning: already priced" in (tmp_path / "knowledge" / "external_factors.md").read_text()


def test_old_news_is_not_a_reason_of_ours_that_came_true():
    j = lambda signal, notes: dict(verdict="right_reason", signal=signal, notes=notes)
    assert ledger.came_true(j("played_out", "[right] the order came on 3 December")) and ledger.came_true(j("failed", "")) is False
    old = j("played_out", "[right but already priced] the filing said so the day before")
    assert ledger.came_true(old) is None and ledger.said_nothing(old) and ledger.said_nothing(j("unclear", "[no real reason] repeats the headline")) and not ledger.said_nothing(j("unclear", "due in March"))


def _yahoo(monkeypatch, at, days, offset=0, live=None):
    """Yahoo's daily chart as fetched at that moment: `days` maps an opening time (UTC) to a close; the last close is `live` while the session runs."""
    now = dt.datetime.fromisoformat(at).replace(tzinfo=dt.UTC)
    rows = [(dt.datetime.fromisoformat(d).replace(tzinfo=dt.UTC).timestamp(), c) for d, c in days.items()]
    rows = [r for r in rows if r[0] <= now.timestamp()]
    if live:
        rows[-1] = (rows[-1][0], live)
    c = [x for _, x in rows]
    monkeypatch.setattr(ledger, "_hist_cache", {})
    monkeypatch.setattr(ledger.time, "time", now.timestamp)
    monkeypatch.setattr(ledger, "_today", lambda: now.date().isoformat())
    monkeypatch.setattr(market, "chart", lambda *a, **k: {"meta": {"gmtoffset": offset}, "timestamp": [int(t) for t, _ in rows],
                                                          "indicators": {"quote": [{k: list(c) for k in ("open", "high", "low", "close", "volume")}]}})


NY = {"2026-12-22T14:30": 100, "2026-12-23T14:30": 100, "2026-12-24T14:30": 101, "2026-12-28T14:30": 120}


def _six_percent(until):
    return ledger.predict("X", "rises 6%", "probability", until, probability=.5, auto={"symbol": "X", "op": "move_pct_ge", "level": 6, "ref": 100, "mode": "any"})


def test_a_price_in_the_middle_of_a_session_settles_nothing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _yahoo(monkeypatch, "2026-12-24T07:30", NY)
    _six_percent("2026-12-24"), _six_percent("2026-12-28")
    _yahoo(monkeypatch, "2026-12-24T17:05", NY, live=107)
    assert ledger.auto_resolve() == []
    _yahoo(monkeypatch, "2026-12-24T22:05", NY)                                     # closed early at 18:00 with +1%: that session is over, the day is not
    assert ledger.auto_resolve() == []
    _yahoo(monkeypatch, "2026-12-25T01:05", NY)
    assert ledger.auto_resolve() == ["P1"] and ledger.load("predictions")[0]["outcome"] == "no"
    _yahoo(monkeypatch, "2026-12-28T01:05", NY)
    assert ledger.auto_resolve() == []                                              # its last session has not even begun
    _yahoo(monkeypatch, "2026-12-28T21:20", NY)
    assert ledger.auto_resolve() == ["P2"] and ledger.load("predictions")[1]["outcome"] == "yes"


@pytest.mark.parametrize("symbol, at, offset, opens, n", [
    ("BHP.AX", "2026-12-23T23:30", 39600, "2026-12-23T23:00", 1), ("^AXJO", "2026-12-24T01:05", 39600, "2026-12-23T23:00", 1), ("BHP.AX", "2026-12-24T07:05", 39600, "2026-12-23T23:00", 2),
    ("^FTSE", "2026-12-23T13:05", 0, "2026-12-23T08:00", 1), ("VOD.L", "2026-12-23T19:05", 0, "2026-12-23T08:00", 2), ("7203.T", "2026-12-23T01:05", 32400, "2026-12-23T00:00", 1)])
def test_sessions_are_told_apart_on_every_exchange(monkeypatch, symbol, at, offset, opens, n):
    day = dt.datetime.fromisoformat(opens)
    _yahoo(monkeypatch, at, {(day - dt.timedelta(days=1)).isoformat(): 1, opens: 2}, offset)
    assert len(ledger.finished(symbol)) == n and len(ledger.history(symbol)) == 2
    assert ledger.history(symbol)[-1][0] == (day + dt.timedelta(seconds=offset)).date().isoformat()      # the date over there


def test_a_split_does_not_settle_a_prediction_or_score_an_idea(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _yahoo(monkeypatch, "2026-12-23T07:30", NY)
    _six_percent("2026-12-28")
    ledger.add_lead("X", "long", "2026-12-23", "idea", ref=100)
    _yahoo(monkeypatch, "2026-12-24T22:05", {k: 10 * v for k, v in NY.items()})      # 1 for 10: Yahoo restates the past
    assert ledger.auto_resolve() == [] and ledger._lead_score(ledger.load("leads")[0], "2026-12-24")["move"] == pytest.approx(.01)


def test_an_idea_is_measured_from_the_price_it_was_flagged_at(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    days = NY | {"2026-12-24T14:30": 140}
    _yahoo(monkeypatch, "2026-12-24T07:40", days)
    ledger.reject("X", "long", "haiku", "below bar", "takeover talk")
    _yahoo(monkeypatch, "2026-12-24T15:00", days, live=125)                          # and one in the middle of the session
    ledger.reject("Y", "long", "haiku", "below bar", "takeover talk")
    _yahoo(monkeypatch, "2026-12-24T22:05", days)
    monkeypatch.setattr(ledger, "close_on", lambda s, day, real=ledger.close_on: 100 if s == "SPY" else real(s, day))
    x, y = (ledger._lead_score(r | {"base": r["base"] | {"bench": 100}}, "2026-12-24") for r in ledger.load("leads"))
    assert x["edge"] == pytest.approx(-.4) and y["edge"] == pytest.approx(-.12)
    old = {k: v for k, v in ledger.load("leads")[0].items() if k != "base"}
    assert ledger._lead_score(old, "2026-12-24")["move"] == 0                        # rows from before keep the old measure


def test_a_stock_that_left_yahoo_does_not_cost_the_report(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ledger, "history", lambda s: BARS if s != "GONE" else (_ for _ in ()).throw(LookupError("unknown symbol")))
    ledger.open_trade("GONE", "short", entry=10, opened="2026-11-02")
    ledger.open_trade("GONE", "short", entry=10, opened="2026-11-02", managed_by="bot")
    ledger.close_trade("T2", 8, "no_price", "2026-11-03")
    ledger.open_trade("XYZ", "long", entry=10, stop=9.5, opened="2026-11-01")
    assert ledger.check("2026-11-04") == ["T1 GONE NOT checked: no price", "T3 XYZ closed 2026-11-03 at 9.5 (stop), -5.0%"]
    text = ledger.report("2026-11-04")
    assert "**No price from Yahoo for:** GONE" in text and "| T1 | GONE | short | 2026-11-02 | 10 | open | 10 |" in text and "8 | +20.0%" in text
    assert (tmp_path / "ledger" / "equity.png").exists()


def test_prices_are_never_asked_for_while_the_ledger_is_locked(tmp_path, monkeypatch):
    asked = []
    _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(ledger, "history", lambda s: asked.append(ledger.LOCK._is_owned()) or BARS)
    ledger.open_trade("XYZ", "long", stop=9.5, opened="2026-11-02")
    ledger.open_trade("XYZ", "long", opened="2026-11-02")
    ledger.close_trade("T2")
    lead = ledger.add_lead("XYZ", "avoid", ledger._today(), "idea")
    ledger.predict("X", "q", "probability", "2027-01-05", probability=.5, auto={"symbol": "XYZ", "op": "close_below", "level": 1})
    ledger.judge(lead["id"], "lucky", "failed", "other_news", "n", actual_driver="d", external_factor="e")
    for step in (ledger.check, ledger.auto_resolve, ledger.report):
        step()
    assert len(asked) > 10 and not any(asked)


def test_the_curve_is_the_account_after_costs_once_it_is_on_file(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    ledger.open_trade("XYZ", "long", entry=10, opened="2026-11-02")
    drawn = []
    monkeypatch.setattr(ledger, "_draw", lambda curve, label, missing: drawn.append((label, curve)))
    ledger.report("2026-11-04")
    ledger.note_equity("2026-11-03", 9980, ("2026-11-01", 10000))
    ledger.note_equity("2026-11-04", 9950.123, ("2026-11-01", 10000))
    ledger.note_equity("2026-11-04", 9960, ("2026-11-01", 10000))                    # a second time that day replaces the first
    text = ledger.report("2026-11-04")
    assert drawn[0][0] == "trades alone, before costs" and drawn[1] == ("paper account", [("2026-11-01", 10000), ("2026-11-03", 9980), ("2026-11-04", 9960)])
    assert "after commission, borrowing and the market hedge):** $9,960 from $10,000 on 2026-11-01 (-0.4%)" in text and "trades alone (before costs" in text


def test_a_thesis_becomes_a_prediction_in_calendar_days_but_not_a_readers_one(tmp_path, monkeypatch):
    from tradebot import db, recorder
    _setup(tmp_path, monkeypatch)
    db.init_db(f"sqlite:///{tmp_path}/t.db")
    with db.session() as s:
        for meta in ({}, {"source": "readers", "no_prediction": True}):
            s.add(db.Thesis(ticker="XYZ", driver="d", mechanism="m", direction="long", probability=.6, expected_move_pct=6, horizon_days=14, tier="small", meta=meta))
    recorder.on_thesis(1), recorder.on_thesis(2)
    p, = ledger.load("predictions")
    assert "within 14 days" in p["question"] and p["resolve_by"] == (dt.date.today() + dt.timedelta(days=14)).isoformat() and len(ledger.load("leads")) == 2


def test_an_idea_without_a_price_at_first_is_written_down_later_and_only_once(tmp_path, monkeypatch):
    from tradebot import db, recorder
    _setup(tmp_path, monkeypatch)
    db.init_db(f"sqlite:///{tmp_path}/t.db")
    monkeypatch.setattr(recorder, "_tries", {})
    now = db.utcnow()
    with db.session() as s:
        for tk, minutes in (("XYZ", 15), ("XYZ", 5), ("XYZ", 2000), ("NOT A TICKER", 15)):
            s.add(db.Thesis(ticker=tk, driver="d", mechanism="m", direction="long", probability=.6, expected_move_pct=6, horizon_days=14, tier="small",
                            opened_at=now - dt.timedelta(minutes=minutes)))
        s.flush()
        s.add(db.Proposal(thesis_id=1, symbol="XYZ", side="buy", qty=1, entry_ref_price=10, notional=10, state="filled", client_order_id="a", fill_price=10.0))
    whole = ledger.history
    monkeypatch.setattr(ledger, "history", lambda s: ())
    recorder.on_thesis(1)
    for _ in range(20):                                                   # Yahoo is away for hours
        recorder.catch_up()
    assert ledger.load("leads") == []
    monkeypatch.setattr(ledger, "history", lambda s: () if " " in s else whole(s))
    ledger.add_lead("XYZ", "rejected", ledger._today(), "i", ref=1.0, implied="long", source="risk", thesis_id=1)      # the refused order is not the idea
    for _ in range(9):
        recorder.catch_up()
    recorder.on_thesis(1)                                                 # the opener was only slow
    _, lead = ledger.load("leads")
    assert lead["thesis_id"] == 1 and lead["acted"] and len(ledger.load("predictions")) == 1


def test_a_bot_trade_is_compared_with_the_index_from_that_days_open(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    ledger.open_trade("XYZ", "long", entry=10.2, opened="2026-11-03", managed_by="bot")
    assert "| 9.2 | -9.8% | - | +0.0% |" in ledger.report("2026-11-04", chart=False)      # the index went from 10.2 at the open to 9.2 as well


def _sessions(n, start="2026-11-02"):
    d, out = dt.date.fromisoformat(start), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def test_an_idea_is_judged_by_its_ten_sessions_and_then_for_good(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    days = _sessions(70, "2026-08-03")
    old, late = days[40], days[-4]
    px = lambda i: 100 + (i - 40) if 40 < i <= 50 else 100 if i <= 40 else 20              # up 10% in ten sessions, then a crash
    book = {"UP": tuple((d, px(i), px(i), px(i), px(i)) for i, d in enumerate(days)), "SPY": tuple((d, 500, 500, 500, 500) for d in days)}
    book["GONE"] = tuple(r for r in book["UP"] if r[0] <= days[45])                          # taken over after five sessions, at 105
    monkeypatch.setattr(ledger, "history", lambda s: book[s])
    monkeypatch.setattr(ledger, "_today", lambda: days[-1])
    rows = [dict(id=f"L{i}", ticker=t, stance="long", flagged=f, idea="x", acted=False, ref=100, benchmark="SPY", source="opus")
            for i, (t, f) in enumerate((("UP", old), ("GONE", old), ("UP", late), ("NONE", old)))]
    ledger.save("leads", rows)
    assert [round(ledger._lead_score(r, days[-1])["edge"], 3) for r in rows[:2]] == [.1, .05]
    assert "2/2 right vs benchmark, average edge +7.5%, 2 stocks in 1 week (1 still running)" in ledger.source_summary()
    monkeypatch.setattr(ledger, "_hist_failed", {"GONE": 1.0})
    assert ledger.settle_ideas() == 1                       # not from an old copy of the prices
    monkeypatch.setattr(ledger, "_hist_failed", {})
    assert ledger.settle_ideas() == 1 and ledger.settle_ideas() == 0
    monkeypatch.setattr(ledger, "history", lambda s: book[s] if s in ("SPY",) else 1 / 0)
    assert "2/2 right vs benchmark, average edge +7.5%" in ledger.source_summary() and "**Directional leads:** 2/2" in ledger.report(chart=False)


def test_picks_are_compared_with_what_was_thrown_away(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    days = _sessions(30)
    end = {"P": 90, "R": 80, "SPY": 100}                    # picked shorts fall 10%, the ones thrown away 20%
    monkeypatch.setattr(ledger, "history", lambda s: tuple((d, *[100.0 if i < 5 else float(end[s[0] if s != "SPY" else s])] * 4) for i, d in enumerate(days)))
    monkeypatch.setattr(ledger, "_today", lambda: days[-1])
    lead = lambda t, stance, **k: dict(id=t, ticker=t, stance=stance, flagged=days[2], idea="x", acted=False, ref=100, benchmark="SPY", source="sonnet", **k)
    rows = [lead(f"P{i}", "watch_short") for i in range(20)] + [lead(f"R{i}", "rejected", implied="short", stage="sonnet") for i in range(20)]
    ledger.save("leads", rows[:-1] + [rows[0]])
    assert "does picking help" not in ledger.source_summary()          # nineteen are too few, and the same stock twice is one
    ledger.save("leads", rows)
    line = ledger.source_summary().splitlines()[-1]
    assert "shorts we picked: 20 stocks, 100% right, typical +10.0%" in line and "threw away: 20 stocks, 100% right, typical +20.0%" in line
    again = [lead(f"P{i}", "rejected", implied="short", stage="opus") | {"flagged": days[4 if i < 5 else 9]} for i in range(20)]       # Opus threw five of them out two days later
    more = [lead(f"P{i}", "watch_short") for i in range(20, 25)]
    ledger.save("leads", rows + more + again)
    line = ledger.source_summary().splitlines()[-1]
    assert "picked: 20 stocks" in line and "threw away: 25 stocks" in line            # each stock is in one group only
    ledger.save("leads", rows + more + [r | {"stage": "sonnet"} for r in again])       # Sonnet: we have these already
    line = ledger.source_summary().splitlines()[-1]
    assert "picked: 25 stocks" in line and "threw away: 20 stocks" in line


def test_an_idea_whose_stock_disappears_keeps_its_last_score(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    days, now = _sessions(40), [5]
    row = lambda i, p: (days[i], p, p, p, p)
    book = {"SPY": lambda: tuple(row(i, 100.0) for i in range(now[0])), "GONE": lambda: tuple(row(i, 100.0 if i < 3 else 130.0) for i in range(now[0])) if now[0] < 9 else 1 / 0,
            "NEVER": lambda: 1 / 0}
    monkeypatch.setattr(ledger, "history", lambda s: book[s]())
    monkeypatch.setattr(ledger, "_today", lambda: days[now[0] - 1])
    ledger.save("leads", [dict(id=t, ticker=t, stance="long", flagged=days[2], idea="x", acted=False, ref=100, benchmark="SPY", source="opus") for t in ("GONE", "NEVER")])
    says = [LookupError("no answer")]
    monkeypatch.setattr(market, "chart", lambda *a, **k: (_ for _ in ()).throw(says[0]))
    for n, want in ((8, 0), (12, 0), (30, 0)):
        now[0] = n
        assert ledger.settle_ideas() == want                 # Yahoo is down: that says nothing about the stock
    says[0] = market.Unknown("no such symbol")
    assert ledger.settle_ideas() == 1 and ledger.settle_ideas() == 0
    gone, never = ledger.load("leads")
    assert gone["final"]["lost"] and round(gone["final"]["edge"], 2) == .3 and "so_far" not in gone and "final" not in never
    text = ledger.source_summary()
    assert "1/1 right" in text and "1 older ideas not counted" in text


def test_the_index_must_have_closed_too_before_an_idea_is_settled(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    days = _sessions(20)
    bars = lambda n: tuple((d, 100, 100, 100, 100) for d in days[:n])
    book = {"XYZ": bars(13), "SPY": bars(12)}                # the index's history is from before the close
    monkeypatch.setattr(ledger, "history", lambda s: book[s])
    monkeypatch.setattr(ledger, "_today", lambda: days[12])
    ledger.save("leads", [dict(id="L1", ticker="XYZ", stance="long", flagged=days[2], idea="x", acted=False, ref=100, benchmark="SPY", source="opus")])
    assert ledger.settle_ideas() == 0
    book["SPY"] = bars(13)
    assert ledger.settle_ideas() == 1


def test_a_coin_is_measured_against_bitcoin():
    assert [ledger.benchmark_for(s) for s in ("LIT39125-USD", "BTC-USD", "3260.TWO", "CL=F", "NVDA", "BRK-B")] == ["BTC-USD", "SPY", "^TWII", "SPY", "SPY", "SPY"]


def test_a_second_trade_of_a_rule_gets_its_own_line(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    add = lambda day, tid: ledger.add_lead("XYZ", "avoid", day, "new shares", ref=22.0, source="new_shares", thesis_id=tid)["id"]
    first = add("2026-12-21", 1)
    assert add("2026-12-22", 1) == first and add("2026-12-29", 2) != first        # the first short is closed, the next filing opened another within two weeks


def test_a_dividend_is_part_of_what_a_share_made(tmp_path, monkeypatch):
    """It falls by the dividend on the day it pays: without it every payer looks like a loser, and a short like a winner."""
    monkeypatch.chdir(tmp_path)
    days = {"2026-12-22T01:30": 20, "2026-12-23T01:30": 20, "2026-12-24T01:30": 19, "2026-12-28T01:30": 19}
    _yahoo(monkeypatch, "2026-12-23T12:00", days, 28800)
    for tk, way in (("1234.HK", "long"), ("PAYS", "short")):
        ledger.reject(tk, way, "rule", "written down", "idea")
        ledger.open_trade(tk, way, entry=20, opened="2026-12-23")
        ledger.open_trade(tk, way, entry=20, opened="2026-12-24")                # too late for it
    _yahoo(monkeypatch, "2026-12-28T12:00", days, 28800)
    paid = {"events": {"dividends": {"1": {"date": int(dt.datetime(2026, 12, 24, 1, 30, tzinfo=dt.UTC).timestamp()), "amount": 1.0}}}}
    plain = market.chart
    monkeypatch.setattr(market, "chart", lambda s, **k: plain(s, **k) | (paid if not s.startswith("^") and s != "SPY" else {}))
    moves = [ledger._lead_score(r, "2026-12-28")["move"] for r in ledger.load("leads")]
    assert moves == [pytest.approx(-.005), pytest.approx(0)]                       # a tenth of it stays with the state in Hong Kong
    got = [ledger._ret(t, 19) for t in ledger.load("trades")]
    assert got == [pytest.approx(-.005), pytest.approx(-.05), pytest.approx(0), pytest.approx(.05)]
    t = ledger.close_trade("T1", 19, "time_stop", "2026-12-24")                   # sold on the morning it was cut off: still paid
    assert ledger._ret(t, 19) == pytest.approx(-.005) and ledger._ret(t, 20, "2026-12-23") == 0
