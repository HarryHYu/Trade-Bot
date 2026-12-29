"""What four scouts were told wrongly on 28 December 2026: a refused page counted as a paper without the word, a list that had begun anew as a holiday, too many words as no news."""
import datetime as dt
import time

import httpx
import pytest

from tradebot import company, datatools, db, depends, explore, market, notices, papers, simbroker, sources
from tradebot.db import Item, session, utcnow


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    db.init_db(f"sqlite:///{tmp_path}/s.db")


def page(monkeypatch, body, status=200, seen=None):
    def get(url, *a, **k):
        if seen is not None:
            seen.append(url)
        b = body[url] if isinstance(body, dict) else body
        return httpx.Response(status, content=b.encode(), headers={"content-type": "text/html; charset=utf-8"}, request=httpx.Request("GET", url))
    monkeypatch.setattr(sources, "safe_get", get)
    papers._kept.clear()


@pytest.mark.parametrize("find", ["", "tariff"])
@pytest.mark.parametrize("status,why", [(403, "does not let a program read"), (429, "error 429"), (404, "no such page")])
def test_an_error_page_is_no_paper(monkeypatch, find, status, why):
    page(monkeypatch, "<html><h1>Forbidden</h1></html>", status)
    out = explore.fetch_url("https://a.example/x", find=find)
    assert "NOTHING WAS READ" in out and why in out and "0 times" not in out and "says nothing about what is in it" in out
    with pytest.raises(papers.Refused):
        papers.text("https://a.example/x")                    # a notice without its paper is tried again, not stored with the words of the error


def test_an_empty_page_does_not_say_that_a_word_is_missing(monkeypatch):
    page(monkeypatch, "<html><body>Loading</body></html>")
    out = explore.fetch_url("https://a.example/x", find="tariff|Mexico")
    assert "Only 7 characters came" in out and "0 times" not in out


def test_a_page_of_menus_says_that_the_article_is_missing(monkeypatch):
    page(monkeypatch, "<html><body><nav>" + "".join(f"<a href='/{i}'>Menu {i}</a> " for i in range(20)) + "</nav><div id='app'></div></body></html>")
    assert "little more than its menus" in explore.fetch_url("https://a.example/x", find="arbitration")
    page(monkeypatch, "<html><body><article>" + "".join(f"<p>On day {i} the arbitration number {i * 7} was filed in Toronto by lender {i * 13} of the plant, which stands still.</p>" for i in range(12)) + "</article><div>Imprint, arbitration board and privacy</div></body></html>")
    out = explore.fetch_url("https://a.example/y", find="arbitration|privacy")
    assert "menus" not in out and "'arbitration': 12 times" in out and "'privacy'" in out.split("around it: ")[1] and "Imprint" not in out      # the article first
    assert "Imprint, arbitration board and privacy" in explore.fetch_url("https://a.example/y", find="privacy")


def test_msn_shows_the_article_and_the_paper_it_comes_from(monkeypatch):
    at, seen = "https://www.msn.com/en-us/news/money/supplier-files/ar-AA2ko2aP?ocid=x", []
    page(monkeypatch, {at: "<html></html>", "https://assets.msn.com/content/view/v2/Detail/en-us/AA2ko2aP":
                       '{"title": "Supplier files", "abstract": "a", "body": "<p>The jeweller owes <b>eleven</b> creditors money, a court paper shows, and the largest of them is a bank in Florida.</p>", "sourceHref": "https://street.example/1"}'}, seen=seen)
    out = explore.fetch_url(at)
    assert "eleven" in out and "https://street.example/1" in out and len(seen) == 2


def filed(title, text="", board="KR", age=3, who="[KOSPI] Hanbit"):
    with session() as db:
        db.add(Item(source=f"notices/{board}", external_id=title + str(age), url="https://dart.example/9", title=f"{who}: {title}", text=text, published_at=utcnow() - dt.timedelta(days=age),
                    observed_at=utcnow() - dt.timedelta(days=age), meta={"company": who, "exchange": board}))


def test_a_list_that_has_begun_anew_is_filled_up_from_the_desks_own_file(monkeypatch):
    monkeypatch.setattr(notices, "BOARDS", notices.BOARDS | {"KR": lambda days: []})
    notices._kept.clear()
    out = notices.company_notices("KR", days=5)
    assert "no sign that nothing happened" in out and "holiday" not in out
    filed("생산중단")
    filed("공급계약 해지", "상대방: 데브레첸 공장, 금액 1,200억원")
    filed("화재", age=40)
    out = notices.company_notices("KR", days=5)
    assert "2 older ones on the desk's file" in out and "[KOSPI] Hanbit | 생산중단 | https://dart.example/9" in out and "화재" not in out
    out = notices.company_notices("KR", "데브레첸", 5)            # stands in the paper only
    assert "공급계약 해지 [in the paper: ...상대방: 데브레첸 공장, 금액 1,200억원...]" in out and "생산중단" not in out
    assert "nothing with 100% is on file" in notices.company_notices("KR", "100%", 5)          # a sign that means something to the database


def test_what_is_on_the_list_and_on_file_is_shown_once(monkeypatch):
    monkeypatch.setattr(notices, "BOARDS", notices.BOARDS | {"KR": lambda days: [("28 Dec 2026 02:00", "[KOSPI] Hanbit", "생산중단", "https://dart.example/9")]})
    notices._kept.clear()
    filed("생산중단")
    for words in ("", "생산중단"):
        out = notices.company_notices("KR", words, 5)
        assert out.count("dart.example/9") == 1 and "back to 28 Dec 02:00 UTC" in out and "on the desk's file" not in out


def test_a_board_that_is_shut_still_gives_what_is_on_file(monkeypatch):
    monkeypatch.setattr(notices, "BOARDS", notices.BOARDS | {"JP": lambda days: (_ for _ in ()).throw(httpx.ConnectError("x"))})
    notices._kept.clear()
    filed("火災のお知らせ", board="JP", who="瑞光 6279.T")
    out = notices.company_notices("JP", days=5)
    assert "does not answer now" in out and "火災のお知らせ" in out


def test_the_word_search_says_which_phrase_nobody_wrote(monkeypatch):
    n = {'"sole supplier" "ceased"': 0, '"sole supplier"': 3, '"ceased"': 812}
    def get(url):
        import json
        import urllib.parse
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["q"][0]
        return json.dumps({"hits": {"total": {"value": n[q], "relation": "eq"}, "hits": []}}).encode()
    monkeypatch.setattr(datatools.filings, "_get", get)
    out = datatools.sec_search('"sole supplier" "ceased"', 14, ["8-K"])
    assert "of the kinds 8-K" in out and '"sole supplier": 3; "ceased": 812' in out
    n['"sole supplier"'] = 0
    assert "alone" not in datatools.sec_search('"sole supplier"')


def test_too_many_words_are_tried_again_with_fewer(monkeypatch):
    asked = []
    monkeypatch.setattr(explore, "_news", lambda q, at, days, n: asked.append(q) or (["- a | b | c"] if len(q.split()) <= 3 else []))
    out = explore.news_search("工厂 停产 订单 取消 公告", "CN", 5)
    assert asked == ["工厂 停产 订单 取消 公告", "工厂 停产 订单"] and out.startswith("(nothing holds all 5 words; this is what '工厂 停产 订单' brings)")
    asked.clear()
    monkeypatch.setattr(explore, "_news", lambda q, at, days, n: asked.append(q) or [])
    assert "give two or three, and in this country in its own language" in explore.news_search("a b", "KR") and asked == ["a b"]
    asked.clear()
    explore.news_search('"force majeure" plant site:x.example now', "US")
    assert len(asked) == 1                                       # a search with signs in it is somebody's own: not cut up


def test_a_price_that_is_not_there_yet_is_no_standstill(monkeypatch):
    bars = [{"t": dt.datetime(2026, 12, d), "c": 100.0 + d, "v": 1e6, "o": 100.0, "h": 130.0, "l": 100.0} for d in (21, 22, 23, 24)]
    monkeypatch.setattr(market, "bars", lambda *a, **k: bars)
    monkeypatch.setattr(simbroker, "fx_to_usd", lambda s: 1.0)
    monkeypatch.setattr(company, "_get", lambda path, **k: {"timeseries": {"result": []}, "quotes": []})
    assert "no price yet from 2026-12-26 or later: the last one is of 2026-12-24" in company.company("AAPL", since="2026-12-26")
    assert "(close of 22 Dec to 24 Dec)" in company.company("AAPL", since="2026-12-23")


def test_a_row_of_dots_does_not_stop_the_whole_bot():
    import time
    t0 = time.time()
    said = papers.passages("Total revenue " + ". " * 40 + "1,234 and so on. " * 50, "Total revenue " + ". " * 40 + "1,235|. . . .|Company ... sell the plant")
    assert time.time() - t0 < 1 and "0 times" in said


@pytest.mark.parametrize("there, asked", [("the credit agree-\nment ends", "credit agreement ends"), ("a net pro\ufb01t of", "net profit"), ("\u4e3b\u8981\u5ba2\n\u6236\u7532", "\u4e3b\u8981\u5ba2\u6236"), ("\uff11\uff10\u5104\u5186", "10\u5104\u5186"),
                                          ("paid $ 1.5 million", "$1.5 million"), ("made 10 % of", "10% of"), ("\u6cd5\u4eba\u7a0e\u7b49", "\u7a0e")])
def test_the_same_words_written_another_way_are_found(there, asked):
    assert "': 1 time" in papers.passages(papers.clean("Nothing here. " * 60 + there + " and more."), asked)
    assert "0 times" in papers.passages("The therapist met the pair often. " * 30, "the rapist|thepair")


def test_what_was_read_in_part_or_not_at_all_is_said(monkeypatch):
    assert papers.passages("[PDF, 450 pages, the first 400 read]\n" + "word " * 900, "Customer A").startswith("[PDF, 450 pages, the first 400 read] What is in the rest is not known.")
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: httpx.Response(200, content=b"PK\x03\x04" + b"\0" * 900, request=httpx.Request("GET", url)))
    papers._kept.clear()
    for more in ({}, {"find": "Customer A"}):
        out = explore.run_tool("fetch_url", {"url": "https://a.example/t.xlsx"} | more)
        assert out.startswith("NOTHING WAS READ") and "not a page of text" in out


def test_the_secs_own_viewer_is_not_the_paper(monkeypatch):
    from tradebot import datatools
    datatools._sec_text.cache_clear()
    asked = []
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: asked.append(url) or httpx.Response(200, headers={"content-type": "text/html"}, content=("<p>The iPhone</p>" * 90).encode(), request=httpx.Request("GET", url)))
    out = explore.run_tool("sec_document", {"url": "https://www.sec.gov/ix?doc=/Archives/edgar/data/320193/a.htm", "find": "iPhone"})
    assert asked == ["https://www.sec.gov/Archives/edgar/data/320193/a.htm"] and "'iPhone': 90 times" in out


def test_a_long_korean_paper_is_read_chapter_by_chapter(monkeypatch):
    node = lambda n, name: "".join(f"node1['{k}'] = \"{v}\";\n" for k, v in (("text", name), ("id", n), ("rcpNo", 2026), ("dcmNo", 7), ("eleId", n), ("offset", n * 10), ("length", 10), ("dtd", "dart4.xsd")))
    front = 'viewDoc("2026", "7", "1", "10", "10", "dart4.xsd")' + node(1, "Cover") + node(2, "II. Business") + node(3, "III. Money")
    pages = {"eleId=1": "the cover", "eleId=2": "stock of glue", "eleId=3": "customer A is late"}
    monkeypatch.setattr(papers.time, "sleep", lambda s: None)
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, request=httpx.Request("GET", url),
                                                                                content=(front if "/dsaf001/" in url else "<p>" + next(v for x, v in pages.items() if x in url) + " in words</p>" * 9).encode()))
    papers._kept.clear()
    url = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=2026"
    assert "customer A is late" in explore.fetch_url(url, find="customer A") and "chapter of this paper: III. Money" in explore.fetch_url(url)
    monkeypatch.setitem(pages, "eleId=3", "")
    papers._kept.clear()
    real = sources.safe_get
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: real(url) if "eleId=3" not in url else httpx.Response(503, request=httpx.Request("GET", url)))
    assert "not read: III. Money] What is in the rest is not known." in explore.fetch_url(url, find="customer A")


def test_an_old_story_without_a_company_is_closed_and_not_read_again(tmp_path, monkeypatch):
    import datetime as dt

    from tradebot import cards, db, readers
    db.init_db(f"sqlite:///{tmp_path}/t.db")
    fetched = []
    monkeypatch.setattr(readers, "quote", lambda tk: ([], {}))
    monkeypatch.setattr(cards, "_today", lambda d, p: 99)
    monkeypatch.setattr(cards, "_dead", lambda text: fetched.append(text) or False)
    monkeypatch.setattr(cards, "_by_name", lambda t: "")
    day = lambda n: (db.utcnow().date() - dt.timedelta(days=n)).isoformat()
    cid = cards.add("", "short", dict(what="A glue plant that makes 30% of Europe's cartons' glue burned down in Lemgo", source="https://fire.example/lemgo", link="CartonCo buys its glue there and has two weeks of stock",
                                      size="22% of its sales, https://cartonco.example/ar.pdf p. 41", against="It may have a second supplier in Italy", settles="none known", seen=day(40)), "free")
    for hours in (1, 400):
        with db.session() as s:
            s.get(cards.Card, cid).created_at = db.utcnow() - dt.timedelta(hours=hours)
        cards.advance()
    with db.session() as s:
        assert s.get(cards.Card, cid).status == "unread" and not fetched


def test_the_word_search_shows_the_sentence_of_the_best_hits(monkeypatch):
    import json
    datatools._sec_text.cache_clear()
    hit = lambda n, day: {"_id": f"000-26-{n}:q.htm", "_source": {"ciks": [str(n)], "display_names": [f"Firm {n}  (F{n})  (CIK 000{n})"], "file_date": day, "form": "10-Q"}}
    monkeypatch.setattr(datatools.filings, "_get", lambda url: json.dumps({"hits": {"total": {"value": 7}, "hits": [hit(n, f"2026-12-{10 + n}") for n in range(1, 8)]}}))
    asked = page(monkeypatch, "<html>" + "x " * 400 + "our <b>sole supplier</b> of glue ceased to deliver on Monday" + " y" * 400 + "</html>", seen=(seen := [])) or seen
    out = datatools.sec_search('"sole supplier" "ceased"')
    assert out.count("our sole supplier of glue ceased to deliver") == 5 == len(asked) and "Firm 5" in out.splitlines()[1] and "Firm 7" in out.splitlines()[-2]
    monkeypatch.setattr(sources, "safe_get", lambda *a, **k: 1 / 0)
    datatools._sec_text.cache_clear()
    assert datatools.sec_search('"sole supplier"').count("Firm") == 7


def test_a_name_with_its_symbol_and_a_day_long_ago(monkeypatch):
    day = utcnow().replace(hour=0)
    long = [{"t": day - dt.timedelta(days=500 - n), "c": 10.0 + n / 100, "v": 1} for n in range(500)]
    monkeypatch.setattr(market, "bars", lambda s, r="3mo", i="1d": long if r == "2y" else long[-60:] if s == "002900.KS" else 1 / 0)
    monkeypatch.setattr(company, "size", lambda s: {"bars": long[-60:]})
    monkeypatch.setattr(market, "name", lambda s: "TYM")
    out = company.company("TYM 002900.KS", since=(day - dt.timedelta(days=300)).strftime("%Y-%m-%d"))
    assert out.startswith("002900.KS: TYM") and "since the last close before" in out and "+25.0%" in out and "further back" not in out


def _hit(who, cik, form="10-K", day="2026-02-20", doc="a.htm", kind=None):
    return {"_id": f"0000000000-26-00000{cik}:{doc}", "_source": {"ciks": [str(cik)], "display_names": [f"{who} (CIK 000000000{cik})"], "form": form, "file_type": kind or form, "file_date": day}}


def test_who_depends_on(monkeypatch):
    hits = [_hit("BIG SHOP CORP  (BIG)", 1), _hit("SMALL SITES INC  (SML)", 2), _hit("OLD HAND PLC  (OLD)", 3), _hit("Nscale Ltd", 4), _hit("PRIVATE LANDLORD LLC", 5), _hit("SHUT CO  (SHT)", 6)]
    text = {"/1/": "We compete with Nscale and others for 40% of customers.", "/3/": "Before that she served as director of Nscale. Nothing else.",
            "/2/": "The land is large. One customer (Nscale Ward LLC (\u201cNscale\u201d)) accounted for 89.6 % and 88.4 % of total revenues. In 2024 it was 100%. " + "Nscale is a customer. " * 900,
            "/5/": "Nscale is our tenant under a lease of ten years"}

    def paper(url, hour):
        if "/6/" in url:
            raise OSError
        return next(v for k, v in text.items() if k in url)
    monkeypatch.setattr(depends.datatools, "_efts", lambda ask, turns=3: {"hits": hits, "total": {"value": 6}} if "customers" not in ask["q"] else None)
    monkeypatch.setattr(depends.datatools, "_sec_text", paper)
    monkeypatch.setattr(company, "short", lambda s, since=None: f"worth of {s}")
    lines = depends.who_depends_on(' "Nscale" ').splitlines()
    assert lines[0].startswith("5 companies name") and lines[1].startswith("- 89.6% | SMALL SITES INC  (SML) | worth of SML") and "accounted for 89.6 %" in lines[2]
    assert lines[3].startswith("- no per cent | PRIVATE LANDLORD") and "BIG SHOP" in lines[5] and "OLD HAND" in lines[5] and "SHUT CO" in lines[6] and "did not answer" in lines[7]
    monkeypatch.setattr(depends.datatools, "_efts", lambda ask, turns=3: None)
    assert "did not answer" in depends.who_depends_on("Nscale")
    monkeypatch.setattr(depends.datatools, "_efts", lambda ask, turns=3: {"hits": [], "total": {"value": 0}})
    assert "Only companies listed in America" in depends.who_depends_on("Kioti") and depends.who_depends_on(None).startswith("name:")
    assert "who_depends_on" in explore.FREE_SYSTEM and "who_depends_on" in explore._FUNCS and any(t["name"] == "who_depends_on" for t in explore.EXPLORER_TOOLS)


def test_headlines_about_a_customer(monkeypatch):
    monkeypatch.setattr(depends, "table", lambda: {"SK Hynix": {"FORM": [24.5, "20260930", "Formfactor"]}, "Hapag-Lloyd": {"GSL": [21.0, "20251231", "Global Ship"], "XX": [16.0, "20251231", "Small part"]},
                                                   "Ford": {"DAN": [32.0, "20251231", "Dana"]}, "Shell": {"RIG": [12.0, "20251231", "Transocean"]}})
    out = depends.alarms([("SK Hynix seeks Korean probe card suppliers as HBM demand surges - digitimes", "https://a"), ("SK hynix reportedly seeks Korean probe card suppliers as HBM demand surges - Other", "https://b"),
                          ("Hapag Lloyd cancels orders for six ships", "https://c"), ("He could not afford it: stores shut", "https://d"), ("Shell shuts plant", "https://e"), ("Nice weather in Seoul - SK Hynix", ""), (None, None),
                          ("Ford halts F-150 production", "https://f"), ("Ford cuts orders in Spain", ""), ("Ford strike looms at Kentucky factory", ""), ("Ford shuts Cologne plant next summer", "")])
    assert [x.split(" | ")[1] for x in out] == ["Hapag-Lloyd brings Global Ship (GSL) 21% of its sales (to 2025-12)", "SK Hynix brings Formfactor (FORM) 24.5% of its sales (to 2026-09)"] + ["Ford brings Dana (DAN) 32% of its sales (to 2025-12)"] * 4
    assert len(depends.alarms([("Ford axes jobs, halts one plant", ""), ("Hapag Lloyd axes jobs, halts one plant", ""), ("SK Hyn\u0131x halts one plant", "")])) == 2            # two customers, one wording; a Turkish letter

    monkeypatch.setattr(depends, "table", lambda: {})
    assert depends.alarms([("Ford halts F-150 production", "")]) == []


def test_whose_per_cent_it_is():
    said = lambda name, text: depends._said(text, name)[0]
    three = "Our three largest customers, General Motors Company, Ford Motor Company and Stellantis, accounted for 27%, 21% and 16%, respectively, of our annual sales."
    assert (said("General Motors", three), said("Ford", three), said("Stellantis", three)) == (27, 21, 16)
    assert said("Stellantis", "We depend on sales to GM, Ford and Stellantis. Sales to GM were approximately 44% of our net sales in 2025.") is None
    assert said("Walmart", "We sell on Amazon and on others, such as Walmart. In 2025 and 2024, 86% and 92% of our revenue was through Amazon, respectively.") is None
    assert said("Nscale", "In 2025 and 2024 Nscale accounted for 89.6 % and 88.4 % of total revenues, respectively.") == 89.6
    assert said("Amazon", "In 2025 and 2024, approximately 98% and 99%, respectively, of our revenue was through or with the Amazon sales platform.") == 98
    assert said("TikTok", "In 2025 20% and 15% of our revenue was derived from the sale of products on Amazon and TikTok, respectively.") == 15
    assert said("Walmart", "Our two largest customers are Target® and Walmart®, which accounted for 26.6% and 26.1%, respectively, of our net sales in 2025.") == 26.1
    assert said("Walmart", "Walmart Inc. and The Kroger Co., accounted for approximately 36% of volume and 29% of net sales.") is None
    assert depends._said("Applebee's accounted for 22% of our rental revenue.", "Apple") is None


def test_the_table_of_customers_is_there():
    t = depends.table()
    assert t["SK Hynix"]["FORM"][0] > 20 and len(t) > 150 and all(0 < v[0] <= 100 for who in t.values() for v in who.values())


def test_fractions_and_footnote_signs_keep_their_numbers():
    assert papers.clean("5\u00bd% Notes, $5.2\u00b9 billion, 1,234\u00b2, 100\u2460, 25 m\u00b2") == "5 1/2% Notes, $5.2 1 billion, 1,234 2, 100 1, 25 m2"
    t0 = time.time()
    papers.clean("\ufdfa" * 1_000_000)
    assert time.time() - t0 < 20                               # a runaway pattern takes minutes; a busy machine needed 5.2 seconds


def test_a_legal_form_is_no_symbol_and_class_shares_are_found(monkeypatch):
    asked = []
    monkeypatch.setattr(company, "find", lambda n, *a, **k: asked.append(n) or [])
    monkeypatch.setattr(market, "bars", lambda s, *a, **k: [{"t": dt.datetime(2026, 12, 23), "c": 1.0, "v": 1}] if s == "BRK-B" else (_ for _ in ()).throw(LookupError(s)))
    company.company("Banco Santander S.A")
    assert asked == ["Banco Santander S.A"]
    monkeypatch.setattr(company, "size", lambda s: {"bars": [{"t": dt.datetime(2026, 12, 23), "c": 1.0, "v": 1}] * 3})
    monkeypatch.setattr(market, "name", lambda s: s)
    assert company.company("BRK.B").startswith("BRK-B")


def test_sydney_trades_under_its_own_day(monkeypatch):
    monkeypatch.setattr(market, "bars", lambda s, *a, **k: [{"t": dt.datetime(2026, 12, 23, 23), "c": 1.0, "v": 1}, {"t": dt.datetime(2026, 12, 24, 14, 30), "c": 1.0, "v": 1}])
    assert [x["t"].day for x in company._days("BHP.AX", "3mo")][0] == 24 and [x["t"].day for x in company._days("IBM", "3mo")] == [23, 24]


def test_kinds_of_paper_may_come_as_one_word(monkeypatch):
    seen = []
    monkeypatch.setattr(datatools, "_efts", lambda ask, turns=3: seen.append(ask.get("forms")) or {"hits": [], "total": {"value": 0}})
    datatools.sec_search('"x y"', forms="8-K, 10-Q")
    assert seen[0] == "8-K,10-Q"


def test_a_swedish_word_is_found_in_capitals(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/n.db")
    with session() as s:
        s.add(Item(source="notices/NORDIC", external_id="1", title="Bolaget AB: \u00c5TERKALLELSE AV PROGNOS", url="https://x", text="", meta={"company": "Bolaget"}, published_at=utcnow(), observed_at=utcnow()))
    assert len(notices._filed("NORDIC", ["\u00e5terkallelse"], 3)) == 1


def test_search_engines_that_are_down_are_no_empty_result(monkeypatch):
    monkeypatch.setattr(explore.httpx, "get", lambda *a, **k: httpx.Response(503, text="busy", request=httpx.Request("GET", "https://x")))
    out = explore.news_search("two words")
    assert "Not every search engine answered" in out and "no results" not in out


def test_nothing_lately_is_not_nothing_ever(monkeypatch):
    """28 December: a gas scout asked for 30 and 60 days and was told that nobody hangs on Yamal; two shipowners say so in their yearly reports."""
    old, asked = {"_id": "0001-26-1:a.htm", "_source": {"ciks": ["0001578453"], "display_names": ["Dynagas LNG Partners LP  (DLNG)  (CIK 0001578453)"], "file_date": "2026-04-08", "form": "20-F", "file_type": "20-F"}}, []

    def efts(ask, turns=3):
        asked.append(ask["startdt"])
        far = dt.date.fromisoformat(ask["startdt"]) < datatools.utcnow().date() - dt.timedelta(days=300)
        return {"hits": [old] if far else [], "total": {"value": int(far)}}
    monkeypatch.setattr(datatools, "_efts", efts)
    monkeypatch.setattr(datatools, "_sec_text", lambda url, hour: "Yamal accounted for 35% of our total revenues.")
    said = datatools.sec_search('"Yamal"', days=30)
    assert said.startswith("Nothing in the last 30 days. OLDER ones, 1 in") and "Dynagas" in said
    asked.clear()
    depends.who_depends_on("Yamal", days=30)
    assert asked and all(dt.date.fromisoformat(a) <= datatools.utcnow().date() - dt.timedelta(days=400) for a in asked)


def test_half_a_search_engine_down_does_not_end_the_search(monkeypatch):
    """28 December: Bing sent some requests round the corner (307), the search stopped at the first try and the scout wrote "reason not found"."""
    asked = []

    def get(url, **k):
        asked.append((url[:20], k.get("follow_redirects")))
        if "bing" in url:
            raise httpx.HTTPStatusError("Redirect response '307' for url 'https://www.bing.com/news/search?q=a+very+long+address'", request=None, response=None)
        words = url.split("q=")[1].split("+when")[0].split("&")[0].count("+") + 1
        item = "<item><title>Generac rises on grid rules</title><pubDate>Thu, 24 Dec 2026 10:00:00 GMT</pubDate></item>" if words <= 2 else ""
        return httpx.Response(200, text=f"<rss version='2.0'><channel>{item}</channel></rss>", request=httpx.Request("GET", url))
    monkeypatch.setattr(explore.httpx, "get", get)
    said = explore.news_search("Generac grid equipment rule jump")
    assert "Generac rises on grid rules" in said and "nothing holds all 5 words" in said and all(f for _, f in asked)
    said = explore.news_search("one two three")
    assert "no sign that nothing happened" not in said or "HTTPStatusError" in said
    monkeypatch.setattr(explore.httpx, "get", lambda url, **k: (_ for _ in ()).throw(httpx.ConnectError("x")))
    assert explore.news_search("Generac").count("failed") == 2 and "no sign that nothing happened" in explore.news_search("Generac")
