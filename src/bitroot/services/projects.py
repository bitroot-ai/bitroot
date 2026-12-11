"""Project registration and status use cases."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from bitroot.domain.errors import InvalidPathError, ProjectConflictError, ProjectNotFoundError
from bitroot.domain.models import (
    InitResult,
    Project,
    new_id,
    path_within,
    utc_now,
)
from bitroot.storage.projects import ProjectRepository


def _resolve_directory(path: Path) -> Path:
    try:
        resolved = path.expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise InvalidPathError(f"Path does not exist: {path}") from exc
    if not resolved.is_dir():
        raise InvalidPathError(f"Not a directory: {resolved}")
    return resolved


class ProjectService:
    def __init__(
        self, projects: ProjectRepository, clock: Callable[[], datetime] = utc_now
    ) -> None:
        self._projects = projects
        self._clock = clock

    def init_project(self, path: Path, name: str | None = None) -> InitResult:
        """Register ``path`` as a project. Idempotent for an already-registered root.

        Nested projects are rejected in both directions so every file belongs to
        at most one project — this keeps future indexing and memory ownership
        unambiguous.
        """
        root = _resolve_directory(path)
        existing = self._projects.get_by_root(root)
        if existing is not None:
            return InitResult(project=existing, created=False)

        for other in self._projects.list():
            if other.contains(root):
                raise ProjectConflictError(
                    f"{root} is inside existing project '{other.name}' ({other.root_path})"
                )
            if path_within(root, other.root_path):
                raise ProjectConflictError(
                    f"{root} contains existing project '{other.name}' ({other.root_path})"
                )

        clean_name = (name or root.name).strip()
        if not clean_name:
            raise InvalidPathError("Project name must not be empty")
        now = self._clock()
        project = Project(
            id=new_id(), name=clean_name, root_path=root, created_at=now, updated_at=now
        )
        self._projects.add(project)
        return InitResult(project=project, created=True)

    def find_project(self, path: Path) -> Project:
        """Return the project whose root is ``path`` or one of its ancestors."""
        target = _resolve_directory(path) if path.is_dir() else path.expanduser().resolve()
        for project in self._projects.list():
            if project.contains(target):
                return project
        if not target.exists():
            raise ProjectNotFoundError(f"{target} does not exist. Check the path.")
        raise ProjectNotFoundError(
            f"No BitRoot project contains {target}. Run `bitroot init` in the repository root."
        )

    def get_project(self, project_id: str) -> Project:
        project = self._projects.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project with id '{project_id}'")
        return project

    def list_projects(self) -> list[Project]:
        return self._projects.list()
