"""SQL access for the whole application."""

import sqlite3
from contextlib import contextmanager

_conn = sqlite3.connect("dispensary.db", check_same_thread=False)
_conn.row_factory = sqlite3.Row


def execute(sql: str, *params: object) -> int:
    cur = _conn.execute(sql, params)
    _conn.commit()
    return cur.lastrowid or 0


def fetch(sql: str, *params: object) -> list[sqlite3.Row]:
    return _conn.execute(sql, params).fetchall()


@contextmanager
def transaction():
    try:
        yield _conn
        _conn.commit()
    except Exception:
        _conn.rollback()
        raise
