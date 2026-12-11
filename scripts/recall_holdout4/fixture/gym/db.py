"""Database access. Every query goes through here."""

from __future__ import annotations

import sqlite3

_conn: sqlite3.Connection | None = None


def connect(path: str = "gym.db") -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(path)
        _conn.row_factory = sqlite3.Row
    return _conn


def fetch(sql: str, *params: object) -> list[sqlite3.Row]:
    return list(connect().execute(sql, params))


def execute(sql: str, *params: object) -> None:
    with connect():
        connect().execute(sql, params)
