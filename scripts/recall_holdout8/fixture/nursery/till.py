"""The till: baskets, totals and taking payment."""

from nursery.plants import find_plant
from nursery.stock import StockLedger


class Basket:
    def __init__(self, conn):
        self.conn = conn
        self.lines: list[tuple[str, int]] = []

    def add(self, sku: str, qty: int = 1) -> None:
        self.lines.append((sku, qty))

    def total(self) -> int:
        return sum(find_plant(self.conn, sku).price_pence * qty for sku, qty in self.lines)

    def checkout(self) -> bool:
        ledger = StockLedger(self.conn)
        return all(ledger.reserve(sku, qty) for sku, qty in self.lines)


def price_list_version(conn) -> str:
    return conn.execute("SELECT value FROM meta WHERE key = 'price_list'").fetchone()[0]
