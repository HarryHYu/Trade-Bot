from tradebot import db, review


def _trade(s, source, pnl, state="closed"):
    th = db.Thesis(ticker="AAA", driver="d", mechanism="m", direction="short", probability=.6, expected_move_pct=5, horizon_days=7, tier="small", checks=[], summary="s", catalysts=[], meta={"source": source})
    s.add(th)
    s.flush()
    s.add(db.Proposal(thesis_id=th.id, symbol="AAA", side="sell", qty=10, notional=1000, role="main", state=state, pnl_usd=pnl, client_order_id=f"{source}{pnl}{state}", entry_ref_price=100, risk_usd=10))


def test_each_rule_is_counted_on_its_own(tmp_path):
    db.init_db(f"sqlite:///{tmp_path}/r.db")
    assert review.rule_record() == ""
    with db.session() as s:
        _trade(s, "doubled", 50)
        _trade(s, "doubled", -10)
        _trade(s, "doubled", None, "filled")
        _trade(s, "doubled", None, "canceled")            # never filled: not a trade
        _trade(s, "readers", 500)
    text = review.rule_record()
    assert "rule: doubled: 2 closed of 3, +2.0% each" in text and "readers" not in text and "JUDGE" not in text
    with db.session() as s:
        for i in range(30):
            _trade(s, "halted", i)
    assert "rule: halted: 30 closed of 30" in review.rule_record() and "JUDGE IT" in review.rule_record()


def test_the_account_goes_on_file_with_the_cash_it_started_with(tmp_path, monkeypatch):
    import datetime as dt
    from tradebot import ledger, simbroker
    db.init_db(f"sqlite:///{tmp_path}/r.db")
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path)
    monkeypatch.setattr(ledger, "_today", lambda: "2026-12-24")
    monkeypatch.setattr(review, "get_broker", lambda: type("B", (), {"account": lambda self: {"equity": "9876.543", "last_equity": "1"}})())
    review.note_equity()
    assert ledger.load("equity") == [{"day": "2026-12-24", "equity": 9876.54}]            # no trade yet
    (tmp_path / "equity.json").unlink()
    with db.session() as s:
        s.add(simbroker.SimOrder(client_order_id="a", symbol="X", side="buy", qty=1, filled_at=dt.datetime(2026, 12, 14, 15)))
    review.note_equity()
    review.note_equity()
    assert [(r["day"], r["equity"]) for r in ledger.load("equity")] == [("2026-12-13", 10000.0), ("2026-12-24", 9876.54)]
