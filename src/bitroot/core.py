"""The BitRoot Core facade.

``Core`` wires settings, storage and services together. It is the only object an
interface (CLI, HTTP API, MCP server, desktop shell) needs to construct:

    with Core.open() as core:
        core.projects.init_project(Path("."))
"""

from __future__ import annotations

import dataclasses
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import TracebackType
from typing import Self, TypeVar

from bitroot.config import Settings
from bitroot.domain.errors import BitrootError
from bitroot.domain.history import Interface
from bitroot.domain.models import Project
from bitroot.domain.search import ContextPackage
from bitroot.services.changes import ChangeService
from bitroot.services.doctor import DoctorService
from bitroot.services.git_history import GitHistoryService
from bitroot.services.history import HistoryService
from bitroot.services.indexing import IndexService, RefreshTooLarge
from bitroot.services.memory import MemoryService
from bitroot.services.memory_import import MemoryImportService
from bitroot.services.memory_observe import MemoryObserveService
from bitroot.services.memory_review import MemoryReviewService
from bitroot.services.memory_transfer import MemoryTransferService
from bitroot.services.projects import ProjectService
from bitroot.services.relationships import RelationshipService
from bitroot.services.search import SearchService
from bitroot.services.search_index import SearchIndexer
from bitroot.services.structure import StructureService
from bitroot.storage.database import LOCK_WAIT_S, connect, is_lock_error, set_lock_wait
from bitroot.storage.git_history import GitHistoryRepository
from bitroot.storage.history import HistoryRepository
from bitroot.storage.index import FileRepository, IndexRunRepository
from bitroot.storage.memory import MemoryRepository
from bitroot.storage.projects import ProjectRepository
from bitroot.storage.relationships import RelationshipRepository
from bitroot.storage.search import SearchRepository
from bitroot.storage.structure import StructureRepository
from bitroot.storage.suggestions import SuggestionRepository

T = TypeVar("T")

# Bookkeeping (the context history, agent sessions) is a write that no answer depends
# on. When another process holds the write lock (an index run, another agent's server)
# it waits this long and is then skipped, so reading never waits on it: agents give a
# hook 30 s, and SQLite's default wait for a writer is 30 s as well.
BOOKKEEPING_WAIT_S = 2.0
# Before an agent reads (a briefing, an MCP tool), the index is brought up to date so
# rules on code the agent just edited or deleted are flagged and pointers are current.
# Bounded so a read stays quick: more changed files than this (a branch switch, a first
# index) are left to `bitroot index` or the watcher; a busy lock is waited on this long.
REFRESH_MAX_CHANGED = 200
REFRESH_WAIT_S = 2.0


class Core:
    def __init__(self, settings: Settings, conn: sqlite3.Connection) -> None:
        self.settings = settings
        self._conn = conn
        structure = StructureRepository(conn)
        memories = MemoryRepository(conn)
        runs = IndexRunRepository(conn)
        search = SearchRepository(conn)
        indexer = SearchIndexer(search, structure, memories)
        files = FileRepository(conn)
        self.projects = ProjectService(ProjectRepository(conn))
        self.relationships = RelationshipService(
            conn, self.projects, files, structure, RelationshipRepository(conn)
        )
        self.changes = ChangeService(self.projects, files, structure, self.relationships, memories)
        self.structure = StructureService(self.projects, structure)
        git_history = GitHistoryRepository(conn)
        self.git_history = GitHistoryService(conn, self.projects, git_history)
        self.memory = MemoryService(
            conn, self.projects, memories, structure, search_indexer=indexer
        )
        self.memory_import = MemoryImportService(self.projects, self.memory)
        self.memory_transfer = MemoryTransferService(self.projects, self.memory)
        self.memory_review = MemoryReviewService(
            conn, self.projects, self.memory, SuggestionRepository(conn)
        )
        self.memory_observe = MemoryObserveService(
            self.projects, self.memory_review, structure, git_history
        )
        self.index = IndexService(
            conn,
            self.projects,
            files,
            runs,
            structure,
            memory_counts=self._memory_counts,
            search_indexer=indexer,
            relationships=self.relationships,
            relationship_counts=self.relationships.counts,
            history_sync=self.git_history.sync,
        )
        self.search = SearchService(
            conn,
            self.projects,
            search,
            indexer,
            structure,
            memories,
            self.memory,
            runs,
            relationships=self.relationships,
            git_history=git_history,
        )
        self.doctor = DoctorService(
            conn,
            self.projects,
            files,
            runs,
            structure,
            self.index,
            indexer,
            search,
            self.relationships,
        )

        self.history = HistoryService(
            conn, self.projects, HistoryRepository(conn), runs, enabled=settings.record_history
        )

    def brief(
        self,
        project_path: Path,
        task: str,
        interface: Interface,
        session_id: str | None = None,
        record: bool = True,
        **limits: int,
    ) -> ContextPackage:
        """A context package for ``task``, recorded in the context history (unless
        history is off) so it can be rated. What every interface should call."""
        started = time.perf_counter()
        package = self.search.context(project_path, task, **limits)
        elapsed = int((time.perf_counter() - started) * 1000)
        if not record:
            return package
        query_id = self.bookkeeping(
            lambda: self.history.record(package, project_path, interface, elapsed, session_id)
        )
        return dataclasses.replace(package, query_id=query_id)

    def refresh_before_reading(self, project_path: Path) -> str:
        """Bring the project's index up to date before an agent reads it, if that is
        quick. Never raises for an expected reason; returns what happened: "off",
        "current", "refreshed", "too_large", "busy" or "unavailable"."""
        if not self.settings.auto_refresh:
            return "off"
        try:
            with self._lock_wait(REFRESH_WAIT_S):
                run = self.index.refresh(project_path, max_changed=REFRESH_MAX_CHANGED)
        except RefreshTooLarge:
            return "too_large"
        except BitrootError:
            return "unavailable"  # not a project, root not accessible
        except sqlite3.OperationalError as exc:
            if not is_lock_error(exc):
                raise
            return "busy"  # someone else is writing, most likely indexing
        return "current" if run is None else "refreshed"

    def bookkeeping(self, write: Callable[[], T]) -> T | None:
        """Run a write that no answer depends on; None if another process kept the
        write lock for more than BOOKKEEPING_WAIT_S."""
        try:
            with self._lock_wait(BOOKKEEPING_WAIT_S):
                return write()
        except sqlite3.OperationalError as exc:
            if not is_lock_error(exc):
                raise
            return None

    @contextmanager
    def _lock_wait(self, seconds: float) -> Iterator[None]:
        set_lock_wait(self._conn, seconds)
        try:
            yield
        finally:
            set_lock_wait(self._conn, LOCK_WAIT_S)

    def _memory_counts(self, project: Project) -> dict[str, int]:
        counts = self.memory.counts(project)
        waiting = self.memory_review.pending_count(project)
        if waiting:
            counts["suggested"] = waiting  # agents' suggestions waiting for a person
        return counts

    @classmethod
    def open(cls, settings: Settings | None = None) -> Core:
        settings = settings or Settings.from_env()
        return cls(settings, connect(settings.database_path))

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
