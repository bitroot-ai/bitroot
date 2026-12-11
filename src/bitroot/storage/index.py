"""Persistence for index runs and the per-project file snapshot."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from datetime import datetime

from bitroot.domain.models import FileChanges, IndexRun, IndexRunStatus, ParseStats, SourceFile

_RUN_COLUMNS = (
    "id, project_id, status, started_at, finished_at, scanner_version, source, "
    "files_added, files_modified, files_deleted, files_unchanged, "
    "files_parsed, files_partial, files_parse_failed, skipped_json, error, revision, owner_pid"
)


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _row_to_run(row: sqlite3.Row) -> IndexRun:
    changes = None
    if row["files_added"] is not None:
        changes = FileChanges(
            added=row["files_added"],
            modified=row["files_modified"],
            deleted=row["files_deleted"],
            unchanged=row["files_unchanged"],
        )
    parsing = None
    if row["files_parsed"] is not None:
        parsing = ParseStats(
            parsed=row["files_parsed"],
            partial=row["files_partial"],
            failed=row["files_parse_failed"],
        )
    return IndexRun(
        id=row["id"],
        project_id=row["project_id"],
        status=IndexRunStatus(row["status"]),
        started_at=datetime.fromisoformat(row["started_at"]),
        finished_at=_dt(row["finished_at"]),
        scanner_version=row["scanner_version"],
        source=row["source"],
        changes=changes,
        parsing=parsing,
        skipped=json.loads(row["skipped_json"]),
        error=row["error"],
        revision=row["revision"],
        owner_pid=row["owner_pid"],
    )


class IndexRunRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def save(self, run: IndexRun) -> None:
        """Insert or fully replace a run row."""
        c = run.changes
        p = run.parsing
        self._conn.execute(
            f"INSERT OR REPLACE INTO index_runs ({_RUN_COLUMNS}) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                run.id,
                run.project_id,
                run.status.value,
                run.started_at.isoformat(),
                run.finished_at.isoformat() if run.finished_at else None,
                run.scanner_version,
                run.source,
                c.added if c else None,
                c.modified if c else None,
                c.deleted if c else None,
                c.unchanged if c else None,
                p.parsed if p else None,
                p.partial if p else None,
                p.failed if p else None,
                json.dumps(run.skipped, sort_keys=True),
                run.error,
                run.revision,
                run.owner_pid,
            ),
        )

    def running(self, project_id: str) -> list[IndexRun]:
        rows = self._conn.execute(
            f"SELECT {_RUN_COLUMNS} FROM index_runs WHERE project_id = ? AND status = 'running'",
            (project_id,),
        )
        return [_row_to_run(r) for r in rows]

    def latest(self, project_id: str, status: IndexRunStatus | None = None) -> IndexRun | None:
        sql = f"SELECT {_RUN_COLUMNS} FROM index_runs WHERE project_id = ?"
        params: list[str] = [project_id]
        if status is not None:
            sql += " AND status = ?"
            params.append(status.value)
        sql += " ORDER BY started_at DESC, rowid DESC LIMIT 1"
        row = self._conn.execute(sql, params).fetchone()
        return _row_to_run(row) if row else None


class FileRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def snapshot(self, project_id: str) -> dict[str, SourceFile]:
        rows = self._conn.execute(
            "SELECT path, language, size_bytes, mtime_ns, content_hash "
            "FROM files WHERE project_id = ?",
            (project_id,),
        )
        return {
            r["path"]: SourceFile(
                path=r["path"],
                language=r["language"],
                size_bytes=r["size_bytes"],
                mtime_ns=r["mtime_ns"],
                content_hash=r["content_hash"],
            )
            for r in rows
        }

    def upsert(self, project_id: str, run_id: str, files: Iterable[SourceFile]) -> None:
        """Insert new files and refresh existing ones.

        ``last_changed_run_id`` only moves when content or language changed, so a
        touched-but-identical file (e.g. after ``git checkout``) keeps its provenance.
        """
        self._conn.executemany(
            """
            INSERT INTO files (project_id, path, language, size_bytes, mtime_ns, content_hash,
                               first_seen_run_id, last_changed_run_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (project_id, path) DO UPDATE SET
                last_changed_run_id = CASE
                    WHEN files.content_hash != excluded.content_hash
                      OR files.language IS NOT excluded.language
                    THEN excluded.last_changed_run_id
                    ELSE files.last_changed_run_id
                END,
                language = excluded.language,
                size_bytes = excluded.size_bytes,
                mtime_ns = excluded.mtime_ns,
                content_hash = excluded.content_hash
            """,
            (
                (project_id, f.path, f.language, f.size_bytes, f.mtime_ns, f.content_hash,
                 run_id, run_id)
                for f in files
            ),
        )  # fmt: skip

    def touch(self, project_id: str, files: Iterable[SourceFile]) -> None:
        """Record new size and timestamp for files whose content is unchanged. A row
        whose stored hash differs (changed meanwhile) is left for a real index run."""
        self._conn.executemany(
            """
            UPDATE files SET size_bytes = ?, mtime_ns = ?
            WHERE project_id = ? AND path = ? AND content_hash = ? AND language IS ?
            """,
            (
                (f.size_bytes, f.mtime_ns, project_id, f.path, f.content_hash, f.language)
                for f in files
            ),
        )

    def delete(self, project_id: str, paths: Iterable[str]) -> None:
        self._conn.executemany(
            "DELETE FROM files WHERE project_id = ? AND path = ?",
            ((project_id, p) for p in paths),
        )

    def count(self, project_id: str) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) FROM files WHERE project_id = ?", (project_id,)
        ).fetchone()
        return int(row[0])

    def language_counts(self, project_id: str) -> dict[str, int]:
        """Files per language, most common first; unrecognised files under "other"."""
        rows = self._conn.execute(
            "SELECT COALESCE(language, 'other') AS lang, COUNT(*) AS n FROM files "
            "WHERE project_id = ? GROUP BY lang ORDER BY n DESC, lang",
            (project_id,),
        )
        return {r["lang"]: int(r["n"]) for r in rows}
