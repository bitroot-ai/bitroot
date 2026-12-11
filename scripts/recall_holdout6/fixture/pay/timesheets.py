"""Hours worked, for hourly staff."""

from . import db


def hours(employee_no: str, month: str) -> float:
    rows = db.fetch("SELECT SUM(hours) AS h FROM timesheets WHERE employee_no = ? AND month = ?",
                    employee_no, month)
    return float(rows[0]["h"] or 0)


def approve(sheet_id: int, manager: str) -> None:
    db.execute("UPDATE timesheets SET approved_by = ? WHERE id = ?", manager, sheet_id)
