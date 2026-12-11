"""Holiday and sickness."""

from . import db


def balance(employee_no: str, year: int) -> float:
    rows = db.fetch("SELECT days_left FROM leave WHERE employee_no = ? AND year = ?",
                    employee_no, year)
    return float(rows[0]["days_left"]) if rows else 0.0


def sick_days(employee_no: str, month: str) -> int:
    return len(db.fetch("SELECT 1 FROM sickness WHERE employee_no = ? AND month = ?",
                        employee_no, month))
