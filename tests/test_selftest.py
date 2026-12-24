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


def test_a_job_without_a_model_fails_and_a_changed_job_is_tried_again(monkeypatch):
    calls = []

    class Fake:
        def parse(self, *a, **k):
            calls.append(a[1])

        agent = research = parse

    monkeypatch.setattr(selftest, "claude", lambda: Fake())
    now = {}
    monkeypatch.setattr(selftest, "get_settings", lambda: Settings(**now))
    now["triage_model"] = ""
    assert "FAIL triage_model" in selftest.run()
    now.clear()
    assert "FAIL" not in selftest.after_start()
    assert selftest.after_start() is None                       # nothing has changed
    now["explorer_model"] = Settings().research_model           # a model that was tried already, in a new job
    assert "FAIL" not in selftest.after_start()
