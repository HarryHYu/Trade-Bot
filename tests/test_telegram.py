"""The owner's only way to reach the bot."""
import threading

import pytest

from tradebot import config, db, execution, telegram


@pytest.fixture
def phone(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/t.db")
    s = config.Settings(telegram_chat_id="42", telegram_bot_token="123:tok-abcdefgh", _env_file=None)
    monkeypatch.setattr(telegram, "get_settings", lambda: s)
    log = {"sent": [], "deleted": 0, "delete_ok": True}

    def api(method, files=None, **body):
        if method == "deleteMessage":
            log["deleted"] += 1
            if log["delete_ok"] is None:
                raise TimeoutError
            return {"ok": log["delete_ok"]}
        if method == "sendMessage":
            log["sent"].append(body["text"])
        return {"ok": True}
    monkeypatch.setattr(telegram, "_api", api)
    monkeypatch.setattr(telegram._commands, "submit", lambda fn, *a: fn(*a))
    return log


def _say(text, n=1):
    telegram.handle({"update_id": n, "message": {"message_id": n, "chat": {"id": 42}, "text": text, "from": {"id": 5}}})


def test_halt_does_not_wait_for_a_slow_command(phone, monkeypatch):
    slow, done = threading.Event(), []
    monkeypatch.undo()
    monkeypatch.setattr(telegram, "get_settings", lambda: config.Settings(telegram_chat_id="42", telegram_bot_token="x", _env_file=None))
    monkeypatch.setattr(telegram, "send", lambda text, **k: done.append(text) or True)
    real = telegram._command
    monkeypatch.setattr(telegram, "_command", lambda text, thread: slow.wait(20) and "" if text == "/selftest" else real(text, thread))
    _say("/selftest")
    _say("/Halt")
    slow.set()
    assert "Halted" in done[0]
    with db.session() as s:
        assert db.is_halted(s)


def test_a_command_that_fails_says_so(phone):
    _say("/resetpaper lots")
    assert "/resetpaper failed" in phone["sent"][-1]
    _say("/resetpaper 12,000")
    assert "$12,000" in phone["sent"][-1]


def test_a_key_is_saved_even_when_the_message_cannot_be_deleted(phone, monkeypatch):
    saved = []
    monkeypatch.setattr(config, "set_override", lambda n, v: saved.append((n, v)))
    phone["delete_ok"] = None
    _say("/setkey ANTHROPIC_API_KEYS sk-ant-one, sk-ant-two\n/export")
    assert saved == [("anthropic_api_keys", "sk-ant-one,sk-ant-two")] and "could NOT delete" in phone["sent"][-1]
    phone["delete_ok"] = True
    _say("/setkey\nYOUTUBE_API_KEY abc")
    assert saved[-1] == ("youtube_api_key", "abc") and "Your message was deleted" in phone["sent"][-1]


def test_a_key_in_a_normal_message_never_reaches_the_model(phone, monkeypatch):
    monkeypatch.setattr(telegram._pool, "submit", lambda *a: 1 / 0)
    _say("here you go: sk-ant-api03-abcdefghijklmnopqrstuvwx")
    assert phone["deleted"] == 1 and "/setkey" in phone["sent"][-1] and "abcdef" not in phone["sent"][-1]


def test_an_update_is_handled_even_when_the_disk_is_full(phone, monkeypatch):
    handled = []

    class Stop(BaseException):
        pass

    def post(url, json=None, timeout=None):
        if handled:
            raise Stop
        return type("R", (), {"json": lambda s: {"ok": True, "result": [{"update_id": 7}]}})()
    monkeypatch.setattr(telegram.httpx, "post", post)
    monkeypatch.setattr(telegram, "setup_topics", lambda: None)
    monkeypatch.setattr(telegram, "kv_set", lambda *a: 1 / 0)
    monkeypatch.setattr(telegram, "handle", handled.append)
    with pytest.raises(Stop):
        telegram.listen_forever()
    assert handled == [{"update_id": 7}]


def test_too_many_messages_are_sent_again_later(monkeypatch):
    answers = [{"ok": False, "error_code": 429, "parameters": {"retry_after": 3}}, {"ok": True}]
    waits = []
    monkeypatch.setattr(telegram, "get_settings", lambda: config.Settings(telegram_chat_id="42", telegram_bot_token="x", _env_file=None))
    monkeypatch.setattr(telegram.time, "sleep", waits.append)
    monkeypatch.setattr(telegram.httpx, "post", lambda *a, **k: type("R", (), {"json": lambda s: answers.pop(0)})())
    assert telegram.send("hello", topic=None) and waits == [4] and not answers


def test_the_bots_own_token_is_never_repeated(phone):
    assert "tok-abc" not in telegram.redact("GET https://api.telegram.org/bot123:tok-abcdefgh/sendMessage failed")


def test_the_mode_has_one_home(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/t.db")
    monkeypatch.setattr(config, "OVERRIDES_FILE", tmp_path / "o.json")
    monkeypatch.setattr(config.Settings, "model_config", config.Settings.model_config | {"env_file": None})
    config.get_settings.cache_clear()
    try:
        assert "go through by themselves" in telegram._command("/mode manual", "dm")
        assert execution.get_settings().approval_mode == "manual" and "= auto" in telegram._command("/set APPROVAL_MODE Auto", "dm")
        assert "ALPACA_KEY_ID" in telegram._command("/set BROKER alpaca", "dm") and "one of" in telegram._command("/set BROKER live", "dm")
        assert config.get_settings().broker == "sim"
    finally:
        config.get_settings.cache_clear()


def test_a_full_disk_does_not_cost_the_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OVERRIDES_FILE", tmp_path / "o.json")
    config._write_json(tmp_path / "o.json", {"anthropic_api_keys": "k"})
    monkeypatch.setattr(config.os if hasattr(config, "os") else __import__("os"), "fsync", lambda fd: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        config.set_override("youtube_api_key", "y")
    assert config._overrides() == {"anthropic_api_keys": "k"}


def test_threads_saving_settings_at_once_lose_nothing(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    monkeypatch.setattr(config, "OVERRIDES_FILE", tmp_path / "o.json")
    names = ["youtube_api_key", "finnhub_api_key", "reddit_client_id", "reddit_client_secret", "heartbeat_url", "chat_model", "judge_model", "research_effort"]
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda n: config.set_override(n, f"v-{n}"), names))
        list(ex.map(lambda i: config._write_json(tmp_path / "copy.json", {"i": i}), range(200)))        # had failed: they shared one temporary file
    assert config._overrides() == {n: f"v-{n}" for n in names} and not list(tmp_path.glob("*.tmp"))
    (tmp_path / "o.json").write_text('{"anthropic_api_keys": "k", ')
    with pytest.raises(ValueError, match="lose the keys"):
        config.set_override("youtube_api_key", "y")
    config.get_settings.cache_clear()


def test_three_jobs_at_once_announce_an_idea_once(tmp_path, monkeypatch):
    import threading
    import time
    db.init_db(f"sqlite:///{tmp_path}/t.db")
    with db.session() as s:
        for i in range(4):
            s.add(db.Thesis(ticker=f"T{i}", driver="d", mechanism="m", direction="long", probability=.6, expected_move_pct=5, horizon_days=7, tier="watch", checks=[], summary="s"))
    sent = []
    monkeypatch.setattr(telegram, "send", lambda text, **k: time.sleep(.02) or sent.append(text) or True)
    ts = [threading.Thread(target=telegram.announce_new_theses) for _ in range(3)]
    [t.start() for t in ts], [t.join() for t in ts]
    telegram.announce_new_theses()
    assert len(sent) == 4


def test_flatten_answers_at_once_and_reports_when_it_is_done(tmp_path, monkeypatch):
    import threading
    from tradebot import execution
    db.init_db(f"sqlite:///{tmp_path}/f.db")
    go, sent = threading.Event(), []
    monkeypatch.setattr(telegram, "send", lambda text, **k: sent.append((text, k.get("thread_id"))) or True)
    monkeypatch.setattr(execution, "halt", lambda flatten=False: go.wait(5) and "Closed 2: A, B." if flatten else "")
    telegram._answer("/flatten", 7)
    assert "Closing everything now" in sent[0][0] and len(sent) == 1        # prices hang, but the listener is free
    go.set()
    [t.join() for t in threading.enumerate() if t.name == "flatten"]
    assert sent[1] == ("Closed 2: A, B.", 7)
