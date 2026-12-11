"""The plant catalogue."""

from dataclasses import dataclass


@dataclass
class Plant:
    sku: str
    common_name: str
    botanical_name: str | None
    price_pence: int


def find_plant(conn, sku: str) -> Plant | None:
    row = conn.execute("SELECT sku, common_name, botanical_name, price_pence FROM plants WHERE sku = ?", (sku,)).fetchone()
    return Plant(*row) if row else None
