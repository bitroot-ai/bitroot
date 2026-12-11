"""Workplace pensions: enrolment, opt-outs and contributions."""

from . import clock, db


def enrolled(employee_no: str) -> bool:
    rows = db.fetch("SELECT opted_out FROM pensions WHERE employee_no = ?", employee_no)
    return bool(rows) and not rows[0]["opted_out"]


def contribution(gross_pence: int) -> tuple[int, int]:
    return gross_pence * 5 // 100, gross_pence * 3 // 100


def opt_out(employee_no: str) -> None:
    db.execute("UPDATE pensions SET opted_out = 1, opted_out_on = ? WHERE employee_no = ?",
               clock.today().isoformat(), employee_no)
