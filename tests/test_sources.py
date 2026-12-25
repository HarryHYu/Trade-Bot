from tradebot import db, sources


def test_registry_add_dedupe_remove(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/s.db")
    monkeypatch.setattr(sources, "request_signup", lambda *a: None)
    assert sources.add("news_query", "helium shortage", ticker="APD").startswith("Now")
    assert "Already" in sources.add("news_query", "helium shortage")
    assert sources.add("telepathy", "x").startswith("Unknown")
    s = sources.list_active("news_query")[0]
    assert "Stopped" in sources.remove(s.id)
    assert not sources.list_active("news_query")


def test_news_query_url_is_google_news_rss():
    u = sources.news_query_url('"FDA approves" Ebola')
    assert u.startswith("https://news.google.com/rss/search?") and "FDA" in u


def test_an_error_page_is_not_news(tmp_path, monkeypatch):
    import httpx
    import pytest
    db.init_db(f"sqlite:///{tmp_path}/w.db")
    sources.add("web_page", "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=1")
    s, seen, status = sources.list_active("web_page")[0], [], [403]

    def get(url, headers=None):
        seen.append(headers["User-Agent"])
        return httpx.Response(status[0], text=f"<html><body><article><p>Reference ID {len(seen)}</p></article></body></html>", request=httpx.Request("GET", url))
    monkeypatch.setattr(sources, "safe_get", get)
    for _ in range(2):
        with pytest.raises(httpx.HTTPStatusError):
            sources.fetch_web_page(s)
    assert "Mozilla" not in seen[0]          # the SEC wants to know who asks


def test_a_page_that_keeps_failing_is_left_alone_for_six_hours(monkeypatch):
    import datetime as dt
    from types import SimpleNamespace
    from tradebot import collectors
    clock, asked, down = [dt.datetime(2026, 12, 25)], [], [True]

    def fetch(s):
        asked.append(s.id)
        return 1 / 0 if down[0] else {"title": "changed"}
    monkeypatch.setattr(collectors, "utcnow", lambda: clock[0])
    monkeypatch.setattr(collectors, "_FAILED", {})
    monkeypatch.setattr(sources, "fetch_web_page", fetch)
    page = SimpleNamespace(id=7, key="https://x.example")
    for _ in range(36):                                 # six hours, every ten minutes
        assert collectors._safe_page(page) is None
        clock[0] += dt.timedelta(minutes=10)
    assert len(asked) == 3
    clock[0] += dt.timedelta(minutes=20)
    down[0] = False
    assert collectors._safe_page(page) == {"title": "changed"} == collectors._safe_page(page) and len(asked) == 5


def _web(monkeypatch, answers, addresses):
    import httpx
    asked = []

    def answer(request):
        asked.append(str(request.url))
        return answers(request)
    def stream(method, url, cookies=None, **k):                # like the real one: a new client, which remembers nothing, for every request
        return httpx.Client(transport=httpx.MockTransport(answer), cookies=cookies).stream(method, url, **k)
    monkeypatch.setattr(httpx, "stream", stream)
    monkeypatch.setattr(sources, "_addresses", lambda host, port: [addresses[host]])
    return asked


def test_no_page_and_no_redirect_may_lead_into_our_own_network(monkeypatch):
    import httpx
    import pytest
    where = {"good.example": "93.184.216.34", "meta": "169.254.169.254", "home": "127.0.0.1", "lan": "10.0.0.5", "six": "::1", "mapped": "::ffff:10.0.0.5"}
    hop = lambda r: httpx.Response(302, headers={"location": r.url.params["to"]}) if "to" in r.url.params else httpx.Response(200, text="hello")
    asked = _web(monkeypatch, hop, where)
    for host in where.keys() - {"good.example"}:
        with pytest.raises(ValueError, match="not a public address"):
            sources.safe_get(f"http://{host}/x")
        with pytest.raises(ValueError, match="not a public address"):
            sources.safe_get(f"https://good.example/?to=http://{host}/x")
    with pytest.raises(ValueError, match="only http"):
        sources.safe_get("https://good.example/?to=file:///etc/passwd")
    assert all("good.example" in u for u in asked)
    r = sources.safe_get("https://good.example/?to=/page")
    assert r.text == "hello" and str(r.url) == "https://good.example/page"


def test_an_endless_page_is_cut_off(monkeypatch):
    import gzip
    import httpx
    import pytest
    small = gzip.compress(b"x" * 900)
    asked = _web(monkeypatch, lambda r: httpx.Response(200, content=small, headers={"content-encoding": "gzip"}), {"good.example": "93.184.216.34"})
    assert len(sources.safe_get("https://good.example/", cap=1000).text) == 900 and len(asked) == 1
    with pytest.raises(ValueError, match="MB"):
        sources.safe_get("https://good.example/", cap=800)          # counted as it is unpacked
    clock = iter(range(0, 10_000, 30))
    monkeypatch.setattr(sources.time, "monotonic", lambda: next(clock))
    with pytest.raises(ValueError, match="seconds"):
        sources.safe_get("https://good.example/")


def test_a_source_is_not_named_after_its_whole_address(tmp_path):
    db.init_db(f"sqlite:///{tmp_path}/n.db")
    sources.add("rss", "https://feeds.example.com/private?token=secret")
    sources.add("news_query", "helium shortage")
    assert [s.name for s in sources.list_active()] == ["feeds.example.com", "helium shortage"]
    assert sources.public_url("https://me:pw@a.example/x?feed_token=1&page=2") == "https://a.example/x?page=2"
    assert sources.public_url("https://a.example/x?b=%20c") == "https://a.example/x?b=%20c"


def test_a_page_that_asks_for_its_cookie_back_is_read(monkeypatch):
    import httpx
    def page(r):
        return httpx.Response(200, text="hello") if "seen=1" in r.headers.get("cookie", "") else httpx.Response(302, headers={"location": "/", "set-cookie": "seen=1; Path=/"})
    _web(monkeypatch, page, {"good.example": "93.184.216.34"})
    assert sources.safe_get("https://good.example/").text == "hello"
