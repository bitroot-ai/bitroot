"""Git history as a source of engineering knowledge (ADR 0019).

Commits are facts read from the repository: id, time, subject and the paths they
touched. Author names and emails are not stored. Co-change ("these files are usually
changed together") is a statistic over those facts, not a dependency: it is reported
with its counts so a reader can judge it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True, slots=True)
class GitCommit:
    sha: str
    committed_at: datetime
    subject: str
    files: list[str] = field(default_factory=list)  # project-relative paths


@dataclass(frozen=True, slots=True)
class CommitRef:
    sha: str
    committed_at: datetime
    subject: str
    files_changed: int  # paths the commit touched inside the project


@dataclass(frozen=True, slots=True)
class CoChange:
    """Another file changed in the same commits as the target."""

    path: str
    together: int  # commits that touched both
    share: float  # together / commits that touched the target (0..1)


@dataclass(frozen=True, slots=True)
class HistoryState:
    head: str | None  # last commit ingested from (None: not a git repository / no commits)
    commits: int  # commits stored
    truncated: bool  # older history beyond the ingestion limit was not read
    synced_at: datetime | None


@dataclass(frozen=True, slots=True)
class FileHistory:
    path: str
    commits: int  # commits in the stored history that touched the file
    recent: list[CommitRef]
    co_changed: list[CoChange]
    state: HistoryState
    notes: list[str] = field(default_factory=list)
