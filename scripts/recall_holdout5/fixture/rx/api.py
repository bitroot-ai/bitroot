"""HTTP API for the pharmacy app and the patient app."""

from . import dispense, patients, prescriptions


def handle_get_prescription(request: dict) -> dict:
    rx = prescriptions.get(request["rx_no"])
    return {"rx_no": rx["rx_no"], "status": rx["status"]}


def handle_dispense(request: dict) -> dict:
    handed = dispense.dispense(request["rx_no"], request["branch"], request["user"],
                               request.get("pharmacist_reg"))
    return {"handed": handed}


def handle_patient(request: dict) -> dict:
    patient = patients.get(request["patient_no"])
    return {"patient_no": patient["patient_no"], "language": patient.get("language", "en")}
