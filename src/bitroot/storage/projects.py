"""Persistence for :class:`~bitroot.domain.models.Project`."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from bitroot.domain.errors import ProjectConflictError
from bitroot.domain.models import Project

_COLUMNS = "id, name, root_path, created_at, updated_at"


def _row_to_project(row: sqlite3.Row) -> Project:
    return Project(
        id=row["id"],
        name=row["name"],
        root_path=Path(row["root_path"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


class ProjectRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def add(self, project: Project) -> None:
        try:
            self._conn.execute(
                f"INSERT INTO projects ({_COLUMNS}) VALUES (?, ?, ?, ?, ?)",
                (
                    project.id,
                    project.name,
                    str(project.root_path),
                    project.created_at.isoformat(),
                    project.updated_at.isoformat(),
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ProjectConflictError(
                f"A project is already registered at {project.root_path}"
            ) from exc

    def get(self, project_id: str) -> Project | None:
        row = self._conn.execute(
            f"SELECT {_COLUMNS} FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        return _row_to_project(row) if row else None

    def get_by_root(self, root_path: Path) -> Project | None:
        row = self._conn.execute(
            f"SELECT {_COLUMNS} FROM projects WHERE root_path = ?", (str(root_path),)
        ).fetchone()
        return _row_to_project(row) if row else None

    def list(self) -> list[Project]:
        rows = self._conn.execute(f"SELECT {_COLUMNS} FROM projects ORDER BY name, root_path")
        return [_row_to_project(r) for r in rows]
