"""Stock levels, batches and expiry."""

from . import clock, db


def level(product: str, branch: str) -> int:
    rows = db.fetch("SELECT SUM(quantity) AS q FROM batches WHERE product = ? AND branch = ?",
                    product, branch)
    return int(rows[0]["q"] or 0)


def pick_batch(product: str, branch: str, quantity: int) -> dict | None:
    today = clock.now().date().isoformat()
    rows = db.fetch(
        "SELECT * FROM batches WHERE product = ? AND branch = ? AND quantity >= ? "
        "AND expires > ? AND recalled = 0 ORDER BY expires",
        product, branch, quantity, today,
    )
    return dict(rows[0]) if rows else None


def take(batch_id: int, quantity: int) -> None:
    db.execute("UPDATE batches SET quantity = quantity - ? WHERE id = ?", quantity, batch_id)


def adjust(batch_id: int, delta: int, reason: str) -> None:
    db.execute("UPDATE batches SET quantity = quantity + ? WHERE id = ?", delta, batch_id)
    db.execute("INSERT INTO adjustments (batch_id, delta, reason) VALUES (?, ?, ?)",
               batch_id, delta, reason)


def expired(branch: str) -> list[dict]:
    today = clock.now().date().isoformat()
    return [dict(r) for r in db.fetch(
        "SELECT * FROM batches WHERE branch = ? AND expires <= ?", branch, today)]
