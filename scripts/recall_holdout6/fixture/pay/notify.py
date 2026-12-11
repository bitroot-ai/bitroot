"""Emails to employees."""

from . import db, employees


def payslip_ready(employee_no: str, month: str) -> None:
    person = employees.get(employee_no)
    db.execute("INSERT INTO outbox (email, subject) VALUES (?, ?)",
               person["email"], f"Your {month} payslip is ready")
