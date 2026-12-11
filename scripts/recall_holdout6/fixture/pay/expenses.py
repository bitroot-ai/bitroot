"""Expense claims repaid through payroll."""

from . import db


def approved(employee_no: str, month: str) -> int:
    rows = db.fetch("SELECT SUM(pence) AS p FROM expenses WHERE employee_no = ? AND month = ? "
                    "AND approved_by IS NOT NULL", employee_no, month)
    return int(rows[0]["p"] or 0)
