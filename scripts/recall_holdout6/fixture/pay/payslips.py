"""Payslips."""

from . import db, notify


def build(employee: dict, lines: dict) -> dict:
    return {"employee_no": employee["employee_no"], "name": employee["name"], **lines}


def publish(slip: dict, month: str) -> None:
    db.execute("INSERT INTO payslips (employee_no, month, body) VALUES (?, ?, ?)",
               slip["employee_no"], month, repr(slip))
    notify.payslip_ready(slip["employee_no"], month)
