import json

from tradebot import db, inbox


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
