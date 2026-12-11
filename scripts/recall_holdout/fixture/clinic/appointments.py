"""Booking appointments."""

from __future__ import annotations

import uuid
from datetime import datetime

from . import db, slots, tz
from .errors import Conflict, NotFound


def book(clinic_id: str, patient_id: str, practitioner_id: str, start: datetime,
         minutes: int) -> dict:
    end = slots.end_of(start, minutes)
    for other in db.rows("appointments", clinic_id=clinic_id, practitioner_id=practitioner_id):
        if other["status"] == "booked" and slots.overlaps(
            start, end, tz.parse(other["start"]), tz.parse(other["end"])
        ):
            raise Conflict("practitioner is busy")
    appointment = {
        "id": uuid.uuid4().hex,
        "clinic_id": clinic_id,
        "patient_id": patient_id,
        "practitioner_id": practitioner_id,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "status": "booked",
        "booked_at": tz.now().isoformat(),
    }
    db.put("appointments", appointment["id"], appointment)
    return appointment


def get(clinic_id: str, appointment_id: str) -> dict:
    appointment = db.get("appointments", appointment_id)
    if appointment is None or appointment["clinic_id"] != clinic_id:
        raise NotFound("appointment")
    return appointment


def cancel(clinic_id: str, appointment_id: str) -> None:
    get(clinic_id, appointment_id)["status"] = "cancelled"


def for_day(clinic_id: str, day: str) -> list[dict]:
    return [a for a in db.rows("appointments", clinic_id=clinic_id) if a["start"][:10] == day]
