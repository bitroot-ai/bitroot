"""In-memory store standing in for the database in this service's tests."""

from typing import Any

TABLES: dict[str, dict[str, Any]] = {"orders": {}, "refunds": {}, "customers": {}}


def put(table: str, key: str, row: Any) -> None:
    TABLES[table][key] = row


def get(table: str, key: str) -> Any:
    return TABLES[table].get(key)


def all_rows(table: str) -> list[Any]:
    return list(TABLES[table].values())
