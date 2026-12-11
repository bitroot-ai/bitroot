"""Continuous intelligence: keep project indexes current without blocking readers.

``BackgroundIndexer`` owns one thread and its own Core (its own SQLite connection).
It runs explicit index requests, and, when watching, checks every registered project
every ``interval`` seconds with ``IndexService.refresh``, which reads only files whose
size or timestamp changed and writes nothing when nothing changed. SQLite's WAL mode
lets other connections keep reading while it writes.

Change detection is polling, not OS file events: it needs no extra dependency, works
the same on every platform and drive (including network and exFAT volumes), and is
cheap (a no-change check of a 4,625-file repository measured ~90 ms). The interval
backs off when checks are slow, so polling never takes more than ~10% of a core.
"""

from __future__ import annotations

import dataclasses
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from bitroot.core import Core
from bitroot.domain.errors import BitrootError
from bitroot.domain.models import IndexRun, utc_now

MAX_SHARE_OF_TIME = 0.1  # polling may use at most this fraction of the indexer's time


class Activity(StrEnum):
    IDLE = "idle"
    QUEUED = "queued"
    INDEXING = "indexing"


@dataclass(frozen=True, slots=True)
class ProjectActivity:
    project_id: str
    state: Activity = Activity.IDLE
    last_checked_at: datetime | None = None  # last time the index was compared with disk
    last_run: IndexRun | None = None  # last run this indexer recorded
    last_error: str | None = None  # last failure, cleared by the next success


Listener = Callable[[ProjectActivity], None]


class BackgroundIndexer:
    def __init__(
        self,
        open_core: Callable[[], Core],
        watch: bool = False,
        interval: float = 2.0,
        projects: set[str] | None = None,  # only these project ids (default: all)
        listener: Listener | None = None,  # called on the indexer thread after each run
    ) -> None:
        if interval <= 0:
            raise ValueError("interval must be positive")
        self.watching = watch
        self.interval = interval
        self._open_core = open_core
        self._only = projects
        self._listener = listener
        self._cond = threading.Condition()
        self._queue: list[str] = []
        self._state: dict[str, ProjectActivity] = {}
        self._stopping = False
        self._thread: threading.Thread | None = None
        self._next_poll = 0.0

    # -- control ---------------------------------------------------------------------

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="bitroot-indexer", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 30.0) -> None:
        with self._cond:
            self._stopping = True
            self._cond.notify_all()
        if self._thread is not None:
            self._thread.join(timeout)

    def request(self, project_id: str) -> ProjectActivity:
        """Queue an index of the project (no-op if already queued)."""
        with self._cond:
            current = self._state.get(project_id, ProjectActivity(project_id))
            if project_id not in self._queue:
                self._queue.append(project_id)
                if current.state is Activity.IDLE:
                    current = dataclasses.replace(current, state=Activity.QUEUED)
                    self._state[project_id] = current
            self._cond.notify_all()
            return current

    def wait(self, project_id: str, timeout: float | None = None) -> ProjectActivity:
        """Block until the project has no queued or running index."""
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._cond:
            while project_id in self._queue or self._busy(project_id):
                remaining = None if deadline is None else deadline - time.monotonic()
                if remaining is not None and remaining <= 0:
                    break
                self._cond.wait(remaining)
            return self._state.get(project_id, ProjectActivity(project_id))

    def activity(self) -> dict[str, ProjectActivity]:
        with self._cond:
            return dict(self._state)

    # -- the indexer thread -------------------------------------------------------------

    def _busy(self, project_id: str) -> bool:
        current = self._state.get(project_id)
        return current is not None and current.state is not Activity.IDLE

    def _run(self) -> None:
        core = self._open_core()
        try:
            while True:
                with self._cond:
                    while not self._stopping and not self._queue and not self._poll_due():
                        delay = (
                            max(0.0, self._next_poll - time.monotonic()) if self.watching else None
                        )
                        self._cond.wait(delay)
                    if self._stopping:
                        return
                    job = self._queue.pop(0) if self._queue else None
                if job is not None:
                    self._index(core, job, explicit=True)
                else:
                    self._poll(core)
        finally:
            core.close()

    def _poll_due(self) -> bool:
        return self.watching and time.monotonic() >= self._next_poll

    def _poll(self, core: Core) -> None:
        started = time.monotonic()
        try:
            projects = [p.id for p in core.projects.list_projects()]
        except BitrootError:
            projects = []
        for project_id in projects:
            if self._only is not None and project_id not in self._only:
                continue
            with self._cond:
                if self._stopping or self._queue:
                    break  # explicit requests and shutdown go first
            self._index(core, project_id, explicit=False)
        elapsed = time.monotonic() - started
        self._next_poll = time.monotonic() + max(self.interval, elapsed / MAX_SHARE_OF_TIME)

    def _index(self, core: Core, project_id: str, explicit: bool) -> None:
        with self._cond:
            previous = self._state.get(project_id, ProjectActivity(project_id))
            self._state[project_id] = dataclasses.replace(previous, state=Activity.INDEXING)
            self._cond.notify_all()
        run: IndexRun | None = None
        error: str | None = None
        try:
            root = core.projects.get_project(project_id).root_path
            run = core.index.index_project(root) if explicit else core.index.refresh(root)
        except BitrootError as exc:
            error = f"{exc.code}: {exc.message}"
        except Exception as exc:  # keep the indexer alive; the error is reported
            error = f"{type(exc).__name__}: {exc}"
        with self._cond:
            updated = dataclasses.replace(
                previous,
                state=Activity.QUEUED if project_id in self._queue else Activity.IDLE,
                last_checked_at=utc_now(),
                last_run=run or previous.last_run,
                last_error=error,
            )
            self._state[project_id] = updated
            self._cond.notify_all()
        new_error = error is not None and error != previous.last_error  # report once
        if self._listener is not None and (run is not None or new_error):
            self._listener(updated)
