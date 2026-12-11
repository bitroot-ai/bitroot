"""In-memory tables standing in for the depot database."""

from __future__ import annotations

TABLES: dict[str, dict[str, dict]] = {
    "parcels": {},
    "scans": {},
    "drivers": {},
    "routes": {},
    "returns": {},
    "charges": {},
    "messages": {},
    "audit": {},
}
_COUNTER = {"value": 5000}


def next_id(prefix: str) -> str:
    _COUNTER["value"] += 1
    return f"{prefix}{_COUNTER['value']}"


def save(table: str, row: dict) -> dict:
    TABLES[table][row["id"]] = row
    return row


def load(table: str, row_id: str) -> dict | None:
    return TABLES[table].get(row_id)


def select(table: str, **where: object) -> list[dict]:
    return [r for r in TABLES[table].values() if all(r.get(k) == v for k, v in where.items())]
