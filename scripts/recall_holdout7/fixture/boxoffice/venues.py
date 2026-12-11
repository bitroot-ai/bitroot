"""Venues and their seat maps."""

from . import db


def get(venue_id: int) -> dict:
    return dict(db.fetch("SELECT * FROM venues WHERE id = ?", venue_id)[0])


def seat_map(venue_id: int) -> list[dict]:
    return [dict(r) for r in db.fetch("SELECT * FROM seats WHERE venue_id = ?", venue_id)]


def capacity(venue_id: int) -> int:
    return int(get(venue_id)["capacity"])
