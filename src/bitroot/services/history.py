"""Context queries and agent sessions: recording, rating and quality summaries.

Every context package an interface produces is logged with references to what it
returned (never file contents), the index run it was answered from, and how long it
took. A person or agent can rate it. The summary is the blueprint's "context quality
evaluation" from real use, alongside the acceptance test's measurement against git
history (ADR 0014).

Everything stays in the local database. ``Settings.record_history = False``
(``BITROOT_HISTORY=off``) stops recording; ratings of already-recorded queries still
work.
"""

from __future__ import annotations

import sqlite3
import statistics
from collections import Counter
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from bitroot.domain.errors import InvalidInputError, QueryNotFoundError
from bitroot.domain.history import (
    AgentSession,
    ContextItems,
    ContextQuality,
    ContextQuery,
    Interface,
    Rating,
)
from bitroot.domain.memory import redact_secrets
from bitroot.domain.models import IndexRunStatus, new_id, utc_now
from bitroot.domain.search import ContextPackage
from bitroot.services.projects import ProjectService
from bitroot.storage.database import transaction
from bitroot.storage.history import HistoryRepository
from bitroot.storage.index import IndexRunRepository

KEEP_UNRATED = 5000  # newest unrated queries kept per project; rated ones are always kept
MAX_NOTE_CHARS = 2000


class HistoryService:
    def __init__(
        self,
        conn: sqlite3.Connection,
        projects: ProjectService,
        history: HistoryRepository,
        runs: IndexRunRepository,
        enabled: bool = True,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._conn = conn
        self._projects = projects
        self._history = history
        self._runs = runs
        self.enabled = enabled
        self._clock = clock

    # -- sessions ----------------------------------------------------------------------

    def start_session(
        self,
        interface: Interface,
        client_name: str | None = None,
        client_version: str | None = None,
        writes_allowed: bool = False,
    ) -> AgentSession | None:
        if not self.enabled:
            return None
        now = self._clock()
        session = AgentSession(
            id=new_id(),
            interface=interface,
            started_at=now,
            last_seen_at=now,
            client_name=client_name,
            client_version=client_version,
            writes_allowed=writes_allowed,
        )
        self._history.add_session(session)
        return session

    def touch_session(
        self,
        session_id: str | None,
        client_name: str | None = None,
        client_version: str | None = None,
    ) -> None:
        if self.enabled and session_id:
            self._history.touch_session(session_id, self._clock(), 1, client_name, client_version)

    def end_session(self, session_id: str | None) -> None:
        if self.enabled and session_id:
            self._history.end_session(session_id, self._clock())

    def sessions(self, limit: int = 20) -> list[AgentSession]:
        return self._history.sessions(limit)

    # -- queries -----------------------------------------------------------------------

    def record(
        self,
        package: ContextPackage,
        project_path: Path,
        interface: Interface,
        duration_ms: int,
        session_id: str | None = None,
    ) -> str | None:
        """Log a context package; returns its query id (None when recording is off)."""
        if not self.enabled:
            return None
        project = self._projects.find_project(project_path)
        last = self._runs.latest(project.id, IndexRunStatus.SUCCEEDED)
        query = ContextQuery(
            id=new_id(),
            project_id=project.id,
            session_id=session_id,
            interface=interface,
            task=redact_secrets(package.task),  # history is kept: no credentials
            created_at=self._clock(),
            duration_ms=duration_ms,
            index_run_id=last.id if last else None,
            items=ContextItems(
                code=[h.ref for h in package.code],
                files=[h.ref for h in package.files],
                memories=[m.memory.id for m in package.memories],
                related=[f"{r.path}::{r.symbol}" if r.symbol else r.path for r in package.related],
                routes=[f"{r.method} {r.route} @ {r.path}:{r.line}" for r in package.routes],
            ),
            warnings=len(package.warnings),
        )
        with transaction(self._conn):
            self._history.add_query(query)
            self._history.prune(project.id, KEEP_UNRATED)
        return query.id

    def get(self, project_path: Path, query_id: str) -> ContextQuery:
        project = self._projects.find_project(project_path)
        found = self._history.get_query(project.id, query_id.strip())
        if not found:
            raise QueryNotFoundError(f"No context query '{query_id}' in project '{project.name}'")
        if len(found) > 1:
            raise InvalidInputError(f"'{query_id}' matches several queries; use more characters")
        return found[0]

    def rate(
        self,
        project_path: Path,
        query_id: str,
        rating: Rating,
        by: str,
        note: str | None = None,
    ) -> ContextQuery:
        """Record whether a context package helped. Rating again replaces the rating."""
        if not by.strip():
            raise InvalidInputError("A rating needs a rater (person or agent name)")
        if note is not None and len(note) > MAX_NOTE_CHARS:
            raise InvalidInputError(f"Note is longer than {MAX_NOTE_CHARS} characters")
        query = self.get(project_path, query_id)
        self._history.rate(
            query.id, rating, (note or "").strip() or None, by.strip(), self._clock()
        )
        return self.get(project_path, query.id)

    def queries(self, project_path: Path, limit: int = 20) -> list[ContextQuery]:
        if not 1 <= limit <= 500:
            raise InvalidInputError("limit must be between 1 and 500")
        project = self._projects.find_project(project_path)
        return self._history.queries(project.id, limit)

    def all_queries(self, project_path: Path) -> list[ContextQuery]:
        """Every recorded query of the project, newest first (for `bitroot report`)."""
        return self._history.all_queries(self._projects.find_project(project_path).id)

    def quality(self, project_path: Path) -> ContextQuality:
        project = self._projects.find_project(project_path)
        queries = self._history.all_queries(project.id)
        rated = [q for q in queries if q.rating is not None]
        ratings = Counter(q.rating.value for q in rated if q.rating is not None)
        return ContextQuality(
            queries=len(queries),
            by_interface=dict(Counter(q.interface.value for q in queries).most_common()),
            rated=len(rated),
            ratings={r.value: ratings.get(r.value, 0) for r in Rating},
            useful_share=round(ratings.get(Rating.USEFUL.value, 0) / len(rated), 3)
            if rated
            else None,
            median_ms=int(statistics.median(q.duration_ms for q in queries)) if queries else None,
            sessions=len({q.session_id for q in queries if q.session_id}),
            not_useful_tasks=[q.task for q in rated if q.rating is Rating.NOT_USEFUL][:10],
        )
