"""Claims to the payer for dispensed items."""

from . import clock, db


def create(rx_no: str, items: list[dict]) -> int:
    month = clock.now().strftime("%Y-%m")
    return db.execute("INSERT INTO claims (rx_no, month, status) VALUES (?, ?, 'draft')",
                      rx_no, month)


def submit_month(month: str) -> int:
    return db.execute("UPDATE claims SET status = 'submitted' WHERE month = ? AND status = 'draft'",
                      month)


def get(claim_id: int) -> dict:
    return dict(db.fetch("SELECT * FROM claims WHERE id = ?", claim_id)[0])
