"""Reports for studio managers."""

from __future__ import annotations

from . import db


def attendance(studio_id: int, month: str) -> list[dict]:
    return [dict(r) for r in db.fetch(
        "SELECT s.name, COUNT(v.id) AS visits FROM sessions s LEFT JOIN visits v "
        "ON v.session_id = s.id WHERE s.studio_id = ? AND s.starts_at LIKE ? GROUP BY s.name",
        studio_id, month + "%")]


def revenue(studio_id: int, month: str) -> int:
    rows = db.fetch("SELECT SUM(amount_cents) AS c FROM charges WHERE created_at LIKE ?", month + "%")
    return rows[0]["c"] or 0
