"""Persistence for git commits and the paths they touched."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import datetime

from bitroot.domain.git_history import CommitRef, GitCommit, HistoryState


class GitHistoryRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def state(self, project_id: str) -> HistoryState:
        row = self._conn.execute(
            "SELECT head, truncated, synced_at FROM git_history_state WHERE project_id = ?",
            (project_id,),
        ).fetchone()
        count = self._conn.execute(
            "SELECT COUNT(*) FROM git_commits WHERE project_id = ?", (project_id,)
        ).fetchone()[0]
        if row is None:
            return HistoryState(head=None, commits=count, truncated=False, synced_at=None)
        return HistoryState(
            head=row["head"],
            commits=count,
            truncated=bool(row["truncated"]),
            synced_at=datetime.fromisoformat(row["synced_at"]),
        )

    def save_state(self, project_id: str, head: str | None, truncated: bool, at: datetime) -> None:
        self._conn.execute(
            "INSERT INTO git_history_state (project_id, head, truncated, synced_at) "
            "VALUES (?, ?, ?, ?) ON CONFLICT (project_id) DO UPDATE SET "
            "head = excluded.head, truncated = excluded.truncated, synced_at = excluded.synced_at",
            (project_id, head, int(truncated), at.isoformat()),
        )

    def clear(self, project_id: str) -> None:
        self._conn.execute("DELETE FROM git_commits WHERE project_id = ?", (project_id,))

    def add(self, project_id: str, commits: Sequence[GitCommit]) -> None:
        """Add commits given newest first (git log order), above those stored."""
        top = self._conn.execute(
            "SELECT COALESCE(MAX(seq), 0) FROM git_commits WHERE project_id = ?", (project_id,)
        ).fetchone()[0]
        self._conn.executemany(
            "INSERT OR IGNORE INTO git_commits "
            "(project_id, sha, committed_at, subject, file_count, seq) VALUES (?, ?, ?, ?, ?, ?)",
            (
                (project_id, c.sha, c.committed_at.isoformat(), c.subject, len(c.files),
                 top + len(commits) - i)
                for i, c in enumerate(commits)
            ),
        )  # fmt: skip
        self._conn.executemany(
            "INSERT OR IGNORE INTO git_commit_files (project_id, sha, path) VALUES (?, ?, ?)",
            ((project_id, c.sha, path) for c in commits for path in c.files),
        )

    def trim(self, project_id: str, keep: int) -> int:
        """Drop all but the newest ``keep`` commits; returns how many were dropped."""
        cur = self._conn.execute(
            "DELETE FROM git_commits WHERE project_id = ? AND sha NOT IN "
            "(SELECT sha FROM git_commits WHERE project_id = ? "
            " ORDER BY seq DESC LIMIT ?)",
            (project_id, project_id, keep),
        )
        return cur.rowcount

    def recent_with_files(
        self, project_id: str, limit: int, max_files: int
    ) -> list[tuple[CommitRef, list[str]]]:
        """The newest ``limit`` commits that touched 1 to ``max_files`` files, with paths."""
        rows = self._conn.execute(
            "SELECT sha, committed_at, subject, file_count FROM git_commits "
            "WHERE project_id = ? AND file_count BETWEEN 1 AND ? ORDER BY seq DESC LIMIT ?",
            (project_id, max_files, limit),
        ).fetchall()
        out = []
        for r in rows:
            paths = [
                f[0]
                for f in self._conn.execute(
                    "SELECT path FROM git_commit_files WHERE project_id = ? AND sha = ? "
                    "ORDER BY path",
                    (project_id, r["sha"]),
                )
            ]
            ref = CommitRef(
                r["sha"], datetime.fromisoformat(r["committed_at"]), r["subject"], r["file_count"]
            )
            out.append((ref, paths))
        return out

    def file_commits(
        self, project_id: str, path: str, limit: int, max_files: int | None = None
    ) -> list[CommitRef]:
        """Newest first. ``max_files`` leaves out bulk commits (formatting, headers)."""
        rows = self._conn.execute(
            "SELECT c.sha, c.committed_at, c.subject, c.file_count FROM git_commit_files f "
            "JOIN git_commits c ON c.project_id = f.project_id AND c.sha = f.sha "
            "WHERE f.project_id = ? AND f.path = ? AND c.file_count <= ? "
            "ORDER BY c.seq DESC LIMIT ?",
            (project_id, path, max_files if max_files is not None else 2**62, limit),
        )
        return [
            CommitRef(r["sha"], datetime.fromisoformat(r["committed_at"]), r["subject"],
                      r["file_count"])
            for r in rows
        ]  # fmt: skip

    def activity(
        self, project_id: str, window: int, max_files: int, before: str | None = None
    ) -> dict[str, int]:
        """Per path: how many of the newest ``window`` non-bulk commits touched it.
        ``before`` limits that to commits older than the given commit (evaluation: what
        was known just before a change)."""
        ceiling = 2**62
        if before is not None:
            row = self._conn.execute(
                "SELECT seq FROM git_commits WHERE project_id = ? AND sha = ?",
                (project_id, before),
            ).fetchone()
            if row is None:
                return {}
            ceiling = row["seq"]
        # CROSS JOIN fixes the loop order: the few recent commits outside, their files
        # looked up by primary key. Left to itself SQLite scanned every commit-file row
        # of the project against the window (2 s per search on Plane; now ~2 ms).
        rows = self._conn.execute(
            "SELECT f.path, COUNT(*) AS n FROM ("
            " SELECT sha FROM git_commits WHERE project_id = ? AND file_count <= ? AND seq < ?"
            " ORDER BY seq DESC LIMIT ?) c "
            "CROSS JOIN git_commit_files f ON f.project_id = ? AND f.sha = c.sha "
            "GROUP BY f.path",
            (project_id, max_files, ceiling, window, project_id),
        )
        return {r["path"]: r["n"] for r in rows}

    def count_for(self, project_id: str, path: str) -> int:
        return int(
            self._conn.execute(
                "SELECT COUNT(*) FROM git_commit_files WHERE project_id = ? AND path = ?",
                (project_id, path),
            ).fetchone()[0]
        )

    def co_changed(
        self, project_id: str, path: str, max_files: int, limit: int
    ) -> list[tuple[str, int]]:
        """Paths changed in the same commits as ``path`` with how many commits, most
        first. Commits touching more than ``max_files`` paths (bulk edits, renames,
        formatting) are ignored: they say little about which files belong together."""
        rows = self._conn.execute(
            # CROSS JOIN keeps the file's own commits as the outer loop (see activity).
            "SELECT o.path, COUNT(*) AS together FROM git_commit_files t "
            "CROSS JOIN git_commits c ON c.project_id = t.project_id AND c.sha = t.sha "
            "CROSS JOIN git_commit_files o ON o.project_id = t.project_id AND o.sha = t.sha "
            "WHERE t.project_id = ? AND t.path = ? AND o.path != t.path "
            "AND c.file_count <= ? "
            "GROUP BY o.path ORDER BY together DESC, o.path LIMIT ?",
            (project_id, path, max_files, limit),
        )
        return [(r["path"], r["together"]) for r in rows]

    def count_for_small(self, project_id: str, path: str, max_files: int) -> int:
        return int(
            self._conn.execute(
                "SELECT COUNT(*) FROM git_commit_files f JOIN git_commits c "
                "ON c.project_id = f.project_id AND c.sha = f.sha "
                "WHERE f.project_id = ? AND f.path = ? AND c.file_count <= ?",
                (project_id, path, max_files),
            ).fetchone()[0]
        )
