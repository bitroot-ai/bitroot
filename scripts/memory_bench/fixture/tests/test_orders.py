import pytest

from shopcore import orders
from shopcore.errors import InvalidOrder
from shopcore.models import Item


def test_total_is_sum_of_items():
    o = orders.create_order("a@b.com", [Item("x", 2, 150), Item("y", 1, 99)])
    assert o.total_cents == 399


def test_refund_cannot_exceed_total():
    o = orders.create_order("a@b.com", [Item("x", 1, 100)])
    with pytest.raises(InvalidOrder):
        orders.refund(o.id, 101)
