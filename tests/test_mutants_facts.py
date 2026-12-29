"""A mistake in facts.py that no test noticed (mutation testing, 29 December 2026). The test says what would have gone wrong."""
from tradebot import cash, facts, hkunlock, newshares, scan


def test_the_ban_on_the_wildest_shares_is_really_asked(monkeypatch):
    """The sentence of too_wild was tested, not that anybody asks for it: taken off the list in no_buy, every buyer would take such shares again."""
    for m in (newshares, scan, cash, hkunlock):
        monkeypatch.setattr(m, "flag", lambda tk: None)
    monkeypatch.setattr(facts, "too_wild", lambda tk: f"{tk} swings by half its price")
    assert facts.no_buy("WILD") == ["WILD swings by half its price"]
