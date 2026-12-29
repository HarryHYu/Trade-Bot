"""Faults of the program itself, found while testing its tests on 29 December 2026. Both were put right the same night."""
import datetime as dt

from test_orders import _one, _open
from test_pipeline import world  # noqa: F401  (world is the fixture)

from tradebot import execution, simbroker


def test_five_sessions_in_hong_kong_are_five_sessions_over_new_year():
    """A trade of the readers, a card or a session sold short in Hong Kong at the opening of 28 December left on 4 January, after four
    sessions: New Year's Day was counted. The same trade in Sydney leaves on the 5th. hkunlock.run itself asks for 6 days there, for the desk "counts weekdays abroad"."""
    assert execution._hold_until("BHP.AX", dt.datetime(2026, 12, 27, 23, 0), 5) == dt.datetime(2027, 1, 4, 23, 0)          # 5 January in Sydney
    assert execution._hold_until("2513.HK", dt.datetime(2026, 12, 28, 1, 30), 5) == dt.datetime(2027, 1, 5, 1, 30)
    assert execution._hold_until("2513.HK", dt.datetime(2026, 12, 28, 1, 30), 6, weekdays=True) == dt.datetime(2027, 1, 5, 1, 30)      # as hkunlock.run counts


def test_a_stop_between_selling_and_booking_does_not_lose_the_result(world):  # noqa: F811
    """The program ends (a restart, a new version) after the position is sold and before the trade is booked. On the next pass the trade is "closed" with no exit price, no reason and no
    profit or loss: the money is right, but the trade is missing from every count of what a rule earned."""
    _, prices = world
    _open("XYZ")
    prices["XYZ"] = 80.0
    simbroker.SimBroker().close_position("XYZ")            # as far as it came
    execution.sync_fills()
    p = _one()
    assert p.state == "closed" and p.exit_reason == "restart" and 79 < p.exit_price < 80 and p.pnl_usd < (80 - p.fill_price) * p.qty < 0
