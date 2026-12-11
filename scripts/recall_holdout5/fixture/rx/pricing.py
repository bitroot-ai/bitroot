"""What the patient pays."""

from . import patients

FLAT_CHARGE_PENCE = 990


def charge_for(patient_no: str, items: int) -> int:
    patient = patients.get(patient_no)
    if patient.get("exemption"):
        return 0
    return FLAT_CHARGE_PENCE * items
