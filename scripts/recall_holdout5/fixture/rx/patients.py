"""Patients: identity, contact details, allergies and exemptions."""

from datetime import date

from . import db


def get(patient_no: str) -> dict:
    rows = db.fetch("SELECT * FROM patients WHERE patient_no = ?", patient_no)
    return dict(rows[0])


def allergies(patient_no: str) -> list[str]:
    return [r["substance"] for r in db.fetch(
        "SELECT substance FROM allergies WHERE patient_no = ?", patient_no)]


def allergy_conflicts(patient_no: str, ingredients: list[str]) -> list[str]:
    known = {a.lower() for a in allergies(patient_no)}
    return [i for i in ingredients if i.lower() in known]


def age_on(patient: dict, day: date) -> int:
    born = date.fromisoformat(patient["date_of_birth"])
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


def preferred_language(patient_no: str) -> str:
    return get(patient_no).get("language") or "en"


def merge(keep: str, duplicate: str) -> None:
    db.execute("UPDATE prescriptions SET patient_no = ? WHERE patient_no = ?", keep, duplicate)
    db.execute("UPDATE patients SET merged_into = ? WHERE patient_no = ?", keep, duplicate)
