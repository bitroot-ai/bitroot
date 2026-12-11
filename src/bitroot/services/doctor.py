"""Index consistency checks and repair ("bitroot doctor").

Checks that the database is intact and that the data derived from a project's stored
facts (code structure, file words, search documents, relationships) still matches
those facts. Repair only rebuilds derived data and re-indexes; it never changes or
removes engineering memory, and never writes into the repository.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from bitroot.domain.models import IndexRunStatus, Project
from bitroot.services.indexing import WORD_LANGUAGES, IndexService
from bitroot.services.projects import ProjectService
from bitroot.services.relationships import RelationshipService
from bitroot.services.search_index import SearchIndexer
from bitroot.storage.database import transaction
from bitroot.storage.index import FileRepository, IndexRunRepository
from bitroot.storage.search import SearchRepository
from bitroot.storage.structure import StructureRepository


class Health(StrEnum):
    OK = "ok"
    WARNING = "warning"  # usable, but something is out of date or was interrupted
    PROBLEM = "problem"  # results may be wrong until repaired


@dataclass(frozen=True, slots=True)
class Finding:
    check: str
    health: Health
    detail: str
    repair: str | None = None  # what --repair would do about it


@dataclass(frozen=True, slots=True)
class DoctorReport:
    project: Project
    findings: list[Finding] = field(default_factory=list)
    repaired: list[str] = field(default_factory=list)

    @property
    def health(self) -> Health:
        levels = {f.health for f in self.findings}
        for level in (Health.PROBLEM, Health.WARNING):
            if level in levels:
                return level
        return Health.OK


class DoctorService:
    def __init__(
        self,
        conn: sqlite3.Connection,
        projects: ProjectService,
        files: FileRepository,
        runs: IndexRunRepository,
        structure: StructureRepository,
        index: IndexService,
        search_indexer: SearchIndexer,
        search: SearchRepository,
        relationships: RelationshipService,
    ) -> None:
        self._conn = conn
        self._projects = projects
        self._files = files
        self._runs = runs
        self._structure = structure
        self._index = index
        self._search = search_indexer
        self._search_rows = search
        self._relationships = relationships

    def check(self, path: Path, repair: bool = False) -> DoctorReport:
        project = self._projects.find_project(path)
        findings = self._findings(project)
        repaired: list[str] = []
        if repair and any(f.repair for f in findings):
            repaired = self._repair(project, findings)
            findings = self._findings(project)
        return DoctorReport(project=project, findings=findings, repaired=repaired)

    # -- checks ------------------------------------------------------------------------

    def _findings(self, project: Project) -> list[Finding]:
        out: list[Finding] = []
        out.append(self._database())
        if not project.root_path.is_dir():
            out.append(
                Finding(
                    "repository",
                    Health.PROBLEM,
                    f"{project.root_path} is not accessible (drive unmounted or moved?)",
                )
            )
            return out  # the remaining checks compare with the working tree's index
        out.append(Finding("repository", Health.OK, str(project.root_path)))

        recovered = self._index.recover_interrupted(project)
        if recovered:
            out.append(
                Finding(
                    "interrupted runs",
                    Health.WARNING,
                    f"{len(recovered)} index run(s) were interrupted and are now marked "
                    "failed; the index is as the last finished run left it",
                    "re-index",
                )
            )
        if self._runs.latest(project.id, IndexRunStatus.SUCCEEDED) is None:
            out.append(Finding("index", Health.WARNING, "never indexed", "index"))
            return out

        states = self._structure.parse_states(project.id)
        stale = sorted(p for p, s in states.items() if s.is_stale)
        out.append(
            Finding(
                "code structure",
                Health.WARNING if stale else Health.OK,
                f"{len(stale)} file(s) parsed from older content, e.g. {stale[0]}"
                if stale
                else "matches every indexed file's content",
                "re-index" if stale else None,
            )
        )

        word_hashes = self._structure.word_hashes(project.id)
        missing = sorted(
            p
            for p, s in states.items()
            if s.language in WORD_LANGUAGES and word_hashes.get(p) != s.content_hash
        )
        out.append(
            Finding(
                "file words",
                Health.WARNING if missing else Health.OK,
                f"{len(missing)} file(s) without current words for search"
                if missing
                else "current for every searchable file",
                "re-index" if missing else None,
            )
        )

        out.append(self._search_documents(project, len(states)))
        current = self._relationships.is_current(project)
        out.append(
            Finding(
                "relationships",
                Health.OK if current else Health.WARNING,
                "derived by the current resolver" if current else "derived by an older resolver",
                None if current else "rebuild relationships",
            )
        )
        return out

    def _database(self) -> Finding:
        problems = [r[0] for r in self._conn.execute("PRAGMA quick_check") if r[0] != "ok"]
        problems += [
            f"foreign key: {r[0]} row {r[1]} -> {r[2]}"
            for r in self._conn.execute("PRAGMA foreign_key_check")
        ]
        try:
            self._conn.execute("INSERT INTO search_index(search_index) VALUES ('integrity-check')")
        except sqlite3.DatabaseError as exc:
            problems.append(f"search index: {exc}")
        if problems:
            return Finding(
                "database",
                Health.PROBLEM,
                "; ".join(problems[:5]),
                "rebuild search documents" if all("search" in p for p in problems) else None,
            )
        return Finding("database", Health.OK, "SQLite integrity and foreign keys OK")

    def _search_documents(self, project: Project, file_count: int) -> Finding:
        orphans = self._search_rows.orphans()
        if orphans:
            return Finding(
                "search documents",
                Health.PROBLEM,
                f"{orphans} search rows without metadata (an interrupted write?)",
                "rebuild search documents",
            )
        if not self._search.is_current(project):
            return Finding(
                "search documents",
                Health.WARNING,
                "built by an older version (rebuilt on next search)",
                "rebuild search documents",
            )
        row = self._conn.execute(
            "SELECT COUNT(*) FROM search_docs WHERE project_id = ? AND kind = 'file'",
            (project.id,),
        ).fetchone()
        if int(row[0]) != file_count:
            return Finding(
                "search documents",
                Health.PROBLEM,
                f"{row[0]} file documents for {file_count} indexed files",
                "rebuild search documents",
            )
        return Finding("search documents", Health.OK, f"one per indexed file ({file_count})")

    # -- repair --------------------------------------------------------------------------

    def _repair(self, project: Project, findings: list[Finding]) -> list[str]:
        actions = {f.repair for f in findings if f.repair}
        done: list[str] = []
        if actions & {"index", "re-index"}:
            run = self._index.index_project(project.root_path)
            done.append(f"re-indexed (run {run.id})")
        if "rebuild search documents" in actions:
            with transaction(self._conn):
                self._search_rows.delete_orphans()
                self._search.rebuild(project)
            done.append("rebuilt search documents")
        if "rebuild relationships" in actions:
            with transaction(self._conn):
                count = self._relationships.rebuild(project)
            done.append(f"rebuilt {count} relationships")
        return done
