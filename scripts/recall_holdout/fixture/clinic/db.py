"""In-memory tables standing in for the clinic database."""

from __future__ import annotations

TABLES: dict[str, dict[str, dict]] = {
    "patients": {},
    "practitioners": {},
    "appointments": {},
    "invoices": {},
    "audit": {},
    "outbox": {},
}


def put(table: str, key: str, row: dict) -> None:
    TABLES[table][key] = row


def get(table: str, key: str) -> dict | None:
    return TABLES[table].get(key)


def rows(table: str, **where: object) -> list[dict]:
    return [r for r in TABLES[table].values() if all(r.get(k) == v for k, v in where.items())]


def remove(table: str, key: str) -> None:
    TABLES[table].pop(key, None)
