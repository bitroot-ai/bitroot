"""HTTP handlers (framework-free: each takes the user and a dict, returns a dict)."""

from __future__ import annotations

from . import appointments, patients, permissions, tz

PAGE_LIMIT = 100


def paginate(items: list[dict], offset: int = 0, limit: int = 50) -> dict:
    limit = min(limit, PAGE_LIMIT)
    return {"items": items[offset : offset + limit], "total": len(items), "offset": offset}


def get_patient(user: dict, params: dict) -> dict:
    """Fetch one patient of the user's clinic."""
    permissions.require(user, "patients.read")
    return patients.get(user["clinic_id"], params["patient_id"])


def book_appointment(user: dict, body: dict) -> dict:
    """Book an appointment."""
    permissions.require(user, "appointments.write")
    return appointments.book(
        user["clinic_id"], body["patient_id"], body["practitioner_id"],
        tz.parse(body["start"]), int(body["minutes"]),
    )


def day_list(user: dict, params: dict) -> dict:
    """Appointments of one day."""
    permissions.require(user, "patients.read")
    items = appointments.for_day(user["clinic_id"], params["day"])
    return paginate(items, int(params.get("offset", 0)), int(params.get("limit", 50)))
