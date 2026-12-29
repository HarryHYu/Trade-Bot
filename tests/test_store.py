"""`own_store`: the scouts can ask what this desk has collected itself."""
import datetime as dt

import pytest

from tradebot import db, explore, store


@pytest.fixture
def desk(tmp_path):
    db.init_db(f"sqlite:///{tmp_path}/s.db")
    n = [0]

    def add(title, text="", days=0, source="notices/KR", url="https://x.example/1"):
        n[0] += 1
        with db.session() as s:
            s.add(db.Item(source=source, source_tier=1, external_id=str(n[0]), title=title, text=text, url=url, observed_at=db.utcnow() - dt.timedelta(days=days)))
    return add


def test_all_words_must_be_there_newest_first_and_the_first_day_is_told(desk):
    desk("Hanwha Ocean stops its yard for a day", "After an accident the works stood still. " * 9, days=3)
    desk("DHT adds a tanker at Hanwha Ocean", days=1)
    desk("Hanwha Life pays more")
    desk("Hanwha Ocean long ago", days=20)
    out = store.own_store("Hanwha Ocean")
    assert out.startswith("2 items of the last 14 days hold: Hanwha, Ocean") and out.index("DHT") < out.index("stops its yard") and "Life" not in out and "the works stood still" in out
    assert f"The oldest in these 14 days came {db.utcnow() - dt.timedelta(days=3):%Y-%m-%d}" in out and "3 items" in store.own_store("ocean, hanwha", days=99)
    assert "Nothing in our own papers" in store.own_store("Hanwha submarine") and "Give one to six words" in store.own_store(" the ")


def test_a_short_name_is_not_found_inside_other_words_or_addresses(desk):
    desk("Goals and electric cars", '<a href="https://news.google.com/rss/articles/LSxELECTRIC">LSx</a> controls', url="https://news.google.com/rss/articles/LS")
    assert "Nothing" in store.own_store("LS electric")
    desk("LS ELECTRIC wins an order", url="https://news.google.com/rss/articles/abc")
    out = store.own_store("LS electric")
    assert out.startswith("1 items") and "google redirect" in out and "rss/articles" not in out
    desk("한화오션은 작업을 중단했다")                       # Korean hangs its particles on the name
    assert "중단" in store.own_store("한화오션") and "100% off" not in store.own_store("100%")


def test_the_same_headline_counts_once_and_a_find_is_not_handed_in_twice(desk):
    for k in range(30):
        desk("Munters wins a large order" + (f" number {k}" if k % 2 else ""))
    with db.session() as s:
        s.add(db.Card(ticker="MTRS.ST", lean="long", boxes={"what": "Munters gets 4.7 billion crowns of orders", "link": "OWN EVENT"}))
    out = store.own_store("munters")
    assert out.startswith("30 items") and out.count("\n- 20") == 12 + 1 and "THE DESK HAD THESE FINDS" in out and "MTRS.ST: Munters gets 4.7" in out
    assert store.own_store("OWN EVENT billion").startswith("No item, but:")


def test_every_scout_has_it_and_is_told_to_use_it():
    from tradebot import cards, lookback
    assert "own_store" in explore._FUNCS and [t["name"] for t in explore.EXPLORER_TOOLS].count("own_store") == 1
    assert all("own_store" in t for t in (explore.FREE_SYSTEM, explore.EXPLORER_SYSTEM, cards.LOOKUP_SYSTEM, lookback.SYSTEM))


def test_a_phrase_that_nothing_holds_says_which_word_is_too_many(desk):
    """Six trial scouts asked in phrases ("class action settlement") and took the empty answer for "we have nothing"."""
    desk("Samsung staff records stolen", "a hack at a supplier")
    desk("Samsung staff records stolen", "a hack at a supplier, second paper")
    desk("Samsung opens a shop")
    out = store.own_store("Samsung supplier hack employees")
    assert out.startswith("Nothing in our own papers") and "Alone: Samsung 3, supplier 2, hack 2, employees 0." in out and "These hold 3 of the 4 (" in out and out.count("staff records stolen") == 1 and "shop" not in out
    alone = store.own_store("Samsung injunction")
    assert "Samsung 3, injunction 0" in alone and "one word that matters" in alone and "shop" not in alone
    assert "Alone" not in store.own_store("injunction")


def test_our_own_words_are_no_paper_and_filings_with_one_title_are_not_one(desk):
    desk("VATE will not pay", "EVALUATOR SHORTLIST (Sonnet). Direction lean: short", source="evaluator", url="https://www.sec.gov/a")
    assert store.own_store("VATE").startswith("Nothing")
    for k, said in enumerate(("Board change. ", "A fire stopped the platform. ", "Dividend. ")):
        desk("6-K - Petrobras (PBR)", said * 9, days=k, source="sec/6-K", url=f"https://www.sec.gov/{k}")
    assert "A fire stopped" in store.own_store("Petrobras")
    with db.session() as s:
        s.add(db.Card(ticker="PBR", boxes={"what": "Petrobras lost a platform"}))
    assert "no proof" in store.own_store("Petrobras") and "FINDS" not in store.own_store("Petrobras", finds=False)


def test_names_are_found_however_they_are_written(desk):
    for title in ("LG\ud654\ud559 stops", "\uff2e\uff34\uff34\u30c7\u30fc\u30bf", "M\u00dcNCHENER R\u00dcCK pays", "AT&amp;T cuts jobs", "Kohl\u2019s closes", "\u94dc\u4ef7\u4e0a\u6da8"):
        desk(title)
    for name in ("LG", "NTT", "M\u00fcnchener", "AT&T", "Kohl's", "\u94dc", "\u201cAT&T\u201d", "(LG)", ["LG"]):
        assert store.own_store(name, days="two weeks").startswith("1 items"), name
    assert store.own_store(5930).startswith("Nothing") and store.own_store("x" * 60000).startswith("Nothing") and store.own_store().startswith("Give")


def test_a_short_name_is_not_drowned_and_the_oldest_paper_is_shown(desk):
    with db.session() as s:
        s.add_all([db.Item(source="news/x", source_tier=4, external_id=f"k{i}", title=f"Firming rating {i}", text="") for i in range(1600)])
    desk("ING cuts jobs", days=9, url="https://first.example")
    for k in range(20):
        desk(f"ING part {k}")
    out = store.own_store("ING")
    assert out.startswith("21 items") and "https://first.example" in out and "8 more hold" not in out and "[9 more between" in out
