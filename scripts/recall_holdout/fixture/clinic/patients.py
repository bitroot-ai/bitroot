"""Patient records."""

from __future__ import annotations

import uuid

from . import audit, db, phones
from .errors import NotFound


def register(actor: str, clinic_id: str, name: str, born: str, phone: str) -> dict:
    patient = {
        "id": uuid.uuid4().hex,
        "clinic_id": clinic_id,
        "name": name.strip(),
        "born": born,
        "phone": phones.normalise(phone),
        "consents": {"sms": False, "email": False},
        "anonymised": False,
    }
    db.put("patients", patient["id"], patient)
    audit.record(actor, "register", patient["id"])
    return patient


def get(clinic_id: str, patient_id: str) -> dict:
    patient = db.get("patients", patient_id)
    if patient is None or patient["clinic_id"] != clinic_id:
        raise NotFound("patient")
    return patient


def anonymise(actor: str, clinic_id: str, patient_id: str) -> None:
    patient = get(clinic_id, patient_id)
    patient.update(name="", born="", phone="", anonymised=True)
    audit.record(actor, "anonymise", patient_id)
