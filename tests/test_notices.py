"""The scouts' first-hand sources: company notices of ten exchanges, papers in their own language, PDFs."""
import datetime as dt
import io
import json
import re
import time
import types

import httpx
import pytest

from tradebot import explore, notices, papers, pulse, sources


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(notices, "_kept", {})
    monkeypatch.setattr(papers, "time", types.SimpleNamespace(sleep=lambda s: None, time=time.time))
    monkeypatch.setattr(pulse, "time", types.SimpleNamespace(sleep=lambda s: None))


def reply(body, url="https://x.example/", code=200, **h):
    return httpx.Response(code, content=body if isinstance(body, bytes) else body.encode() if isinstance(body, str) else json.dumps(body).encode(), headers=h, request=httpx.Request("GET", url))


def answers(monkeypatch, body, seen=None):
    monkeypatch.setattr(pulse, "_get", lambda url, **k: (seen.append((url, k)) if seen is not None else None) or reply(body, url))


KOREA = """<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>x</title>
<item><title>(유가)한빛조선 - 임원ㆍ주요주주특정증권등소유상황보고서</title><link>https://dart.example/1</link><pubDate>Mon, 28 Dec 2026 01:00:00 GMT</pubDate></item>
<item><title>(코스닥)새별 - 기타 안내사항</title><link>https://dart.example/2</link><pubDate>Mon, 28 Dec 2026 02:00:00 GMT</pubDate></item>
<item><title>(유가)한빛조선 - 생산중단</title><link>https://dart.example/3</link><pubDate>Mon, 28 Dec 2026 03:00:00 GMT</pubDate></item></channel></rss>"""


def test_what_stopped_comes_first_and_the_routine_is_left_out_but_counted(monkeypatch):
    answers(monkeypatch, KOREA)
    head, *lines = notices.company_notices("kr").splitlines()
    assert "3 notices" in head and "2 left after the daily routine" in head
    assert "[KOSPI] 한빛조선 | 생산중단 | https://dart.example/3" in lines[0] and "새별" in lines[1] and len(lines) == 2


def test_with_a_word_the_routine_can_be_found_too(monkeypatch):
    answers(monkeypatch, KOREA)
    assert "특정증권등" in notices.company_notices("KR", "임원, 배당") and "1 with 임원 or 배당" in notices.company_notices("KR", "임원, 배당")


def test_a_list_is_asked_for_once_in_a_quarter_of_an_hour(monkeypatch):
    seen = []
    answers(monkeypatch, KOREA, seen)
    for _ in range(3):
        notices.company_notices("KR")
    assert len(seen) == 1


def test_a_board_that_does_not_answer_says_so_and_is_asked_again(monkeypatch):
    monkeypatch.setattr(pulse, "_get", lambda url, **k: (_ for _ in ()).throw(httpx.ConnectError("reset")))
    said = notices.company_notices("JP")
    assert "does not answer now" in said and "no sign that nothing happened" in said
    answers(monkeypatch, {"items": []})
    assert "the list is empty at this hour" in notices.company_notices("JP")


def test_a_country_without_a_list_and_the_ones_that_share_one(monkeypatch):
    assert "No list for PL" in notices.company_notices("PL") and "news_search with country" in notices.company_notices("PL")
    seen = []
    answers(monkeypatch, {"results": {"item": [{"published": "2026-12-28 09:00:00", "company": "Kran AB", "market": "Main Market, Stockholm", "headline": "Kran AB: production halted", "messageUrl": "https://n.example/1"}]}}, seen)
    assert "Kran AB [Stockholm] | Kran AB: production halted" in notices.company_notices("se") and "nasdaq" in seen[0][0]


@pytest.mark.parametrize("country,body,want", [
    ("JP", {"items": [{"Tdnet": {"pubdate": "2026-12-28 15:00:00", "company_name": "瑞光", "company_code": "62790", "title": "業績予想の修正", "document_url": "https://w.example/rd.php?https://www.release.tdnet.info/a.pdf"}}]},
     "瑞光 6279.T | 業績予想の修正 | https://www.release.tdnet.info/a.pdf"),
    ("TW", [{"發言日期": "1151228", "公司代號": "3037", "公司名稱": "欣興", "主旨 ": "停工", "說明": "1.事實"}], "欣興 3037.TW | 停工 | 1.事實"),
    ("HK", {"newsInfoLst": [{"relTime": "28/12/2026 19:29", "stock": [{"sc": "02002", "sn": "SUNSHINE PAPER"}], "title": "DELAY IN RESULTS", "sTxt": "Announcements and Notices - [Delay]", "webPath": "/a.pdf"}]},
     "SUNSHINE PAPER 2002.HK | DELAY IN RESULTS [Delay] | https://www1.hkexnews.hk/a.pdf"),
    ("AU", '<tr><td>AQZ</td><td>24/12/2026 <br>12:07 pm</td><td><img src="p.svg"></td><td><a href="/asx/v2/x.do?idsId=1">Contract cancelled<br>2 pages PDF</a></td></tr>',
     "AQZ.AX | price sensitive: Contract cancelled | https://www.asx.com.au/asx/v2/x.do?idsId=1"),
    ("NO", {"data": {"messages": [{"publishedTime": "2026-12-28T07:00:00", "issuerName": "Cadeler", "issuerSign": "CDLR", "title": "Contract", "messageId": 7}]}}, "Cadeler CDLR.OL | Contract | https://newsweb.oslobors.no/message/7"),
    ("GB", '<tr><td>28 Dec 07:00</td><td>RNS</td><td>Glue plc (GLU)</td><td><a class="announcement-link" href="https://i.example/1">Trading update</a></td></tr>', "Glue plc GLU.L | Trading update | https://i.example/1"),
    ("FR", {"results": [{"uin_dat_amf": "2026-12-23T17:15:38+00:00", "identificationsociete_iso_nom_soc": "EUROPLASMA", "informationdeposee_inf_tit_inf": "Retard du projet"}]}, "EUROPLASMA () | Retard du projet")])
def test_each_board_is_read_into_the_same_four_columns(monkeypatch, country, body, want):
    answers(monkeypatch, body)
    assert want in notices.company_notices(country, days=1)


# news in the language of the place

def _searches(monkeypatch, titles=("Fabryka stoi",)):
    seen = []
    rss = "<rss><channel>" + "".join(f"<item><title>{t}</title><link>https://p.example/1</link><pubDate>Mon, 28 Dec 2026 02:00:00 GMT</pubDate></item>" for t in titles) + "</channel></rss>"
    monkeypatch.setattr(explore.httpx, "get", lambda url, **k: seen.append((url, k.get("params") or {})) or reply(rss, url))
    return seen


def test_when_one_of_taiwans_two_exchanges_is_down_the_other_still_counts(monkeypatch):
    row = {"發言日期": "1151228", "公司代號": "3037", "公司名稱": "欣興", "主旨 ": "停工", "說明": "1.事實"}
    down = {"tpex"}

    class Answer:
        def json(self):
            return [row]

    def get(url, **k):
        if any(d in url for d in down):
            raise httpx.ConnectError("525")
        return Answer()
    monkeypatch.setattr(pulse, "_get", get)
    assert [r[1] for r in notices._taiwan(2)] == ["欣興 3037.TW"]
    down.add("twse")
    with pytest.raises(httpx.ConnectError):                                 # both down is a list that did not answer, not a quiet day
        notices._taiwan(2)


def test_news_of_a_country_is_asked_for_in_its_own_edition(monkeypatch):
    seen = _searches(monkeypatch)
    assert "Fabryka stoi" in explore.news_search("pożar", "pl", 3)
    assert seen[0][1]["setmkt"] == "pl-PL" and seen[0][1]["cc"] == "PL" and "ceid=PL%3Apl" in seen[1][0] and "when%3A3d" in seen[1][0]
    seen.clear()
    explore.news_search("helium")
    assert "setmkt" not in seen[0][1] and "qft" not in seen[0][1] and "ceid=US%3Aen" in seen[1][0] and "when" not in seen[1][0]


def test_an_empty_search_in_the_wrong_language_says_why(monkeypatch):
    _searches(monkeypatch, ())
    assert "own language" in explore.news_search("factory halt", "KR") and "own language" not in explore.news_search("factory halt", "AU")
    assert "no edition for XX" in explore.news_search("x", "XX")


def test_gdelt_refusing_is_not_the_same_as_finding_nothing(monkeypatch):
    monkeypatch.setattr(explore.httpx, "get", lambda url, **k: reply("Please limit requests to one every 5 seconds", url))
    said = explore.gdelt_search("port strike")
    assert "did not answer" in said and "limit requests" in said and "no results" not in said
    monkeypatch.setattr(explore.httpx, "get", lambda url, **k: reply({}, url))
    assert explore.gdelt_search("port strike") == "no results"


# papers

def _pdf(words="Production at the Lemgo plant stops on 4 January 2027 for at least six weeks, says the board of Glue AG"):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib.figure import Figure
    with matplotlib.rc_context({"pdf.fonttype": 42}):
        f, b = Figure(figsize=(12, 3)), io.BytesIO()
        f.text(.02, .5, words)
        f.savefig(b, format="pdf")
    return b.getvalue()


def test_a_pdf_is_opened_as_text_for_a_scout(monkeypatch):
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: reply(_pdf(), url))
    said = explore.fetch_url("https://x.example/notice.pdf")
    assert "[PDF, 1 pages]" in said and "stops on 4 January 2027" in said and "%PDF" not in said


def test_a_broken_pdf_is_said_to_be_one():
    assert "could not be read" in papers.pdf_text(b"%PDF-1.7 rubbish") and "no text in it" in papers.pdf_text(_pdf(" "))


def test_a_pdf_that_never_ends_is_left(monkeypatch):
    monkeypatch.setattr(papers, "_READER", "import time; time.sleep(30)")
    assert "too long" in papers.pdf_text(b"%PDF-", seconds=.3)


@pytest.mark.parametrize("url,shell,asked", [
    ("https://dart.fss.or.kr/dsaf001/main.do?rcpNo=5", 'x viewDoc("5", "77", "0", "0", "0", "HTML", "")', "https://dart.fss.or.kr/report/viewer.do?rcpNo=5&dcmNo=77&eleId=0&offset=0&length=0&dtd=HTML"),
    ("https://www.asx.com.au/asx/v2/statistics/displayAnnouncement.do?display=pdf&idsId=1", '<input name="pdfURL" value="https://announcements.asx.com.au/asxpdf/1.pdf">', "https://announcements.asx.com.au/asxpdf/1.pdf"),
    ("https://newsweb.oslobors.no/message/689784", "You need to enable JavaScript", "https://api3.oslo.oslobors.no/v1/newsreader/message?messageId=689784")])
def test_three_registers_that_show_an_empty_shell_hand_over_the_paper(monkeypatch, url, shell, asked):
    seen = []
    monkeypatch.setattr(sources, "safe_get", lambda u, *a, **k: seen.append(u) or reply(shell if u == url else "the paper itself", u))
    assert papers.fetch(url).text == "the paper itself" and seen[-1] == asked


def test_a_door_that_is_shut_once_is_tried_again_but_a_forbidden_address_is_not(monkeypatch):
    seen = []

    def shut(u, *a, **k):
        seen.append(u)
        if len(seen) < 3:
            raise httpx.RemoteProtocolError("Server disconnected")
        return reply("open", u)
    monkeypatch.setattr(sources, "safe_get", shut)
    assert papers.fetch("https://dart.example/").text == "open" and len(seen) == 3
    monkeypatch.setattr(sources, "safe_get", lambda u, *a, **k: seen.append(u) or (_ for _ in ()).throw(ValueError("inside our own network")))
    with pytest.raises(ValueError):
        papers.fetch("http://169.254.169.254/")
    assert len(seen) == 4


def test_a_page_that_shows_a_program_nothing_says_so(monkeypatch):
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: reply("<html><body><p>Just a moment...</p></body></html>", url))
    assert "shows a program little or nothing" in explore.fetch_url("https://closed.example/")


def test_scouts_are_offered_the_new_sources():
    names = [t["name"] for t in explore.EXPLORER_TOOLS]
    assert {"company_notices", "company", "news_search", "fetch_url"} <= set(names) == set(names) and {"company_notices", "company"} <= set(explore._FUNCS)
    assert "country" in next(t for t in explore.EXPLORER_TOOLS if t["name"] == "news_search")["input_schema"]["properties"]


# ---------- every notice comes in by itself ----------

@pytest.mark.parametrize("board, text, utc", [
    ("JP", "2026-12-28 18:15", "2026-12-28 09:15"), ("KR", "28 Dec 2026 10:02", "2026-12-28 10:02"), ("HK", "28/12/2026 19:48", "2026-12-28 11:48"), ("AU", "24/12/2026 4:28 pm", "2026-12-24 05:28"),
    ("GB", "28 Dec 2026 07:15 AM", "2026-12-28 07:15"), ("NO", "2026-12-28T07:00", "2026-12-28 07:00"), ("NORDIC", "2026-12-28 09:00", "2026-12-28 08:00"), ("BR", "2026-12-21", "2026-12-21 15:00"),
    ("TW", "1151227", "2026-12-27 04:00"), ("FR", "2026-12-23T17:00", "2026-12-23 17:00")])
def test_every_list_writes_the_time_in_its_own_way(board, text, utc):
    assert str(notices.when(board, text))[:16] == utc


def test_a_time_nobody_understands_is_no_time():
    assert notices.when("JP", "昨日") is None


@pytest.fixture
def boards(monkeypatch, tmp_path):
    from tradebot import db
    db.init_db(f"sqlite:///{tmp_path}/t.db")
    opened, lists = [], {}
    monkeypatch.setattr(notices, "BOARDS", {b: (lambda days, b=b: lists[b] if not isinstance(lists[b], Exception) else (_ for _ in ()).throw(lists[b])) for b in ("KR", "TW", "AU")})
    monkeypatch.setattr(notices, "time", types.SimpleNamespace(time=lambda: 0, sleep=lambda s: None))
    monkeypatch.setattr(notices.papers, "text", lambda url: opened.append(url) or "공장이 멈췄다 " * 20)
    lists.update(KR=[("28 Dec 2026 10:02", "[KOSPI] 한빛조선", "생산중단", "https://k/1"), ("28 Dec 2026 10:03", "[KOSPI] 새별", "기타 안내사항", "https://k/2"), ("28 Dec 2026 10:04", "[KOSPI] 새별", "자기주식 취득", "https://k/3")],
                 TW=[("1151228", "甲 1234.TW", "本公司停工 | 說明", "https://t/all"), ("1151228", "乙 5678.TW", "本公司停工 | 其他", "https://t/all")], AU=httpx.ConnectError("shut"))
    return lists, opened


def items():
    from tradebot.db import Item, select, session
    with session() as db:
        return db.scalars(select(Item).order_by(Item.id)).all()


def test_every_notice_comes_in_once_the_loud_ones_with_their_paper_and_the_routine_not_at_all(boards):
    lists, opened = boards
    assert notices.collect() == {"KR": 2, "TW": 2, "AU": -1}            # a board that is shut costs only itself
    got = {i.title: i for i in items()}
    assert set(got) == {"[KOSPI] 한빛조선: 생산중단", "[KOSPI] 새별: 기타 안내사항", "甲 1234.TW: 本公司停工 | 說明", "乙 5678.TW: 本公司停工 | 其他"}      # two of Taiwan's share one address
    stopped = got["[KOSPI] 한빛조선: 생산중단"]
    assert opened == ["https://k/1"] and "멈췄다" in stopped.text and stopped.source == "notices/KR" and stopped.source_tier == 1 and str(stopped.published_at) == "2026-12-28 10:02:00"
    notices._kept.clear()
    lists["AU"] = [("28/12/2026 4:28 pm", "XYZ.AX", "Suspension from quotation", "https://a/1")]
    assert notices.collect() == {"KR": 0, "TW": 0, "AU": 1} and opened == ["https://k/1", "https://a/1"]


def test_what_cannot_be_opened_in_one_turn_waits_for_the_next(boards, monkeypatch):
    lists, opened = boards
    monkeypatch.setattr(notices, "OPENED", 2)
    lists["KR"] = [("28 Dec 2026 10:02", "[KOSPI] 한빛조선", "생산중단", f"https://k/{n}") for n in range(5)]
    assert [notices.collect()["KR"] for _ in range(4)] == [2, 2, 1, 0] and len(set(opened)) == 5


def test_a_paper_that_cannot_be_read_does_not_lose_the_notice(boards, monkeypatch):
    monkeypatch.setattr(notices.papers, "text", lambda url: (_ for _ in ()).throw(httpx.ReadTimeout("slow")))
    assert [notices.collect()["KR"] for _ in range(4)] == [1, 0, 1, 0] and len(items()) == 4 and not any(i.text for i in items() if i.source != "notices/TW")       # two more turns, then without its text. Taiwan's list brings its own


def test_the_first_filter_is_told_what_a_notice_is_and_nothing_else_changes_for_the_rest(boards, monkeypatch):
    from tradebot import brain, collectors
    monkeypatch.setattr(collectors, "utcnow", lambda: dt.datetime(2026, 12, 28, 12))      # the notices are of that day; older than a week they would not be asked about
    notices.collect()
    collectors.store([dict(source="news/x", source_tier=2, external_id="n", title="Something", text="…")])
    asked = []
    monkeypatch.setattr(brain, "claude", lambda: types.SimpleNamespace(parse=lambda purpose, model, system, body, out, **k: asked.append(body) or out(
        kind="official", tickers=["010620.KS"], driver="yard stopped", novelty=.9, materiality=.9, urgency="now", reason="r")))
    brain.triage_pending()
    assert len(asked) == 5 and sum("who ELSE it hits" in b for b in asked) == 4 and any("한빛조선" in b for b in asked) and not any("who ELSE" in b for b in asked if "news/x" in b)      # asked side by side, in any order


def test_empty_placeholders_and_calendar_entries_are_routine_but_events_are_not():
    dull = ["An announcement has just been published by the issuer in the Chinese section of this website, a corresponding version of which may or may not be published",
            "price sensitive: Distribution Timetable & Estimated Distribution Announcement", "Notification regarding unquoted securities - DBF", "Ilkka Oyj -Johdon liiketoimet",
            "transactions by persons discharging managerial responsibilities", "Dates for Nobia's financial reports in 2027", "배당락 (주식배당)"]
    event = ["Fire at the distribution centre in Lyon", "price sensitive: Exclusive distribution agreement terminated", "ADVANCE PAYMENT FOR EQUIPMENT PROCUREMENT AND NON-COMPLIANCE WITH THE LISTING RULES",
             "부도발생(종속회사의주요경영사항)", "당社グループの業務システムへの不正アクセス", "UPDATE ON THE GLOBAL OFFERING POSTPONEMENT"]
    assert all(notices.DULL.search(t) for t in dull) and not any(notices.DULL.search(t) for t in event)


LONG = "Nothing of note. " * 4000 + "Sales to Customer\u00a0A were 31% of revenue. " + "Boilerplate. " * 5000 + "The loan from Harbour Bank falls due on 14 March 2027. " + "More of it. " * 3000


def test_a_word_is_found_in_a_paper_however_long_it_is():
    said = papers.passages(LONG, "customer a|harbour bank")
    assert "31% of revenue" in said and "14 March 2027" in said and len(said) < 3000 and "'customer a': 1 time;" in said
    at = int(said.split("[at ")[1].split("]")[0])
    assert "Customer" in LONG[at:at + 900]                                  # the place it names is the place in the paper


def test_words_that_do_not_stand_together_are_found_when_they_stand_close():
    said = papers.passages(LONG, "Harbour Bank loan due")
    assert "all of its words close together" in said and "14 March 2027" in said
    assert "0 times" in papers.passages(LONG, "Zebra") and "another word" in papers.passages(LONG, "Zebra")
    assert "give the words" in papers.passages(LONG, " | ")


def test_many_places_are_shown_a_page_at_a_time_and_none_is_lost():
    text, seen, start = "".join(f"{'filler ' * 200}the pump number {n:03d} broke. " for n in range(60)), set(), 0
    for _ in range(20):
        said = papers.passages(text, "pump number", start, room=4000)
        assert len(said) < 5000
        seen |= {int(x) for x in re.findall(r"pump number (\d{3})", said)}
        if "start=" not in said:
            break
        start = int(said.rsplit("start=", 1)[1].rstrip("]"))
    assert seen == set(range(60))


def test_a_scout_searches_a_web_page_and_it_is_loaded_once(monkeypatch):
    papers._kept.clear()
    asked = []
    page = "<html><script>var customer = 1</script><table><tr><td>Largest customer&#8217;s share</td><td>44%</td></tr></table>" + "<p>word</p>" * 3000 + "</html>"
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: asked.append(url) or reply(page, url))
    for find in ("largest customer's share", "44%"):
        said = explore.run_tool("fetch_url", {"url": "https://x.example/report", "find": find})
        assert "44%" in said and "var customer" not in said
    assert len(asked) == 1


def test_a_long_pdf_is_searched_to_its_last_page(monkeypatch):
    papers._kept.clear()
    monkeypatch.setattr(papers, "PAGES", 0)
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: reply(_pdf(), url))
    assert "stops on 4 January 2027" not in explore.fetch_url("https://x.example/notice.pdf")
    assert "4 January 2027" in explore.run_tool("fetch_url", {"url": "https://x.example/notice.pdf", "find": "4 January"})


def test_turning_the_pages_of_a_filing_skips_nothing(monkeypatch):
    from tradebot import datatools
    datatools._sec_text.cache_clear()
    words = " ".join(f"w{n}" for n in range(6000)) + ' "quoted" caf\u00e9'
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: reply(words, url))
    got, start = "", 0
    while True:
        page = json.loads(explore.run_tool("sec_document", {"url": "https://www.sec.gov/x.htm", "start": start}))
        got += page["text"]
        if "more" not in page:
            break
        start = int(re.search(r"start=(\d+)", page["more"])[1])
    assert got == words
    assert "w5999" in explore.run_tool("sec_document", {"url": "https://www.sec.gov/x.htm", "find": "w5999"})
