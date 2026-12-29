import datetime as dt

import httpx

from tradebot import collectors, db, sources

RSS = """<rss version="2.0"><channel><title>f</title><item><title>{t}</title><link>https://n.example/{t}</link><guid>{t}</guid>
<pubDate>Mon, 21 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>"""


def test_old_news_is_kept_but_no_model_reads_it(tmp_path):
    db.init_db(f"sqlite:///{tmp_path}/c.db")
    now = db.utcnow()
    item = lambda n, source="news/x", days=0.0, **k: dict(source=source, source_tier=2, external_id=n, title=n, text="", published_at=now - dt.timedelta(days=days)) | k
    assert collectors.store([item("fresh", days=6), item("old", days=8), item("filing", "sec/8-K", 30), item("undated", published_at=None)]) == 4
    with db.session() as s:
        rows = {i.title: i for i in s.scalars(db.select(db.Item))}
    assert [n for n, i in rows.items() if i.triaged] == ["old"] and rows["old"].triage["reason"] == "old news"


def test_one_dead_feed_does_not_stop_the_others_and_a_dead_server_is_not_asked_for_ever(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/r.db")
    asked = []

    def get(url, headers=None, **k):
        asked.append(url)
        if "dead" in url:
            raise httpx.ReadTimeout("x")
        return httpx.Response(200, content=RSS.replace("{t}", "story").encode(), headers={"content-type": "application/rss+xml; charset=utf-8"})
    monkeypatch.setattr(sources, "safe_get", get)
    feeds = [{"name": f"d{i}", "url": f"https://dead.example/{i}"} for i in range(9)] + [{"name": "ok", "url": "https://ok.example/f"}]
    assert collectors.rss(feeds) == 1 and len(asked) == 4
    with db.session() as s:
        assert s.scalars(db.select(db.Item)).one().published_at == dt.datetime(2026, 12, 21, 10)


def test_refusal_letters_of_the_fda_come_in_once_and_old_ones_only_as_a_memory(tmp_path, monkeypatch):
    import datetime as dt

    from sqlalchemy import select

    from tradebot import collectors, db, sources
    db.init_db(f"sqlite:///{tmp_path}/l.db")
    asked, day = [], lambda n: (db.utcnow() - dt.timedelta(days=n)).strftime("%m/%d/%Y")
    row = lambda i, n, **k: dict(letter_date=day(n), file_name=f"CRL_{i}.pdf", approval_status="Unapproved", company_name=f"Firm {i}", application_number=[f"NDA {i}"],
                                 text="Dear X. We have described\nour recommendations to address these issues. CLINICAL The trial is not adequate. " + "word " * 200) | k
    rows = [row(1, 4), row(2, 40), row(3, 3, approval_status="Approved"), row(4, 2, text="", file_name="Under Review for Release")]

    class R:
        raise_for_status = staticmethod(lambda: None)
        json = staticmethod(lambda: {"results": rows})
    monkeypatch.setattr(sources, "safe_get", lambda *a, **k: asked.append(a) or R)
    monkeypatch.setattr(collectors, "_letters_at", [])
    assert collectors.fda_letters() == 2 and collectors.fda_letters() == 0 and len(asked) == 1
    rows += [row(5, 40), row(6, 400)]           # a letter that comes out late is news on the day it comes out
    collectors._letters_at.clear()
    assert collectors.fda_letters() == 2
    with db.session() as s:
        got = {x.external_id: x for x in s.scalars(select(db.Item))}
        assert {k for k, x in got.items() if not x.triaged} == {"CRL_1.pdf", "CRL_5.pdf"}
        assert "to Firm 1 (NDA 1, letter of" in got["CRL_1.pdf"].title and ": CLINICAL The trial is not adequate." in got["CRL_1.pdf"].title and "is anything worse" in got["CRL_1.pdf"].text
