"""What the finding side of the desk is given to read: the director's list, triage's quotes, locked PDFs."""
import datetime as dt
import io

import pytest

from tradebot import brain, db, explore, ledger, papers, store
from test_cards import desk  # noqa: F401

GOOGLE = "https://news.google.com/rss/articles/CBMi" + "x" * 250


@pytest.fixture
def told(desk, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ledger, "movers_digest", lambda: "")
    return explore._context


def lead(n, theme, title=None, source="news", days_old=0, status="new", url="https://x.example/a", **triage):
    with db.session() as s:
        s.add(db.Item(id=n, source=source, source_tier=2, external_id=f"r{n}", title=title or theme, text="x", url=url, triaged=True, triage=triage,
                      published_at=db.utcnow() - dt.timedelta(days=days_old)))
        s.flush()
        s.add(db.Lead(item_id=n, theme=theme, tickers=[], urgency="now", priority=.5, status=status))


def part(text, head):
    return text.split(head, 1)[1].split("\n\n", 1)[0] if head in text else ""


def test_the_director_is_told_what_became_of_a_find(told):
    with db.session() as s:
        s.add(db.Card(ticker="RIOT", status="out", surprise=5, boxes={"what": "a loan of $573M falls due"}, result="read by hand: only $20.8 million drawn"))
        s.add(db.Card(ticker="", status="out", surprise=4, boxes={"what": "a mattress plant is bankrupt"}, result="no listed company is touched"))
        s.add(db.Card(ticker="", status="new", surprise=4, boxes={"what": "a bridge is closed"}))
    found = part(told(), "WHAT THE SCOUTS FOUND LATELY")
    assert "falls due -> read by hand: only $20.8 million drawn" in found and "on their way to the readers" not in found
    assert "- [4] nothing listed: a mattress plant" in found and "- [4] nothing listed yet: a bridge is closed\n" in found + "\n"


def test_the_desks_own_picks_are_not_shown_as_flags_of_triage(told):
    lead(1, "Glue AG gets a bid", source=store.OURS[0], status="dismissed")
    lead(2, "Paper mill in Styria stands still")
    text = told()
    flags, ours = part(text, "LEADS FLAGGED BY TRIAGE"), part(text, "WITH THE DESK'S RESEARCHERS")
    assert "Paper mill" in flags and "Glue AG" not in flags
    assert "Glue AG" in ours and "turned down already" in ours and "Paper mill" not in ours


def test_an_address_nobody_can_open_is_not_handed_to_the_director(told, monkeypatch):
    seen = []
    monkeypatch.setattr(explore.depends, "alarms", lambda rows: seen.extend(rows) or [f"- {t} | {u}" for t, u in rows])
    lead(1, "All pigeons left Leeds station", url=GOOGLE, odd=True, odd_words="all pigeons left")
    assert explore._whose([("Fire at a plant", GOOGLE, {"driver": "a privately held brand", "reason": "privately held", "kind": "witness"})])
    text = told() + "\n".join(explore._whose([("Fire at a plant", GOOGLE, {"driver": "a privately held brand", "reason": "privately held", "kind": "witness"})]))
    assert seen and "news.google.com" not in text and "google redirect" in text


def test_a_headline_months_old_is_no_alarm(told, monkeypatch):
    seen = []
    monkeypatch.setattr(explore.depends, "alarms", lambda rows: seen.extend(t for t, _ in rows) or [])
    lead(1, "Old plant burned", days_old=200)
    lead(2, "New plant burned", days_old=1)
    with db.session() as s:
        s.add(db.Item(id=3, source="news", source_tier=2, external_id="r3", title="Plant without a date burned", text="x"))
    told()
    assert sorted(seen) == ["New plant burned", "Plant without a date burned"]


def test_a_strange_thing_has_its_day_and_its_title_once(told):
    lead(1, "Thirteen bells in Styria", days_old=5, odd=True, odd_words="thirteen bells")
    line = next(l for l in part(told(), "STRANGE THINGS").splitlines() if "bells" in l)
    assert line.count("Thirteen bells in Styria") == 1
    assert f"published {db.utcnow() - dt.timedelta(days=5):%d %b %Y}" in line


@pytest.mark.parametrize("words, kept", [("撤回", 1), ("上場廃止", 1), ("n/a", 0), ("", 0)])
def test_a_quote_of_two_japanese_signs_is_a_quote(monkeypatch, desk, words, kept):  # noqa: F811
    with db.session() as s:
        s.add(db.Item(source="notices/JP", source_tier=1, external_id="j", title="t", text="x"))
    out = brain.TriageOut(kind="official", tickers=[], driver="d", novelty=.1, materiality=.01, urgency="slow", reason="r", odd=True, odd_words=words)
    monkeypatch.setattr(brain, "claude", lambda: type("C", (), {"parse": lambda self, *a, **k: out})())
    brain.triage_pending()
    with db.session() as s:
        assert len(s.scalars(db.select(db.Lead)).all()) == kept


def test_a_pdf_locked_against_changes_can_be_read():
    """Two of fifteen Japanese notices opened on 28 December 2026 were locked this way (anybody may read them), and triage judged them by their title."""
    import pypdf
    from test_notices import _pdf
    w, b = pypdf.PdfWriter(clone_from=io.BytesIO(_pdf())), io.BytesIO()
    w.encrypt("", "owner", algorithm="AES-256")
    w.write(b)
    assert "stops on 4 January 2027" in papers.pdf_text(b.getvalue())
