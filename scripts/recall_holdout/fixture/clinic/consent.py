"""What each patient agreed to be contacted about."""

from __future__ import annotations

from . import db


def sms_allowed(patient_id: str) -> bool:
    patient = db.get("patients", patient_id) or {}
    return bool(patient.get("consents", {}).get("sms"))


def email_allowed(patient_id: str) -> bool:
    patient = db.get("patients", patient_id) or {}
    return bool(patient.get("consents", {}).get("email"))
