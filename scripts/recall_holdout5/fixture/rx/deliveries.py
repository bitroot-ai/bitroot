"""Home delivery of dispensed items."""

from . import db, notify


def book(rx_no: str, patient_no: str, day: str, slot: str) -> int:
    delivery_id = db.execute(
        "INSERT INTO deliveries (rx_no, patient_no, day, slot, status) VALUES (?, ?, ?, ?, 'booked')",
        rx_no, patient_no, day, slot)
    notify.send(patient_no, f"Your delivery is booked for {day}, {slot}.")
    return delivery_id


def delivered(delivery_id: int, signed_by: str | None) -> None:
    db.execute("UPDATE deliveries SET status = 'delivered', signed_by = ? WHERE id = ?",
               signed_by, delivery_id)
