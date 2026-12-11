"""Year-end forms for employees."""

from . import db


def p60(employee_no: str, tax_year: str) -> dict:
    rows = db.fetch("SELECT SUM(gross) AS g, SUM(tax) AS t FROM payslip_lines "
                    "WHERE employee_no = ? AND tax_year = ?", employee_no, tax_year)
    return {"employee_no": employee_no, "gross": rows[0]["g"], "tax": rows[0]["t"]}
