"""Text messages to patients."""

from . import db, patients


def send(patient_no: str, text: str) -> None:
    patient = patients.get(patient_no)
    if not patient.get("sms_opt_in"):
        return
    db.execute("INSERT INTO sms_outbox (phone, body) VALUES (?, ?)", patient["phone"], text)
