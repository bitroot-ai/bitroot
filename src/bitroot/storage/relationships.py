"""Persistence for derived relationships."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable

from bitroot.domain.relationships import RelationKind, Relationship, Resolution


class RelationshipRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def replace_all(self, project_id: str, relationships: Iterable[Relationship]) -> int:
        """Swap a project's relationships for a fresh derivation. Call inside a transaction."""
        self._conn.execute("DELETE FROM relationships WHERE project_id = ?", (project_id,))
        cursor = self._conn.executemany(
            "INSERT INTO relationships (project_id, kind, source_path, source_symbol, "
            "target_path, target_symbol, target_name, resolution, method, line) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                (project_id, r.kind.value, r.source_path, r.source_symbol, r.target_path,
                 r.target_symbol, r.target_name, r.resolution.value, r.method, r.line)
                for r in relationships
            ),
        )  # fmt: skip
        return cursor.rowcount

    def all(self, project_id: str) -> list[Relationship]:
        rows = self._conn.execute(
            "SELECT kind, source_path, source_symbol, target_path, target_symbol, target_name, "
            "resolution, method, line FROM relationships WHERE project_id = ? ORDER BY id",
            (project_id,),
        )
        return [
            Relationship(
                kind=RelationKind(r["kind"]),
                source_path=r["source_path"],
                source_symbol=r["source_symbol"],
                target_path=r["target_path"],
                target_symbol=r["target_symbol"],
                target_name=r["target_name"],
                resolution=Resolution(r["resolution"]),
                method=r["method"],
                line=r["line"],
            )
            for r in rows
        ]

    def counts(self, project_id: str) -> dict[str, dict[str, int]]:
        """kind -> resolution -> count."""
        counts: dict[str, dict[str, int]] = {}
        rows = self._conn.execute(
            "SELECT kind, resolution, COUNT(*) AS n FROM relationships WHERE project_id = ? "
            "GROUP BY kind, resolution ORDER BY kind, resolution",
            (project_id,),
        )
        for r in rows:
            counts.setdefault(r["kind"], {})[r["resolution"]] = int(r["n"])
        return counts

    def version(self, project_id: str) -> int | None:
        row = self._conn.execute(
            "SELECT relationship_version FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        return row[0] if row else None

    def set_version(self, project_id: str, version: int) -> None:
        self._conn.execute(
            "UPDATE projects SET relationship_version = ? WHERE id = ?", (version, project_id)
        )
