"""Income tax and national insurance."""

from . import db


def tax_code(employee_no: str) -> str:
    rows = db.fetch("SELECT code FROM tax_codes WHERE employee_no = ? ORDER BY since DESC",
                    employee_no)
    return rows[0]["code"] if rows else "1257L"


def income_tax(gross_pence: int, code: str, period: int) -> int:
    allowance = int(code.rstrip("LMNT") or 0) * 10 * 100 // 12
    taxable = max(gross_pence - allowance, 0)
    return taxable * 20 // 100


def national_insurance(gross_pence: int) -> int:
    threshold = 104_800
    return max(gross_pence - threshold, 0) * 8 // 100
