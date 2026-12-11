"""Refunding orders, from the box office screens."""

from datetime import timedelta

from . import clock, events, orders, payments, tickets

CUTOFF = timedelta(hours=48)


def refund_order(order_id: int) -> str:
    order = orders.get(order_id)
    event = events.get(order["event_id"])
    if clock.now().isoformat() > event["starts_at"]:
        raise ValueError("event has started")
    amount = orders.total(order_id) - orders.BOOKING_FEE
    refund_id = payments.refund(order["charge_id"], amount)
    for t in orders.tickets(order_id):
        tickets.void(t["id"])
    return refund_id
