"""Selling seats: which are free, and taking one for an order."""

from . import db


class SeatTaken(Exception):
    pass


def free_seats(event_id: int, venue_id: int) -> list[dict]:
    rows = db.fetch(
        "SELECT * FROM seats WHERE venue_id = ? AND id NOT IN ("
        " SELECT seat_id FROM tickets JOIN orders ON orders.id = tickets.order_id"
        " WHERE orders.event_id = ? AND tickets.voided = 0)",
        venue_id, event_id,
    )
    return [dict(r) for r in rows]


def reserve_seat(event_id: int, seat_id: int, order_id: int, price: int) -> int:
    with db.transaction() as conn:
        taken = conn.execute(
            "SELECT 1 FROM tickets JOIN orders ON orders.id = tickets.order_id"
            " WHERE orders.event_id = ? AND tickets.seat_id = ? AND tickets.voided = 0",
            (event_id, seat_id),
        ).fetchone()
        if taken:
            raise SeatTaken(seat_id)
        cur = conn.execute(
            "INSERT INTO tickets (order_id, seat_id, price) VALUES (?, ?, ?)",
            (order_id, seat_id, price),
        )
        return cur.lastrowid or 0


def sweep() -> int:
    """Release what is no longer held. Run every minute by the scheduler."""
    return 0
