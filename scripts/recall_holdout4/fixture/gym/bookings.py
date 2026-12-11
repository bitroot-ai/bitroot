"""Booking a place in a class, and cancelling it."""

from __future__ import annotations

from . import classes, db, memberships, notify, waitlist


def book(member_id: int, session_id: int) -> str:
    if memberships.active_plan(member_id) is None:
        raise PermissionError("no active membership")
    session = classes.get(session_id)
    taken = len(db.fetch("SELECT 1 FROM bookings WHERE session_id = ?", session_id))
    if taken >= session["capacity"]:
        position = waitlist.join(session_id, member_id)
        return f"waitlist:{position}"
    db.execute("INSERT INTO bookings (member_id, session_id) VALUES (?, ?)", member_id, session_id)
    notify.email(member_id, "booked", session=session["name"])
    return "booked"


def cancel(member_id: int, session_id: int) -> None:
    db.execute("DELETE FROM bookings WHERE member_id = ? AND session_id = ?", member_id, session_id)
    nxt = waitlist.next_in_line(session_id)
    if nxt is not None:
        notify.email(nxt, "place_free", session_id=session_id)
