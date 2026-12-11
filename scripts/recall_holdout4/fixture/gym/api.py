"""HTTP handlers for the member app."""

from __future__ import annotations

from . import bookings, classes, members


def post_booking(request: dict) -> dict:
    return {"status": bookings.book(request["member_id"], request["session_id"])}


def delete_booking(request: dict) -> dict:
    bookings.cancel(request["member_id"], request["session_id"])
    return {"status": "cancelled"}


def get_member(request: dict) -> dict:
    return members.find(request["member_id"])


def get_session(request: dict) -> dict:
    return classes.get(request["session_id"])
