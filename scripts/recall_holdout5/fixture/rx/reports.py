"""Reports for branch managers."""

from . import db


def dispensed_by_product(branch: str, month: str) -> list[dict]:
    return [dict(r) for r in db.fetch(
        "SELECT product, COUNT(*) AS n FROM dispensed WHERE branch = ? AND month = ? "
        "GROUP BY product", branch, month)]


def owing(branch: str) -> list[dict]:
    return [dict(r) for r in db.fetch("SELECT * FROM owings WHERE branch = ?", branch)]
