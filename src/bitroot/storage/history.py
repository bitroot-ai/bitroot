"""Persistence for agent sessions and context queries."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime

from bitroot.domain.history import (
    AgentSession,
    ContextItems,
    ContextQuery,
    Interface,
    Rating,
)

_QUERY_COLUMNS = (
    "id, project_id, session_id, interface, task, created_at, duration_ms, index_run_id, "
    "items_json, warnings, rating, rating_note, rated_by, rated_at"
)
_SESSION_COLUMNS = (
    "id, interface, client_name, client_version, writes_allowed, started_at, last_seen_at, "
    "ended_at, tool_calls"
)


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _row_to_query(r: sqlite3.Row) -> ContextQuery:
    items = json.loads(r["items_json"])
    return ContextQuery(
        id=r["id"],
        project_id=r["project_id"],
        session_id=r["session_id"],
        interface=Interface(r["interface"]),
        task=r["task"],
        created_at=datetime.fromisoformat(r["created_at"]),
        duration_ms=r["duration_ms"],
        index_run_id=r["index_run_id"],
        items=ContextItems(
            code=items.get("code", []),
            files=items.get("files", []),
            memories=items.get("memories", []),
            related=items.get("related", []),
            routes=items.get("routes", []),
        ),
        warnings=r["warnings"],
        rating=Rating(r["rating"]) if r["rating"] else None,
        rating_note=r["rating_note"],
        rated_by=r["rated_by"],
        rated_at=_dt(r["rated_at"]),
    )


def _row_to_session(r: sqlite3.Row) -> AgentSession:
    return AgentSession(
        id=r["id"],
        interface=Interface(r["interface"]),
        client_name=r["client_name"],
        client_version=r["client_version"],
        writes_allowed=bool(r["writes_allowed"]),
        started_at=datetime.fromisoformat(r["started_at"]),
        last_seen_at=datetime.fromisoformat(r["last_seen_at"]),
        ended_at=_dt(r["ended_at"]),
        tool_calls=r["tool_calls"],
    )


class HistoryRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    # -- sessions ----------------------------------------------------------------------

    def add_session(self, s: AgentSession) -> None:
        self._conn.execute(
            f"INSERT INTO agent_sessions ({_SESSION_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                s.id, s.interface.value, s.client_name, s.client_version, int(s.writes_allowed),
                s.started_at.isoformat(), s.last_seen_at.isoformat(),
                s.ended_at.isoformat() if s.ended_at else None, s.tool_calls,
            ),
        )  # fmt: skip

    def touch_session(
        self,
        session_id: str,
        at: datetime,
        calls: int = 1,
        client_name: str | None = None,
        client_version: str | None = None,
    ) -> None:
        self._conn.execute(
            "UPDATE agent_sessions SET last_seen_at = ?, tool_calls = tool_calls + ?, "
            "client_name = COALESCE(client_name, ?), "
            "client_version = COALESCE(client_version, ?) WHERE id = ?",
            (at.isoformat(), calls, client_name, client_version, session_id),
        )

    def end_session(self, session_id: str, at: datetime) -> None:
        self._conn.execute(
            "UPDATE agent_sessions SET ended_at = ? WHERE id = ? AND ended_at IS NULL",
            (at.isoformat(), session_id),
        )

    def sessions(self, limit: int) -> list[AgentSession]:
        rows = self._conn.execute(
            f"SELECT {_SESSION_COLUMNS} FROM agent_sessions "
            "ORDER BY started_at DESC, rowid DESC LIMIT ?",
            (limit,),
        )
        return [_row_to_session(r) for r in rows]

    # -- queries -----------------------------------------------------------------------

    def add_query(self, q: ContextQuery) -> None:
        items = {
            "code": q.items.code,
            "files": q.items.files,
            "memories": q.items.memories,
            "related": q.items.related,
            "routes": q.items.routes,
        }
        self._conn.execute(
            f"INSERT INTO context_queries ({_QUERY_COLUMNS}) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                q.id, q.project_id, q.session_id, q.interface.value, q.task,
                q.created_at.isoformat(), q.duration_ms, q.index_run_id,
                json.dumps(items), q.warnings, None, None, None, None,
            ),
        )  # fmt: skip

    def prune(self, project_id: str, keep: int) -> None:
        """Keep the newest ``keep`` queries of a project, and every rated one."""
        self._conn.execute(
            "DELETE FROM context_queries WHERE project_id = ? AND rating IS NULL AND id NOT IN "
            "(SELECT id FROM context_queries WHERE project_id = ? "
            " ORDER BY created_at DESC, rowid DESC LIMIT ?)",
            (project_id, project_id, keep),
        )

    def get_query(self, project_id: str, query_id: str) -> list[ContextQuery]:
        """By full id or unique prefix (several results = ambiguous)."""
        rows = self._conn.execute(
            f"SELECT {_QUERY_COLUMNS} FROM context_queries "
            "WHERE project_id = ? AND id LIKE ? ESCAPE '\\' LIMIT 2",
            (project_id, query_id.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
             + "%"),
        )  # fmt: skip
        return [_row_to_query(r) for r in rows]

    def rate(self, query_id: str, rating: Rating, note: str | None, by: str, at: datetime) -> None:
        self._conn.execute(
            "UPDATE context_queries SET rating = ?, rating_note = ?, rated_by = ?, rated_at = ? "
            "WHERE id = ?",
            (rating.value, note, by, at.isoformat(), query_id),
        )

    def queries(self, project_id: str, limit: int) -> list[ContextQuery]:
        rows = self._conn.execute(
            f"SELECT {_QUERY_COLUMNS} FROM context_queries WHERE project_id = ? "
            "ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (project_id, limit),
        )
        return [_row_to_query(r) for r in rows]

    def all_queries(self, project_id: str) -> list[ContextQuery]:
        rows = self._conn.execute(
            f"SELECT {_QUERY_COLUMNS} FROM context_queries WHERE project_id = ? "
            "ORDER BY created_at DESC, rowid DESC",
            (project_id,),
        )
        return [_row_to_query(r) for r in rows]
