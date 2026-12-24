from tradebot import selftest
from tradebot.config import Settings


def test_every_model_the_desk_uses_is_tried_at_the_start(monkeypatch):
    """The readers' model was missing: a key that may not use it would have shown up only when they had nothing to say."""
    tried = set()

    class Fake:
        def parse(self, purpose, model, *a, **k):
            tried.add(model)

        agent = research = parse

    names = {f: f"model-{f}" for f in Settings.model_fields if f.endswith("_model")}
    monkeypatch.setattr(selftest, "get_settings", lambda: Settings(**names))
    monkeypatch.setattr(selftest, "claude", lambda: Fake())
    assert "FAIL" not in selftest.run()
    assert set(names.values()) == tried
