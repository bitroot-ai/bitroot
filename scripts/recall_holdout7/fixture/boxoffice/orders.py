"""Orders: a buyer's tickets for one event."""

import random
import string

from . import clock, db, seats

BOOKING_FEE = 150  # pence, once per order
MAX_TICKETS = 10
_LETTERS = "".join(c for c in string.ascii_uppercase if c not in "AEIOU")


def new_reference() -> str:
    return "".join(random.choice(_LETTERS) for _ in range(8))


def create_order(email: str, event_id: int, lang: str = "en") -> dict:
    ref = new_reference()
    order_id = db.execute(
        "INSERT INTO orders (reference, email, event_id, created_at, lang) VALUES (?, ?, ?, ?, ?)",
        ref, email.strip().lower(), event_id, clock.now().isoformat(), lang,
    )
    return {"id": order_id, "reference": ref, "event_id": event_id}


def add_ticket(order_id: int, seat_id: int, price: int) -> int:
    order = get(order_id)
    if len(tickets(order_id)) >= MAX_TICKETS:
        raise ValueError("too many tickets")
    return seats.reserve_seat(order["event_id"], seat_id, order_id, price)


def get(order_id: int) -> dict:
    return dict(db.fetch("SELECT * FROM orders WHERE id = ?", order_id)[0])


def tickets(order_id: int) -> list[dict]:
    return [dict(r) for r in db.fetch("SELECT * FROM tickets WHERE order_id = ?", order_id)]


def total(order_id: int) -> int:
    return sum(t["price"] for t in tickets(order_id) if not t["voided"]) + BOOKING_FEE
