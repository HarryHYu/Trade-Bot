"""Mistakes in borrow.py that no test noticed (mutation testing, 29 December 2026). Each test says what would have gone wrong."""
import time

import pytest

from tradebot import borrow


@pytest.fixture
def lent(monkeypatch):
    rows = {"CHEAP": (5.0, 100), "EDGE": (50.0, 5000), "DEAR": (50.6, 5000), "FEW": (5.0, 99)}
    monkeypatch.setattr(borrow, "table", lambda *a: rows)
    monkeypatch.setattr(borrow, "_loading", {})
    return rows


def test_a_small_order_still_needs_a_lender_with_a_hundred_shares(lent):
    """99 shares on the list are gone before the order comes; and an order for more than there is cannot be filled."""
    assert borrow.refusal("CHEAP", 5) is None and "99 shares" in borrow.refusal("FEW", 5) and "100 shares" in borrow.refusal("CHEAP", 101)


def test_a_list_from_the_day_before_yesterday_proves_nothing(monkeypatch):
    """After a day without the list the fees and the numbers on it are no longer true: better none than an old one."""
    monkeypatch.setattr(borrow, "_loading", {})
    monkeypatch.setattr(borrow, "_download", lambda *a: 1 / 0)
    rows = {"A": (.25, 10**7)}
    monkeypatch.setattr(borrow, "_cache", {"at": time.time() - 80000, "tried": 0.0, "rows": rows})
    assert borrow.table() == rows
    monkeypatch.setattr(borrow, "_cache", {"at": time.time() - 90000, "tried": 0.0, "rows": rows})
    assert borrow.table() == {}
