"""Events: a show at a venue on a date."""

from datetime import datetime

from . import db, venues


def create_event(venue_id: int, title: str, starts_at: datetime, doors_at: datetime) -> int:
    return db.execute(
        "INSERT INTO events (venue_id, title, starts_at, doors_at) VALUES (?, ?, ?, ?)",
        venue_id, title, starts_at.isoformat(), doors_at.isoformat(),
    )


def get(event_id: int) -> dict:
    return dict(db.fetch("SELECT * FROM events WHERE id = ?", event_id)[0])


def upcoming(after: datetime) -> list[dict]:
    rows = db.fetch("SELECT * FROM events WHERE starts_at > ? ORDER BY starts_at", after.isoformat())
    return [dict(r) for r in rows]


def tickets_sold(event_id: int) -> int:
    rows = db.fetch(
        "SELECT COUNT(*) AS n FROM tickets JOIN orders ON orders.id = tickets.order_id"
        " WHERE orders.event_id = ? AND tickets.voided = 0",
        event_id,
    )
    return int(rows[0]["n"])


def venue_of(event_id: int) -> dict:
    return venues.get(get(event_id)["venue_id"])
