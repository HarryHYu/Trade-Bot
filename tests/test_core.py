from tradebot import brain, risk

ALL = ["real_and_size", "noticed", "transmission", "reversal", "override", "reaction"]


def _t(verdicts, p=0.7, move=25, unverified=()):
    return brain.ThesisOut(has_thesis=True, ticker="X", security_type="t", driver="d", mechanism="m",
                           direction="long", probability=p, expected_move_pct=move, horizon_days=30,
                           checks=[brain.Check(name=n, verdict=v, reasoning="") for n, v in zip(ALL, verdicts)],
                           catalysts=[], kill_criteria=[], hedge_idea="", situation_updates=[], summary="",
                           diligence=brain.Diligence(filings_reviewed="", earnings_quality="", product_scope="",
                                                     buyer_channel="", materiality="", competition="",
                                                     consensus_and_guidance="", unverified=list(unverified)))


def test_big_needs_every_check_to_pass():
    assert brain.tier_for(_t(["pass"] * 6)) == "big"
    assert brain.tier_for(_t(["pass"] * 5 + ["concern"])) != "big"


def test_any_failed_check_means_watch():
    assert brain.tier_for(_t(["pass"] * 5 + ["fail"])) == "watch"


def test_sizing_respects_risk_and_position_caps():
    bars = [dict(h=101, l=99, c=100) for _ in range(30)]
    sz = risk.size("standard", "long", 100, 100_000, bars, 15)
    assert sz.risk_usd <= 1000 + 1e-6
    assert sz.notional <= 15_000
    assert sz.stop < 100 < sz.take_profit


def test_small_account_uses_fractional_shares():
    bars = [dict(h=101, l=99, c=100) for _ in range(30)]
    sz = risk.size("standard", "long", 450, 300, bars, 15)
    assert sz is not None and sz.qty != int(sz.qty)
    assert sz.notional <= 300 * 0.30 + 1e-6


def test_small_account_blocks_shorts():
    v = risk.check_portfolio("RBLX", 50, 300, [], 0, "standard", "short")
    assert any("short" in x for x in v)


def test_earnings_tier_needs_edge_over_implied_move():
    from tradebot import earnings
    from tradebot.brain import Check
    checks = [Check(name=n, verdict="pass", reasoning="") for n in ALL]
    mk = lambda conf, move, stance="beat": earnings.EarningsCall(
        stance=stance, guidance="raise", kpis=[], eps_mid=None, eps_consensus=None,
        expected_reaction_pct=move, confidence=conf, checks=checks, trade_idea="", summary="")
    assert earnings._tier(mk(0.8, 25), 14) == "small"      # until our predictions have been checked against reports
    assert earnings._tier(mk(0.8, 10), 14) == "watch"      # expecting less than options already price
    assert earnings._tier(mk(0.9, 30, "no_view"), 14) == "watch"


def test_unverified_diligence_caps_at_small():
    assert brain.tier_for(_t(["pass"] * 6, unverified=["buyer_channel"])) == "small"


def test_act_now_desk_rejects_far_off_catalysts():
    t = _t(["pass"] * 6)
    t.horizon_days = 120   # needs an event months away
    assert brain.tier_for(t) == "watch"
    t.horizon_days = 30    # repricing within weeks is fine
    assert brain.tier_for(t) == "big"


def test_exit_rules_breakeven_trail_target_time():
    import datetime as dt
    st = {"stop_atr_mult": 1.5, "breakeven_at_r": 0.75, "trail_activate_r": 1.0, "trail_atr_mult": 1.0}
    now = dt.datetime(2026, 1, 10)
    # long from 100, stop 97 (R=3, ATR=2). Price 102.5 (+0.83R): stop moves to breakeven, no exit
    r, stop, peak = risk.exit_decision("buy", 100, 97, 110, 100, 102.5, now, None, True, st)
    assert r is None and stop == 100
    # runs to 106 (+2R): trail = 106 - 2 = 104
    r, stop, peak = risk.exit_decision("buy", 100, stop, 110, peak, 106, now, None, True, st, r=3)
    assert r is None and stop == 104 and peak == 106
    # pulls back to 103.9: trailing stop exit
    r, *_ = risk.exit_decision("buy", 100, stop, 110, peak, 103.9, now, None, True, st, r=3)
    assert r == "trailing_stop"
    # target and time stop
    assert risk.exit_decision("buy", 100, 97, 110, 100, 110.5, now, None, True, st)[0] == "target"
    assert risk.exit_decision("buy", 100, 97, 110, 100, 101, now, now, True, st)[0] == "time_stop"
    # a winner past 1R is not time-stopped
    assert risk.exit_decision("buy", 100, 97, 120, 104, 104, now, now, True, st)[0] is None
    # short side mirrors: short from 100, stop 103, price 96 (+1.33R) -> trail at 96+2 = 98
    r, stop, _ = risk.exit_decision("sell", 100, 103, 90, 100, 96, now, None, True, st)
    assert r is None and stop == 98
    # killed thesis exits immediately
    assert risk.exit_decision("buy", 100, 97, 110, 100, 101, now, None, False, st)[0] == "thesis_killed"


def test_regime_cuts_size_against_the_index_trend():
    falling = [dict(c=100 - i * 0.5) for i in range(60)]
    r = {"regime": {"enabled": True, "ma_days": 50, "against_trend_multiplier": 0.5}}
    assert risk.regime_multiplier("long", falling, r)[0] == 0.5
    assert risk.regime_multiplier("short", falling, r)[0] == 1.0
    rising = [dict(c=100 + i) for i in range(60)]
    assert risk.regime_multiplier("long", rising, r)[0] == 1.0


def test_clean_ticker():
    assert brain.clean_ticker("CRWV (PRIMARY), NBIS (SECONDARY)") == "CRWV"
    assert brain.clean_ticker("VIVAKOR (TICKER NOT STATED IN NOTE)", ["VIVK"]) == "VIVK"
    assert brain.clean_ticker("pen.ax") == "PEN.AX"


def test_a_thesis_without_numbers_is_asked_for_them(monkeypatch):
    """81 of the first 95 theses were stored with probability 0 because the note never stated one."""
    asked = []

    class C:
        def parse(self, purpose, model, system, user, schema, **kw):
            asked.append(purpose)
            return schema(direction="short", probability=0.6, expected_move_pct=9, horizon_days=10)
    monkeypatch.setattr(brain, "claude", lambda: C())
    out = _t(["pass"] * 6).model_copy(update={"probability": 0.0, "expected_move_pct": 0.0})
    got = brain.fill_numbers(out, "note")
    assert (got.probability, got.expected_move_pct, got.direction) == (0.6, 9, "short") and asked == ["thesis_numbers"]
    brain.fill_numbers(_t(["pass"] * 6), "note")
    brain.fill_numbers(out.model_copy(update={"has_thesis": False}), "note")
    assert len(asked) == 1                      # complete notes and dead ideas cost nothing extra
    for field in ("probability", "expected_move_pct", "horizon_days", "direction"):
        assert field in brain.RESEARCH_SYSTEM   # the researcher is told exactly what to end with


def test_no_buying_right_after_a_huge_jump():
    b = [dict(h=c, l=c, c=c) for c in (10, 10, 10.1, 14, 13.8, 13.9)]
    assert "not chasing" in risk.chasing("long", b, 13.9, 25)
    assert risk.chasing("short", b, 13.9, 25) is None                    # shorts may fade it
    assert risk.chasing("long", b[:3], 10.2, 25) is None
    assert "not chasing" in risk.chasing("long", b[:3], 13.5, 25)        # today's move counts too
    assert risk.chasing("long", b + [dict(h=14, l=14, c=14)] * 6, 14, 25) is None    # old jumps do not
    run = [dict(h=c, l=c, c=c) for c in (10, 11.5, 13, 14.5, 15)]                   # +56% in five sessions without one huge day
    assert "sessions: not chasing" in risk.chasing("long", run, 15.6, 25) and risk.chasing("long", run, 14.5, 25) is None


def test_a_wild_share_is_not_bought_after_a_smaller_jump_either():
    b = lambda move: [dict(c=20 * (1 + move) ** (i % 2)) for i in range(26)] + [dict(c=20.0), dict(c=24.4), dict(c=24.0)]
    assert "jumped 22%" in risk.chasing("long", b(.06), 24.0, 25, wild_pct=20) and risk.chasing("long", b(.06), 24.0, 25) is None
    assert risk.chasing("long", b(.01), 24.0, 25, wild_pct=20) is None and risk.chasing("short", b(.06), 24.0, 25, wild_pct=20) is None
    assert risk.chasing("long", b(.06)[-12:], 24.0, 25, wild_pct=20) is None                    # too young to say how wild it is


def test_a_wild_share_that_opens_far_higher_is_not_bought():
    import datetime as dt
    now = dt.datetime(2026, 12, 28, 14, 40)
    days = lambda move, n=70: [dict(t=(dt.datetime(2026, 12, 25, 14, 30) - dt.timedelta(days=n - i)).isoformat(), c=20 * (1 + move) ** (i % 2)) for i in range(n)]
    wild, calm = days(.08), days(.02)
    last = wild[-1]["c"]
    assert "not chasing" in risk.wild_gap(wild, last * 1.09, 8, now) and risk.wild_gap(wild, last * 1.07, 8, now) is None
    assert risk.wild_gap(calm, calm[-1]["c"] * 1.12, 8, now) is None                       # in a calm share the opening is no worse than the close
    today = wild + [dict(t=dt.datetime(2026, 12, 28, 14, 30).isoformat(), c=last * 1.09)]      # Yahoo already shows today's unfinished day
    assert "opens 9% higher" in risk.wild_gap(today, last * 1.09, 8, now)
    assert risk.wild_gap(wild[-10:], last * 1.5, 8, now) is None                           # too young to say how wild it is


def test_same_theme_is_about_the_bet_not_the_label():
    assert risk.same_theme("AI credit stress", "ai credit stress shorts") and risk.same_theme("biotech-binary", "biotech-binary")
    assert not risk.same_theme("single company", "single company") and not risk.same_theme("AI credit stress", "freight upcycle margins")
