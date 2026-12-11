"""Dispensing a prescription: checks, batch selection, labels and repeats."""

from . import audit, controlled, labels, patients, prescriptions, stock


class DispenseError(Exception):
    pass


def dispense(rx_no: str, branch: str, technician: str, pharmacist_reg: str | None) -> list[dict]:
    rx = prescriptions.get(rx_no)
    handed = []
    for item in prescriptions.items(rx_no):
        conflicts = patients.allergy_conflicts(rx["patient_no"], item["ingredients"].split(","))
        if conflicts:
            raise DispenseError(f"allergy conflict on item {item['id']}")
        if item["prescription_only"] and not pharmacist_reg:
            raise DispenseError("needs a pharmacist's final check")
        batch = stock.pick_batch(item["product"], branch, item["quantity"])
        if batch is None:
            raise DispenseError(f"not enough stock for {item['product']}")
        stock.take(batch["id"], item["quantity"])
        if controlled.is_controlled(item["product"]):
            controlled.enter(item["product"], item["strength"], branch, -item["quantity"],
                             pharmacist_reg or technician, rx_no)
        labels.print_label(labels.label_text(rx["patient_name"], item["product"],
                                             item["directions"]), branch)
        handed.append({"item": item["id"], "batch": batch["number"]})
    prescriptions.use_repeat(rx_no)
    audit.record(technician, "dispensed", rx_no)
    return handed
