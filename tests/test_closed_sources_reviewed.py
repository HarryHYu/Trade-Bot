"""Review of 29 December 2026 of the list `closed` (config/sources.yaml) and of the robots.txt that is read before a page is opened. Written against the first version of both, where nearly all of it failed;
what passed there stands here so that it stays so."""
import datetime as dt
import logging
import threading
import time
from types import SimpleNamespace

import httpx
import pytest
import yaml
from conftest import REAL_CLOSED, REAL_ROBOTS

from tradebot import collectors, config, db, explore, health, notices, papers, pulse, sources
from tradebot.config import load_yaml

FILE = config.get_settings().config_dir / "sources.yaml"


@pytest.fixture(autouse=True)
def real_list(tmp_path, monkeypatch, every_door_open):
    db.init_db(f"sqlite:///{tmp_path}/c.db")
    monkeypatch.setattr(sources, "closed", REAL_CLOSED)
    monkeypatch.setattr(notices, "_kept", {})
    monkeypatch.setattr(notices.time, "sleep", lambda s: None)
    monkeypatch.setattr(sources, "_addresses", lambda h, p: ["93.184.216.34"])


def written(monkeypatch, value):
    """The settings file with this under `closed`; ... for no such key."""
    cfg = {"robots_not_asked": []} | ({} if value is ... else {"closed": value})
    monkeypatch.setattr(sources, "load_yaml", lambda name: cfg)


def server(monkeypatch, pages):
    """A web of these pages: address -> (status, headers, words). What is asked for is written down."""
    asked = []

    class Reply:
        def __init__(self, url):
            code, headers, body = pages.get(url, (404, {}, ""))
            self.r = httpx.Response(code, headers=headers, text=body, request=httpx.Request("GET", url))
            self.r.next_request = httpx.Request("GET", headers["location"]) if "location" in headers else None

        def __enter__(self):
            return self.r

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(sources.httpx, "stream", lambda m, url, **k: asked.append(str(url)) or Reply(str(url)))
    return asked


# ---------- the address ----------

@pytest.mark.parametrize("url", [
    "https://dart.fss.or.kr//report/viewer.do?rcpNo=1", "https://dart.fss.or.kr/%72eport/viewer.do", "https://dart.fss.or.kr/api/../report/viewer.do", "https://dart.fss.or.kr/Report/viewer.do",
    "https://www\u3002asx\u3002com\u3002au/x", "https://web.archive.org/web/2026/https://www.asx.com.au/asxpdf/1.pdf", "https://r.jina.ai/https://www.release.tdnet.info/inbs/1.pdf"])
def test_another_way_of_writing_the_address_opens_no_door(url):
    assert sources.closed(url)


@pytest.mark.parametrize("url", ["https://dart.fss.or.kr/api/todayRSS.xml", "https://dart.fss.or.kr/", "https://example.com/news?from=https://www.asx.com.au/x", "https://web.archive.org/web/2026/https://example.com/",
                                 "https://nvidia.com.example.com/", "http://[bad", "", None, "no address"])
def test_what_is_open_stays_open_and_nonsense_is_no_error(url):
    assert sources.closed(url) == ""


def test_one_broken_link_does_not_cost_the_whole_list(monkeypatch):
    monkeypatch.setitem(notices.BOARDS, "FR", lambda days: [("2026-12-28T10:00", "A", "Incendie", "http://[bad"), ("2026-12-28T10:00", "B", "Contrat", "https://fr.ftp.opendatasoft.com/b.pdf")])
    monkeypatch.setattr(papers, "text", lambda url: (_ for _ in ()).throw(ValueError("bad address")))
    notices._board("FR")
    with db.session() as s:
        assert [x.title for x in s.scalars(db.select(db.Item))] == ["B: Contrat"]        # A waits for its second try


def test_a_redirect_into_a_closed_page_is_not_followed(monkeypatch):
    asked = server(monkeypatch, {"https://short.example/1": (302, {"location": "https://dart.fss.or.kr//report/viewer.do?rcpNo=1"}, "")})
    with pytest.raises(papers.Refused, match="closed to programs"):
        papers.fetch("https://short.example/1")
    assert not [u for u in asked if "dart" in u]


# ---------- the settings file ----------

@pytest.mark.parametrize("line", ["asx.com.au", {"at": "asx.com.au"}, {"at": "https://www.asx.com.au/", "why": "x"}, {"at": "ASX.com.au", "why": "x"}, {"at": "*.asx.com.au", "why": "x"}])
def test_a_line_written_a_little_differently_closes_all_the_same(monkeypatch, line):
    written(monkeypatch, [line])
    assert sources.closed("https://www.asx.com.au/x") and not sources.closed("https://example.com/x")


@pytest.mark.parametrize("value", [[{"host": "asx.com.au", "why": "x"}, {"at": "investegate.co.uk", "why": "x"}], [{"at": None}, "investegate.co.uk"], [7, "investegate.co.uk"], [{"at": "asx,com,au"}, "investegate.co.uk"]])
def test_a_line_that_cannot_be_read_stops_nothing_and_is_said_aloud(monkeypatch, value):
    written(monkeypatch, value)
    assert sources.closed("https://www.investegate.co.uk/x") and sources.closed("https://example.com/x") == ""
    monkeypatch.setattr(health, "_behind", lambda: [])
    assert "line not understood" in health.problems()["closed"]


def test_a_list_that_is_missing_is_said_aloud(monkeypatch):
    monkeypatch.setattr(health, "_behind", lambda: [])
    assert "closed" not in health.problems()                   # the file as it is
    written(monkeypatch, ...)
    assert "missing" in health.problems()["closed"] and sources.closed("https://example.com/") == ""


def test_an_empty_list_is_a_decision_and_no_fault(monkeypatch):
    written(monkeypatch, [])
    assert not sources.closed_faults() and not sources.closed("https://www.asx.com.au/x")


def test_a_file_that_cannot_be_read_does_not_stop_every_fetch(monkeypatch):
    monkeypatch.setattr(sources, "load_yaml", lambda name: (_ for _ in ()).throw(yaml.YAMLError("marks of a merge")))
    assert sources.closed("https://example.com/") == "" and "cannot be read" in sources.closed_faults()[0]


def test_taking_the_sign_away_closes_a_doubtful_source():
    """The file says "take the # away to close one": with the sign alone gone the line stood one place too far to the right, and the whole file did not parse."""
    text = FILE.read_text()
    lines = [x for x in text.splitlines() if x.lstrip().startswith("#") and "- {at:" in x]
    assert len(lines) >= 8
    for x in lines:
        assert len(yaml.safe_load(text.replace(x, x.replace("#", "", 1)))["closed"]) == len(load_yaml("sources.yaml")["closed"]) + 1


# ---------- what else hangs on it ----------

def test_every_board_can_be_closed_with_one_line(monkeypatch):
    """The owner still has to decide about Hong Kong: with a line for it the list would have "not answered" for ever, with an alarm each week."""
    assert set(notices._AT) == set(notices.BOARDS)
    monkeypatch.setattr(sources, "closed", lambda url: "x" if "hkexnews" in url or "tpex" in url else "")
    assert notices.barred("HK") and not notices.barred("TW") and not notices.barred("JP")
    old = dt.datetime(2026, 11, 2)
    assert "silent notices/HK" not in health.silent({"notices/HK": old, "notices/JP": old}, dt.datetime(2026, 12, 29))


@pytest.mark.parametrize("board, url, title", [("JP", "https://www.release.tdnet.info/inbs/1.pdf", "工場火災に関するお知らせ"), ("KR", "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=1", "생산중단"), ("FR", "https://fr.ftp.opendatasoft.com/1.pdf", "Incendie")])
def test_titles_come_in_without_their_papers_also_those_that_waited(monkeypatch, board, url, title):
    at = f"{db.utcnow() - dt.timedelta(days=1):%Y-%m-%d %H:%M}"                  # what is older than a week counts as sorted already
    monkeypatch.setitem(notices.BOARDS, board, lambda days: [(at, "Firm", title, url)])
    monkeypatch.setattr(papers, "text", lambda u: pytest.fail(f"asked {u}"))
    with db.session() as s:
        db.kv_set(s, f"notices_waiting_{board}", f'{{"abc": [1, ["{at}", "Other", "{title}", "{url}"]]}}')
    assert notices._board(board) == 2 and notices._board(board) == 0
    with db.session() as s:
        assert db.kv_get(s, f"notices_waiting_{board}") == "{}" and all(x.text == "" and not x.triaged for x in s.scalars(db.select(db.Item)))


def test_a_scout_who_gets_titles_is_told_that_their_papers_are_closed(monkeypatch):
    monkeypatch.setattr(notices, "_filed", lambda *a: [])
    monkeypatch.setitem(notices.BOARDS, "JP", lambda days: [("2026-12-28 10:00", "Firm 1234.T", "工場火災", "https://www.release.tdnet.info/inbs/1.pdf")])
    monkeypatch.setitem(notices.BOARDS, "BR", lambda days: [("2026-12-28", "Firma", "Fato Relevante", "https://www.rad.cvm.gov.br/1")])
    assert "do not open them" in notices.company_notices("JP").splitlines()[0] and "do not open them" not in notices.company_notices("BR")


def test_scouts_are_not_sent_to_the_lists_that_are_shut():
    shut = {b for b in notices.BOARDS if notices.barred(b)}
    assert shut == {"AU", "NO", "GB"} and all(b in notices.TOOL["description"].split("shuts programs out")[1].split(":")[0] for b in shut)
    assert "Seoul to Oslo" not in explore.FREE_SYSTEM and "AU" not in notices.company_notices("PL").split("There are: ")[1].split(" (")[0].split(", ")


def test_a_scout_reads_that_it_must_look_elsewhere_and_not_for_a_copy():
    said = explore.fetch_url("https://www.asx.com.au/asxpdf/1.pdf")
    assert "NOTHING WAS READ" in said and "copy of it in an archive" in said and "Other papers have the same story" in said
    assert "opendart" not in explore.fetch_url("https://dart.fss.or.kr/dsaf001/main.do?rcpNo=1")          # a way that needs a key we do not have
    assert all("closed to programs" in explore.explorer_system(k) for k in ("free", "event", "diary"))


def test_a_closed_feed_or_page_is_no_failure(monkeypatch, caplog):
    """A watched page in the database stays there: neither asked, nor in the log every ten minutes, nor in the list of sources that are to be repaired."""
    monkeypatch.setattr(sources, "closed", lambda url: "robots.txt" if "/shut" in url else "")
    asked = []
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: asked.append(url) or httpx.Response(200, content=b'<rss version="2.0"><channel><title>x</title></channel></rss>'))
    with caplog.at_level(logging.INFO):
        collectors.rss([{"name": f"f{i}", "url": f"https://one.example/shut{i}"} for i in range(4)] + [{"name": "open", "url": "https://one.example/open"}])
    assert asked == ["https://one.example/open"] and not caplog.text
    with db.session() as s:
        s.add(db.Source(kind="web_page", key="https://a.example/shut", name="a.example", tier=2, created_at=db.utcnow() - dt.timedelta(days=30)))
        s.add(db.Source(kind="web_page", key="https://a.example/b", name="b", tier=2, created_at=db.utcnow() - dt.timedelta(days=30)))
    assert health.never() == {"web/a.example": "not asked any more, closed to programs: robots.txt", "web/b": "never"}


def test_a_search_engine_that_is_closed_did_not_fail(monkeypatch):
    """"Not every search engine answered ... Ask again later" would stand under every search without a hit, for ever."""
    monkeypatch.setattr(explore.httpx, "get", lambda url, **k: httpx.Response(200, text="<rss/>", request=httpx.Request("GET", url)) if "google" in url else pytest.fail(f"asked {url}"))
    written(monkeypatch, [{"at": "bing.com", "why": "x"}])
    assert explore.news_search("a b").startswith("no results in US")
    written(monkeypatch, [{"at": "bing.com", "why": "x"}, {"at": "google.com", "why": "x"}])
    assert "switched off" in explore.news_search("a b")


def test_an_hour_whose_count_failed_is_asked_again(monkeypatch):
    monkeypatch.setattr(collectors, "_asked_in", {})
    for x in ("rss", "alpaca_news", "fda_letters", "roblox_games", "reddit", "youtube"):
        monkeypatch.setattr(collectors, x, lambda *a, **k: 0)
    monkeypatch.setattr(sources, "seed_from_config", lambda: 0)
    tries = []

    class Down:
        def __init__(self, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False

        def get(self, url, **k):
            tries.append(url)
            raise httpx.ConnectError("down")
    monkeypatch.setattr(collectors.httpx, "Client", Down)
    with db.session() as s:
        s.add(db.Source(kind="steam_app", key="1", name="x", tier=1))
    assert [(collectors.run_all()["roblox_charts"], len(tries)) for _ in range(2)] == [(-1, 2), (-1, 4)]


@pytest.mark.parametrize("line, run", [
    ("roblox.com", lambda: collectors.roblox_games([1])), ("google.com", lambda: explore._news("a", "US", 0, 5)), ("bing.com", lambda: explore._news("a", "US", 0, 5)),
    ("api.steampowered.com", lambda: pulse.games()), ("gamma-api.polymarket.com", lambda: pulse.bets())])
def test_a_line_closes_every_way_there(monkeypatch, line, run):
    written(monkeypatch, [{"at": line, "why": "x"}])
    asked = server(monkeypatch, {})
    monkeypatch.setattr(httpx, "get", lambda url, **k: asked.append(str(url)) or httpx.Response(404, request=httpx.Request("GET", url)))
    try:
        run()
    except (sources.Closed, httpx.HTTPError):
        pass
    assert not [u for u in asked if line in u]


# ---------- robots.txt before a page is opened ----------

@pytest.fixture
def robots(monkeypatch):
    monkeypatch.setattr(sources, "robots_say_no", REAL_ROBOTS)
    monkeypatch.setattr(sources, "_robots", {})


def rules(text, *paths):
    sources._robots["https://a.example"] = (time.time(), sources._robot_rules(text))
    return [REAL_ROBOTS(f"https://a.example{p}") for p in paths]


def test_the_longest_line_counts_and_signs_are_understood(robots):
    assert rules("User-agent: *\nDisallow: /\nAllow: /news/", "/news/1", "/x") == [False, True]          # Python's own reader: shut
    assert rules("User-agent: *\nAllow: /\nDisallow: /*%2F\nDisallow: /*.pdf$\nDisallow: /a*b*c", "/market/1.htm", "/x.pdf", "/x.pdf?a", "/a1b2c3", "/acb") == [False, True, False, True, False]
    assert rules("User-agent: GPTBot\nUser-agent: Claude-User\nDisallow: /\n\nUser-agent: *\nDisallow:", "/x") == [False]                      # other programs only
    assert rules("User-agent: *\nCrawl-delay: 10\nUser-agent: GPTBot\nDisallow: /", "/x") == [False]
    assert rules("<html>Disallow: /</html>", "/x") == [False] and rules("User-agent: *\nDisallow: /" + "*a" * 3000, "/" + "a" * 2900) == [False]


@pytest.mark.parametrize("answer", [404, 403, 503, httpx.ConnectTimeout("late"), ValueError("not a public address"), RecursionError()])
def test_where_no_robots_txt_can_be_read_the_site_stays_open_and_is_asked_once_a_day(robots, monkeypatch, answer):
    asked = []

    def get(url, *a, **k):
        asked.append(url)
        if isinstance(answer, int):
            return httpx.Response(answer, text="User-agent: *\nDisallow: /")
        raise answer
    monkeypatch.setattr(sources, "safe_get", get)
    assert not any(REAL_ROBOTS(f"https://a.example/{i}") for i in range(3)) and asked == ["https://a.example/robots.txt"]
    sources._robots["https://a.example"] = (time.time() - 90_000, [])
    assert not REAL_ROBOTS("https://a.example/1") and len(asked) == 2
    assert not REAL_ROBOTS("http://[bad")


def test_a_server_that_drips_holds_nobody_longer_than_five_seconds(robots, monkeypatch):
    go = threading.Event()
    monkeypatch.setattr(sources, "safe_get", lambda *a, **k: go.wait(8))
    began = time.monotonic()
    assert not REAL_ROBOTS("https://slow.example/x") and time.monotonic() - began < 5.5
    go.set()


@pytest.mark.parametrize("host", ["www1.hkexnews.hk", "www.sec.gov", "news.google.com", "finance.yahoo.com"])
def test_where_the_owner_has_yet_to_decide_nothing_is_asked_and_nothing_changes(robots, monkeypatch, host):
    """A "Disallow" at Hong Kong's exchange would have switched off the rule for the ends of lock-ups, which reads its papers there."""
    asked = server(monkeypatch, {f"https://{host}/robots.txt": (200, {}, "User-agent: *\nDisallow: /"), f"https://{host}/1": (200, {}, "words")})
    assert papers.fetch(f"https://{host}/1").text == "words" and asked == [f"https://{host}/1"]


def test_the_page_behind_a_redirect_is_looked_up_too(robots, monkeypatch):
    asked = server(monkeypatch, {"https://a.example/1": (302, {"location": "https://b.example/2"}, ""), "https://b.example/robots.txt": (200, {}, "User-agent: *\nDisallow: /"), "https://b.example/2": (200, {}, "words")})
    said = explore.fetch_url("https://a.example/1")
    assert "robots.txt asks them all to stay away" in said and "Other papers have the same story" in said and "https://b.example/2" not in asked
