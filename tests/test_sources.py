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

    def get(url, headers=None, **k):
        seen.append(headers["User-Agent"])
        return httpx.Response(status[0], text=f"<html><body><article><p>Reference ID {len(seen)}</p></article></body></html>", request=httpx.Request("GET", url))
    monkeypatch.setattr(httpx, "get", get)
    for _ in range(2):
        with pytest.raises(httpx.HTTPStatusError):
            sources.fetch_web_page(s)
    assert "Mozilla" not in seen[0]          # the SEC wants to know who asks
