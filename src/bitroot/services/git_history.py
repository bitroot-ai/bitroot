"""Git history: incremental ingestion at index time, per-file history and co-change.

Ingestion runs after an index run, and on each continuous-indexing check, but reads
``git log`` only when ``HEAD`` moved. When the previous head is an ancestor of the new
one, only the new commits are read; otherwise (history rewritten, branch switched to
an unrelated line) the stored history is replaced. The newest ``MAX_COMMITS`` commits
that touch the project are kept.

History is auxiliary: a failure here is logged and never fails indexing.
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from bitroot.domain.errors import GitError, InvalidInputError
from bitroot.domain.git_history import CoChange, FileHistory
from bitroot.domain.models import Project, utc_now
from bitroot.services.projects import ProjectService
from bitroot.storage.database import transaction
from bitroot.storage.git_history import GitHistoryRepository
from bitroot.vcs import GitRepository

log = logging.getLogger(__name__)

MAX_COMMITS = 5000
MAX_COMMIT_FILES = 50  # larger commits are ignored for co-change (bulk edits, moves)
MIN_TOGETHER = 2  # one shared commit is coincidence, not a pattern


class GitHistoryService:
    def __init__(
        self,
        conn: sqlite3.Connection,
        projects: ProjectService,
        history: GitHistoryRepository,
        clock: Callable[[], datetime] = utc_now,
        max_commits: int = MAX_COMMITS,
    ) -> None:
        self._conn = conn
        self._projects = projects
        self._history = history
        self._clock = clock
        self._max = max_commits

    def sync(self, project: Project, revision: str | None) -> int:
        """Read commits up to ``revision`` (the scanned HEAD). Returns commits added."""
        if revision is None:
            return 0
        state = self._history.state(project.id)
        if state.head == revision:
            return 0
        try:
            with GitRepository(project.root_path) as git:
                incremental = state.head is not None and git.is_ancestor(state.head, revision)
                commits = git.commits(
                    revision, exclude=state.head if incremental else None, limit=self._max
                )
        except (GitError, InvalidInputError) as exc:
            log.warning("git history not read for %s: %s", project.name, exc)
            return 0
        with transaction(self._conn):
            if incremental:
                truncated = state.truncated or len(commits) >= self._max
            else:
                self._history.clear(project.id)
                truncated = len(commits) >= self._max
            self._history.add(project.id, commits)
            if self._history.trim(project.id, self._max):
                truncated = True
            self._history.save_state(project.id, revision, truncated, self._clock())
        return len(commits)

    def file_history(self, path: Path, limit: int = 10, co_limit: int = 10) -> FileHistory:
        """Recent commits that touched a file and the files most often changed with it."""
        if not (1 <= limit <= 100 and 0 <= co_limit <= 100):
            raise InvalidInputError("limit must be 1-100 and co_limit 0-100")
        target = path.expanduser().resolve()
        project = self._projects.find_project(target)
        relative = target.relative_to(project.root_path).as_posix()
        state = self._history.state(project.id)
        notes: list[str] = []
        if state.head is None:
            notes.append(
                "No git history stored: the project is not a git repository, has no "
                "commits, or has not been indexed since history support was added."
            )
        elif state.truncated:
            notes.append(f"Only the newest {self._max} commits were read.")
        total = self._history.count_for(project.id, relative)
        co_changed: list[CoChange] = []
        if co_limit:
            base = self._history.count_for_small(project.id, relative, MAX_COMMIT_FILES)
            for other, together in self._history.co_changed(
                project.id, relative, MAX_COMMIT_FILES, co_limit
            ):
                if together >= MIN_TOGETHER and base:
                    co_changed.append(CoChange(other, together, round(together / base, 3)))
            if base:
                notes.append(
                    f"Co-change counts commits of at most {MAX_COMMIT_FILES} files that "
                    f"touched both; {base} such commit(s) touched this file. A pattern in "
                    "history, not a dependency."
                )
        return FileHistory(
            path=relative,
            commits=total,
            recent=self._history.file_commits(project.id, relative, limit),
            co_changed=co_changed,
            state=state,
            notes=notes,
        )
