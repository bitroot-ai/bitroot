"""Waitlists for full classes."""

from __future__ import annotations

from . import db


def join(session_id: int, member_id: int) -> int:
    db.execute("INSERT INTO waitlist (session_id, member_id) VALUES (?, ?)", session_id, member_id)
    return len(db.fetch("SELECT 1 FROM waitlist WHERE session_id = ?", session_id))


def next_in_line(session_id: int) -> int | None:
    rows = db.fetch("SELECT member_id FROM waitlist WHERE session_id = ? ORDER BY id LIMIT 1",
                    session_id)
    return rows[0]["member_id"] if rows else None
