"""Small faults that were known and left on 29 December 2026: the readers did not know how old a paper was, a reading was paid for twice, a share that leaves tomorrow was not read about, and a chance inside an event was taken for ours."""
import datetime as dt
import threading

import pytest
from test_known_orders import _held
from test_known_readers import DOWN
from test_pipeline import world  # noqa: F401  (world is a fixture)
from test_readers import desk, rd  # noqa: F401  (desk is a fixture)

from tradebot import db, execution, ledger, readers


@pytest.mark.parametrize("at, said", [(dt.datetime(2026, 12, 23, 14, 5), "published 2026-12-23 14:05 UTC"), (dt.datetime(2026, 12, 23), "published 2026-12-23, hour not known")])
def test_a_reader_is_told_when_the_paper_came_out(at, said):
    assert readers.told(db.Item(published_at=at)) == said


def test_a_reader_is_told_when_nobody_knows_how_old_it_is():
    assert readers.told(db.Item(observed_at=dt.datetime(2026, 12, 28, 9))) == "day of publication not known, seen by us on 2026-12-28 09:00 UTC, may be older"


def _once_down(monkeypatch, which, calls):
    """The service refuses reader `which` in the first run and answers everybody in the second."""
    down = threading.Event()
    down.set()

    class C:
        def parse(self, purpose, model, system, user, schema, **k):
            ids = [("x" + w).split()[1] for w in user.split("CASE")[1:]]
            calls.append((purpose, len(ids)))
            if purpose == which and down.is_set():
                raise DOWN
            return schema(cases=[rd(i) for i in ids])
    monkeypatch.setattr(readers, "claude", lambda: C())
    return down


def test_after_an_outage_only_the_reader_who_has_not_answered_is_asked(desk, monkeypatch):  # noqa: F811
    calls = []
    down = _once_down(monkeypatch, "reader_b", calls)
    assert readers.run() == []
    with db.session() as s:
        assert int(db.kv_get(s, f"readers_used:{db.utcnow():%Y-%m-%d}", "0")) == 2 and len(readers.kv_get_json(s, "readers_half")) == 2
    down.clear()
    calls.clear()
    assert len(readers.run()) == 2 and calls == [("reader_b", 2)]
    with db.session() as s:                      # they had their places in the first run, and nothing is kept any longer
        assert int(db.kv_get(s, f"readers_used:{db.utcnow():%Y-%m-%d}", "0")) == 2 and readers.kv_get_json(s, "readers_half") == {}


def test_half_a_reading_does_not_last_until_the_next_day(desk, monkeypatch):  # noqa: F811
    calls = []
    down = _once_down(monkeypatch, "reader_b", calls)
    readers.run()
    down.clear()
    calls.clear()
    real = readers.HALF
    monkeypatch.setattr(readers, "HALF", -real)                              # as if ten hours were over
    readers.run()
    assert sorted(p for p, _ in calls) == ["reader_a", "reader_b"]


def test_what_leaves_at_the_next_opening_may_be_read_about(world):  # noqa: F811
    _held(hours=2)
    with db.session() as s:
        assert execution.staying(s) == set()
        s.scalars(db.select(db.Proposal)).one().hold_until = db.utcnow() + dt.timedelta(days=9)
        s.flush()
        assert len(execution.staying(s)) == 1


@pytest.mark.parametrize("should, p, event", [
    ("Probability that sales rise by 12% by 4 February: 70%", .7, "sales rise by 12% by 4 February."),
    ("The probability that the bid is raised is 40%", .4, "the bid is raised."),
    ("The default probability of 7% rises to 12%", .07, "The default probability of 7% rises to 12%"),
    ("The probability of default rises to 12%", .12, "The probability of default rises to 12%"),
    ("Futures show the odds of a cut at 25% or lower on 5 January (p 0.7)", .7, "Futures show the odds of a cut at 25% or lower on 5 January.")])
def test_a_chance_inside_the_event_is_not_taken_for_ours(should, p, event):
    assert ledger.event({"should": should, "p_happens": p}) == event
