"""Stock levels per plant and per shop."""

from nursery.db import transaction


class StockLedger:
    def __init__(self, conn):
        self.conn = conn

    def on_hand(self, sku: str) -> int:
        row = self.conn.execute("SELECT qty FROM stock WHERE sku = ?", (sku,)).fetchone()
        return row[0] if row else 0

    def reserve(self, sku: str, qty: int) -> bool:
        with transaction(self.conn):
            cur = self.conn.execute(
                "UPDATE stock SET qty = qty - ? WHERE sku = ? AND qty >= ?", (qty, sku, qty)
            )
            return cur.rowcount == 1
