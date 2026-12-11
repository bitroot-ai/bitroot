"""Checking members in at the studio door."""

from __future__ import annotations

from . import bookings, db, members


def check_in(member_id: int, session_id: int) -> None:
    members.find(member_id)
    rows = db.fetch("SELECT 1 FROM bookings WHERE member_id = ? AND session_id = ?",
                    member_id, session_id)
    if not rows:
        raise LookupError("not booked")
    db.execute("INSERT INTO visits (member_id, session_id) VALUES (?, ?)", member_id, session_id)
    _ = bookings  # cancellations at the door go through bookings.cancel
