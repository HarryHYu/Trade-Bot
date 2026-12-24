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
        _trade(s, "readers", 500)
    text = review.rule_record()
    assert "rule: doubled: 2 closed of 3, +2.0% each" in text and "readers" not in text and "JUDGE" not in text
    with db.session() as s:
        for i in range(30):
            _trade(s, "halted", i)
    assert "rule: halted: 30 closed of 30" in review.rule_record() and "JUDGE IT" in review.rule_record()
