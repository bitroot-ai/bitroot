"""Read-only queries over parsed code structure."""

from __future__ import annotations

from pathlib import Path

from bitroot.domain.errors import FileNotIndexedError, InvalidInputError
from bitroot.domain.models import FileOutline, ProjectRoute
from bitroot.services.projects import ProjectService
from bitroot.storage.structure import StructureRepository


class StructureService:
    def __init__(self, projects: ProjectService, structure: StructureRepository) -> None:
        self._projects = projects
        self._structure = structure

    def outline(self, path: Path) -> FileOutline:
        """Symbols and imports of one indexed file, as of the last index run."""
        target = path.expanduser().resolve()
        project = self._projects.find_project(target)
        relative = target.relative_to(project.root_path).as_posix()
        state = self._structure.parse_state(project.id, relative)
        if state is None:
            raise FileNotIndexedError(
                f"{relative} is not in the index of '{project.name}'. It may be excluded, "
                "or new since the last run — try `bitroot index`."
            )
        return FileOutline(
            project_id=project.id,
            path=relative,
            language=state.language,
            parse_status=state.status,
            is_stale=state.is_stale,
            symbols=self._structure.symbols(project.id, relative),
            imports=self._structure.imports(project.id, relative),
        )

    def routes(
        self, project_path: Path, method: str | None = None, match: str | None = None
    ) -> list[ProjectRoute]:
        """HTTP routes declared in the project's code (ADR 0018), as of the last index run.

        ``method`` filters by HTTP method (``ANY`` routes always match); ``match`` keeps
        routes whose path, handler or file contains the text (case-insensitive).
        """
        project = self._projects.find_project(project_path)
        wanted = method.strip().upper() if method else None
        if wanted is not None and not wanted.isalpha():
            raise InvalidInputError(f"'{method}' is not an HTTP method")
        needle = (match or "").strip().lower()
        return [
            r
            for r in self._structure.routes(project.id)
            if (wanted is None or r.method in (wanted, "ANY"))
            and (
                not needle
                or needle in r.route.lower()
                or needle in (r.handler or "").lower()
                or needle in r.path.lower()
            )
        ]
