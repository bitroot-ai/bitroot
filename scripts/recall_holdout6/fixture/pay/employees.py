"""Employees: identity, contracts and bank details."""

from . import audit, db


def get(employee_no: str) -> dict:
    return dict(db.fetch("SELECT * FROM employees WHERE employee_no = ?", employee_no)[0])


def active(employer: str) -> list[dict]:
    return [dict(r) for r in db.fetch(
        "SELECT * FROM employees WHERE employer = ? AND left_on IS NULL", employer)]


def set_salary(employee_no: str, annual_pence: int, approved_by: str) -> None:
    db.execute("UPDATE employees SET annual_pence = ? WHERE employee_no = ?",
               annual_pence, employee_no)
    audit.record(approved_by, "salary changed", employee_no)


def set_bank_details(employee_no: str, sort_code: str, account: str) -> None:
    db.execute("UPDATE employees SET sort_code = ?, account = ? WHERE employee_no = ?",
               sort_code, account, employee_no)


def leaver(employee_no: str, left_on: str) -> None:
    db.execute("UPDATE employees SET left_on = ? WHERE employee_no = ?", left_on, employee_no)
