"""Journal export to the employer's accounting system."""

from . import db


def journal(employer: str, month: str, totals: dict) -> int:
    return db.execute("INSERT INTO journals (employer, month, body) VALUES (?, ?, ?)",
                      employer, month, repr(totals))
