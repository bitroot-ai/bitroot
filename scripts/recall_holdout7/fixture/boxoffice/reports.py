"""Reports for promoters and venue managers."""

from . import db


def sales_by_event(promoter_id: int) -> list[dict]:
    rows = db.fetch(
        "SELECT events.title, COUNT(tickets.id) AS sold FROM events"
        " JOIN orders ON orders.event_id = events.id JOIN tickets ON tickets.order_id = orders.id"
        " WHERE events.promoter_id = ? AND tickets.voided = 0 GROUP BY events.id",
        promoter_id,
    )
    return [dict(r) for r in rows]
