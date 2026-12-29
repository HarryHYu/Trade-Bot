import json

import httpx
import pytest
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
    assert blob.called and ref.called
    c = json.loads(commit.calls[0].request.content)
    assert c["author"] == c["committer"] == {"name": "tradebot", "email": "tradebot@example.com"}      # not the owner of the token


def test_secrets_are_never_echoed(monkeypatch):
    from tradebot import telegram
    monkeypatch.setattr(telegram, "get_settings", lambda: Settings(github_feed_token="github_pat_ABCDEFGH12345678"))
    msg = telegram.redact("Illegal header value b'Bearer github_pat_ABCDEFGH12345678\\n/export' and ghp_zzzzzzzz9")
    assert "ABCDEFGH" not in msg and "zzzz" not in msg and "***" in msg


def test_raw_export_sends_each_finished_day_once(tmp_path, monkeypatch):
    import datetime as dt
    import gzip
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


def test_the_fees_for_borrowing_are_written_down_every_evening(tmp_path, monkeypatch):
    import datetime as dt
    import gzip
    from tradebot import borrow, db
    db.init_db(f"sqlite:///{tmp_path}/b.db")
    monkeypatch.setattr(feed, "get_settings", lambda: Settings(github_feed_token="t"))
    clock, sent, us = [dt.datetime(2026, 12, 28, 20, 0)], [], {}
    monkeypatch.setattr(feed, "utcnow", lambda: clock[0])
    monkeypatch.setattr(feed, "push", lambda files, msg, branch, root: sent.append((files, branch, root)))
    monkeypatch.setattr(borrow, "table", lambda: us)
    monkeypatch.setattr(borrow, "abroad", lambda m: {"700": (.25, 10**6)} if m == "HK" else {})
    assert feed.export_borrow() == 0                                   # the market is still open
    clock[0] = dt.datetime(2026, 12, 28, 21, 40)
    assert feed.export_borrow() == 0 and not sent                      # no list: asked again later
    us.update({"AAA": (.25, 5_000_000), "ZZZ": (.3, 10**7), "FEW": (.5, 900), "WILD": (212.5, 40_000)})
    assert feed.export_borrow() == 4 and sent[0][1:] == ("desk-raw", "raw")
    (name, data), = sent[0][0].items()
    assert name == "borrow/2026-12-28.txt.gz"
    assert gzip.decompress(data).decode().split("\n") == ["US CHEAP AAA ZZZ", "US FEW 0.5 900", "US WILD 212.5 40000", "HK CHEAP 700"]
    assert feed.export_borrow() == 0 and len(sent) == 1                # once an evening
    clock[0] = dt.datetime(2027, 1, 2, 22, 0)
    assert feed.export_borrow() == 0                                   # Saturday


def test_status_counts_every_stage_and_never_repeats_an_error_text(tmp_path, monkeypatch):
    import logging
    from tradebot import db
    db.init_db(f"sqlite:///{tmp_path}/st.db")
    with db.session() as s:
        s.add(db.Item(source="sec/8-K", external_id="1", title="t"))
        s.add(db.ApiUsage(key_index=0, model="m", purpose="reader_a", cost_usd=0.1))
        db.log_decision(s, "read_twice", 1, agreed=True)
        db.kv_set(s, "hk_unlock_seen", json.dumps({"6651.HK": {"entry": "2026-12-29", "why": "no shares to borrow"}, "3317.HK": {"entry": "2026-12-29", "why": ""}}))
    log = logging.getLogger("tradebot.x")
    log.addHandler(feed.TALLY)
    try:
        raise ValueError("https://api.example.com/?key=SECRET123")
    except ValueError:
        log.exception("failed with SECRET123")
    out = json.dumps(feed.status(), default=str)
    st = json.loads(out)
    assert st["scan"]["hk_unlocks_seen"] == {"6651.HK": "2026-12-29: no shares to borrow", "3317.HK": "2026-12-29: short"}       # a number alone did not say why nothing was traded
    assert st["items_1h"] == {"sec/8-K": 1} and st["decisions_24h"] == {"read_twice": 1} and st["spend_1h"]["reader_a"] == [1, 0.1]
    assert any("ValueError" in k for k in st["errors_since_start"]) and "SECRET123" not in out and len(st["code"]) == 10
    log.removeHandler(feed.TALLY)


def test_the_finds_go_out_four_times_a_day_and_the_status_every_half_hour(tmp_path, monkeypatch):
    import datetime as dt
    from tradebot import db
    db.init_db(f"sqlite:///{tmp_path}/c.db")
    monkeypatch.setattr(feed, "get_settings", lambda: Settings(github_feed_token="x"))
    sent = []
    monkeypatch.setattr(feed, "push", lambda files, *a: sent.append(files))
    for hour, minute in ((1, 10), (1, 40), (2, 10), (7, 10)):
        now = dt.datetime(2026, 12, 29, hour, minute)
        monkeypatch.setattr(feed, "utcnow", lambda now=now: now)
        with db.session() as s:
            s.query(db.Card).delete()
            s.add(db.Card(ticker="OLD", boxes={"what": "w"}, created_at=now - dt.timedelta(days=3)))
            s.add(db.Card(ticker="NEW", boxes={"what": "w"}, created_at=now - dt.timedelta(hours=3), reads=[{"before": "none fits: a port closes"}, {}]))
            s.add(db.Card(ticker="WAITS", status="ready", boxes={"what": "w"}, created_at=now - dt.timedelta(days=4)))
        feed.export_status()
    assert [sorted(f) for f in sent] == [["books.json", "cards.json", "status.json", "waiting.json"], ["books.json", "status.json", "waiting.json"], ["books.json", "status.json", "waiting.json"], ["books.json", "cards.json", "status.json", "waiting.json"]]
    assert [c["ticker"] for c in json.loads(sent[1]["waiting.json"])] == ["WAITS"]
    assert [(c["ticker"], c["before"]) for c in json.loads(sent[0]["cards.json"])] == [("NEW", ["none fits: a port closes", ""])]


@pytest.mark.parametrize("text, out", [
    ("https://paid.example.com/feed?u=me&token=T0PSECRET", "https://paid.example.com/feed"),
    ("read (https://me:T0PSECRET@x.com/a#T0PSECRET), then", "read (https://x.com/a), then"),
    ("https://x.com/private/T0PSECRET1234567890abcdef.rss", "https://x.com/private/...rss"),
    ("https://x.com/f/T0PSECRET?a=1", "https://x.com/f/T0PSECRET"),                            # nothing can tell this from a word
    ("api_key=T0PSECRET sk-ant-T0PSECRET123 Bearer T0PSECRET99", ".. .. .."),
    ("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=1871638", None), ("https://notsec.gov.example.com/a?b=T0PSECRET", "https://notsec.gov.example.com/a"),
    ("https://news.google.com/rss/articles/CBMiXghpAbCdEfGhIj1234567890ghsKlMnOpQrStU", None), ("https://x.com/record-highs-2026-11-16 by Ghostwriter Inc", None),
    ("ghp_T0PSECRET12345 and xoxb-T0PSECRET", ".. and .."), ("goto%3DAIzaT0PSECRET12345", "goto%3D.."),
    ("https://www.sec.gov/Archives/edgar/data/1045810/000104581026000123/nvda-20261028.htm", None), ("monkey=3, a key market: https://www.cnbc.com/2026/12/24/the-biggest-moves.html", None)])
def test_what_is_published_carries_no_key(text, out):
    assert feed.public({text: [text]}) == {out or text: [out or text]}


def test_a_private_feed_address_reaches_no_public_file(tmp_path, monkeypatch):
    import datetime as dt
    import gzip
    from tradebot import db, digest, ledger, telegram
    db.init_db(f"sqlite:///{tmp_path}/p.db")
    link, now = "https://paid.example.com/feed?u=me&token=T0PSECRET", db.utcnow()
    for m in (feed, telegram):
        monkeypatch.setattr(m, "get_settings", lambda: Settings(github_feed_token="set-just-now-T0PSECRET", knowledge_dir=tmp_path / "k", notes_dir=tmp_path / "n"))
    monkeypatch.setattr(ledger, "_dir", lambda: tmp_path)
    monkeypatch.setattr(ledger, "report", lambda: f"read at {link}")
    ledger.save("trades", [dict(id="T1", thesis=link)])
    (tmp_path / "DAILY.md").write_text(f"set-just-now-T0PSECRET {link}")
    (tmp_path / "k").mkdir()
    (tmp_path / "k" / "note.md").write_text(link)
    with db.session() as s:
        for d in (1, 0):
            s.add(db.Item(source=link, external_id=str(d), title=f"Page changed: {link}", url=link, text=link, triage={"driver": link}, observed_at=now - dt.timedelta(days=d)))
        s.add(db.Item(source=link + "2", external_id="2", title="t", observed_at=now))
        s.flush()
        s.add(db.Lead(item_id=1, tickers=["X"], theme=link, summary=link, notes=link, created_at=now - dt.timedelta(days=1)))
        s.add(db.Thesis(ticker="X", driver=link, mechanism=link, direction="long", probability=.6, expected_move_pct=5, horizon_days=7, tier="small", evidence=[{"note": link}]))
        s.add(db.Mission(kind="k", angle=link, status="done", dossier={"summary": link, "surprises": [link]}, finished_at=now))
        db.log_decision(s, "evaluated", link, why=link)
        db.kv_set(s, "scan_movers", json.dumps({"stocks": 3, "note": link}))
    sent = {}
    monkeypatch.setattr(feed, "push", lambda files, *a: sent.update(files) or "sha")
    feed.export(), feed.export_raw(), feed.export_status()
    with respx.mock:
        respx.get(url__startswith="https://api.github.com").mock(return_value=httpx.Response(404, json={}))
        put = respx.put(url__startswith="https://api.github.com").mock(return_value=httpx.Response(201, json={}))
        monkeypatch.setattr(digest, "get_settings", feed.get_settings)
        digest.push_feed("feed/x.md", link)
    import base64
    body = json.loads(put.calls[0].request.content)
    sent["digest.md"] = base64.b64decode(body["content"]).decode()
    assert body["author"]["name"] == "tradebot"
    texts = {k: gzip.decompress(v).decode() if k.endswith(".gz") else v for k, v in sent.items() if not k.endswith(".png")}
    assert not [k for k, v in texts.items() if "T0PSECRET" in v] and sum("https://paid.example.com/feed" in v for v in texts.values()) >= 11
    assert json.loads(texts["status.json"])["items_24h"]["https://paid.example.com/feed"] >= 2       # two feeds, one name now
