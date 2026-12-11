"""Invoices for completed appointments."""

from __future__ import annotations

from . import db, tz


def next_number(clinic_id: str) -> int:
    return 1 + max((i["number"] for i in db.rows("invoices", clinic_id=clinic_id)), default=0)


def issue(clinic_id: str, appointment_id: str, amount_pence: int) -> dict:
    number = next_number(clinic_id)
    invoice = {
        "id": f"{clinic_id}-{number}",
        "clinic_id": clinic_id,
        "number": number,
        "appointment_id": appointment_id,
        "amount_pence": amount_pence,
        "issued_at": tz.now().isoformat(),
    }
    db.put("invoices", invoice["id"], invoice)
    return invoice
