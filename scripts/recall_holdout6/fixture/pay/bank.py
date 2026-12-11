"""Bank payment files (BACS) for net pay."""

from . import db


def payment_line(employee: dict, net_pence: int) -> str:
    return f"{employee['sort_code']},{employee['account']},{net_pence},{employee['employee_no']}"


def write_file(employer: str, month: str, lines: list[str]) -> int:
    return db.execute("INSERT INTO bank_files (employer, month, body, sent) VALUES (?, ?, ?, 0)",
                      employer, month, "\n".join(lines))


def mark_sent(file_id: int) -> None:
    db.execute("UPDATE bank_files SET sent = 1 WHERE id = ?", file_id)
