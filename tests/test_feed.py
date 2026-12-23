import httpx
import respx

from tradebot import feed
from tradebot.config import Settings

API = "https://api.github.com/repos/HarryHYu/Trade-Bot"


@respx.mock
def test_push_makes_one_commit_on_desk_feed(monkeypatch):
    monkeypatch.setattr(feed, "get_settings", lambda: Settings(github_feed_token="t"))
    respx.get(f"{API}/git/ref/heads/desk-feed").mock(return_value=httpx.Response(200, json={"object": {"sha": "p1"}}))
    respx.get(f"{API}/git/commits/p1").mock(return_value=httpx.Response(200, json={"tree": {"sha": "t0"}}))
    blob = respx.post(f"{API}/git/blobs").mock(return_value=httpx.Response(201, json={"sha": "b1"}))
    tree = respx.post(f"{API}/git/trees").mock(return_value=httpx.Response(201, json={"sha": "t1"}))
    commit = respx.post(f"{API}/git/commits").mock(return_value=httpx.Response(201, json={"sha": "c1"}))
    ref = respx.patch(f"{API}/git/refs/heads/desk-feed").mock(return_value=httpx.Response(200, json={}))
    assert feed.push({"REPORT.md": "hi", "equity.png": b"\x89PNG"}, "export") == "c1"
    body = tree.calls[0].request.content.decode()
    assert '"base_tree": "t0"' in body.replace('":"', '": "') and "feed/REPORT.md" in body
    assert blob.called and commit.called and ref.called


def test_secrets_are_never_echoed(monkeypatch):
    from tradebot import telegram
    monkeypatch.setattr(telegram, "get_settings", lambda: Settings(github_feed_token="github_pat_ABCDEFGH12345678"))
    msg = telegram.redact("Illegal header value b'Bearer github_pat_ABCDEFGH12345678\\n/export' and ghp_zzzzzzzz9")
    assert "ABCDEFGH" not in msg and "zzzz" not in msg and "***" in msg


def test_raw_export_sends_each_finished_day_once(tmp_path, monkeypatch):
    import datetime as dt
    import gzip
    import json
    from tradebot import db
    db.init_db(f"sqlite:///{tmp_path}/raw.db")
    monkeypatch.setattr(feed, "get_settings", lambda: Settings(github_feed_token="t"))
    sent = []
    monkeypatch.setattr(feed, "push", lambda files, msg, branch, root: sent.append((files, branch, root)))
    with db.session() as s:
        for d in (3, 2, 0):
            s.add(db.Item(source="n", external_id=str(d), title=f"day-{d}", text="x" * 900, triage={"driver": "y"},
                          observed_at=db.utcnow() - dt.timedelta(days=d)))
    assert feed.export_raw() == 2 and sent[0][1:] == ("desk-raw", "raw")
    row = json.loads(gzip.decompress(list(sent[0][0].values())[0]))
    assert row["title"] == "day-3" and len(row["x"]) == 300 and row["triage"] == {"driver": "y"}
    assert feed.export_raw() == 0 and len(sent) == 1     # nothing new, and today waits until it is finished


def test_status_counts_every_stage_and_never_repeats_an_error_text(tmp_path, monkeypatch):
    import json
    import logging
    from tradebot import db
    db.init_db(f"sqlite:///{tmp_path}/st.db")
    with db.session() as s:
        s.add(db.Item(source="sec/8-K", external_id="1", title="t"))
        s.add(db.ApiUsage(key_index=0, model="m", purpose="reader_a", cost_usd=0.1))
        db.log_decision(s, "read_twice", 1, agreed=True)
    log = logging.getLogger("tradebot.x")
    log.addHandler(feed.TALLY)
    try:
        raise ValueError("https://api.example.com/?key=SECRET123")
    except ValueError:
        log.exception("failed with SECRET123")
    out = json.dumps(feed.status(), default=str)
    st = json.loads(out)
    assert st["items_1h"] == {"sec/8-K": 1} and st["decisions_24h"] == {"read_twice": 1} and st["spend_1h"]["reader_a"] == [1, 0.1]
    assert any("ValueError" in k for k in st["errors_since_start"]) and "SECRET123" not in out and len(st["code"]) == 10
    log.removeHandler(feed.TALLY)
