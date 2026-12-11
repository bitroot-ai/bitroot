from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from bitroot.core import Core
from bitroot.domain.errors import InvalidPathError
from bitroot.domain.models import FileChanges, IndexRunStatus, IndexState, SourceFile
from bitroot.scanner import ScanOptions, ScanResult
from bitroot.services.indexing import diff_files
from bitroot.storage.database import connect, latest_schema_version, schema_version

NO_GIT = ScanOptions(use_git=False)


def sf(path: str, digest: str = "h", language: str | None = "python") -> SourceFile:
    return SourceFile(path=path, language=language, size_bytes=1, mtime_ns=1, content_hash=digest)


def test_diff_files_classifies_every_case() -> None:
    stored = {"same.py": sf("same.py"), "edit.py": sf("edit.py"), "gone.py": sf("gone.py")}
    scanned = [sf("same.py"), sf("edit.py", "h2"), sf("new.py")]
    diff = diff_files(stored, scanned)
    assert [f.path for f in diff.added] == ["new.py"]
    assert [f.path for f in diff.modified] == ["edit.py"]
    assert diff.deleted == ["gone.py"]
    assert [f.path for f in diff.unchanged] == ["same.py"]
    assert diff.changes() == FileChanges(added=1, modified=1, deleted=1, unchanged=1)


def test_language_change_counts_as_modified() -> None:
    diff = diff_files({"a": sf("a", language=None)}, [sf("a", language="python")])
    assert len(diff.modified) == 1


def test_index_then_reindex_tracks_changes(core: Core, repo: Path) -> None:
    core.projects.init_project(repo)
    first = core.index.index_project(repo, NO_GIT)
    assert first.status is IndexRunStatus.SUCCEEDED
    assert first.source == "filesystem"
    assert first.changes == FileChanges(added=1)

    (repo / "src" / "main.py").write_text("print('changed')\n")
    (repo / "README.md").write_text("# hi\n")
    second = core.index.index_project(repo, NO_GIT)
    assert second.changes == FileChanges(added=1, modified=1)

    (repo / "README.md").unlink()
    third = core.index.index_project(repo, NO_GIT)
    assert third.changes == FileChanges(deleted=1, unchanged=1)


def test_status_reports_index_contents(core: Core, repo: Path) -> None:
    core.projects.init_project(repo)
    (repo / "docs.md").write_text("# docs\n")
    (repo / "LICENSE").write_text("MIT\n")
    before = core.index.get_status(repo)
    assert before.index_state is IndexState.NEVER_INDEXED
    assert before.last_run is None and before.file_count == 0

    run = core.index.index_project(repo, NO_GIT)
    status = core.index.get_status(repo)
    assert status.index_state is IndexState.INDEXED
    assert status.last_successful_run == run
    assert status.last_run == run
    assert status.file_count == 3
    assert status.languages == {"markdown": 1, "other": 1, "python": 1}


def test_touch_without_content_change_keeps_provenance(core: Core, repo: Path) -> None:
    core.projects.init_project(repo)
    first = core.index.index_project(repo, NO_GIT)
    target = repo / "src" / "main.py"
    target.write_text(target.read_text())  # new mtime, same bytes
    second = core.index.index_project(repo, NO_GIT)
    assert second.changes == FileChanges(unchanged=1)
    row = core._conn.execute(
        "SELECT first_seen_run_id, last_changed_run_id FROM files WHERE path = 'src/main.py'"
    ).fetchone()
    assert tuple(row) == (first.id, first.id)


def test_failed_scan_is_recorded_and_snapshot_untouched(core: Core, repo: Path) -> None:
    project = core.projects.init_project(repo).project
    core.index.index_project(repo, NO_GIT)

    def exploding_scanner(
        root: Path, options: ScanOptions | None, known: object = None
    ) -> ScanResult:
        raise OSError("disk read error")

    core.index._scanner = exploding_scanner
    with pytest.raises(OSError, match="disk read error"):
        core.index.index_project(repo)

    status = core.index.get_status(repo)
    assert status.last_run is not None
    assert status.last_run.status is IndexRunStatus.FAILED
    assert status.last_run.error == "OSError: disk read error"
    assert status.index_state is IndexState.INDEXED  # previous good index still stands
    assert status.file_count == 1
    assert status.last_successful_run is not None
    assert status.last_successful_run.project_id == project.id


def test_failure_mid_write_rolls_back_snapshot(core: Core, repo: Path) -> None:
    core.projects.init_project(repo)
    core.index.index_project(repo, NO_GIT)
    (repo / "extra.py").write_text("x = 1\n")

    def failing_delete(project_id: str, paths: object) -> None:
        raise RuntimeError("boom")

    core.index._files.delete = failing_delete  # type: ignore[method-assign]
    with pytest.raises(RuntimeError):
        core.index.index_project(repo, NO_GIT)
    assert core.index.get_status(repo).file_count == 1  # extra.py insert was rolled back


def test_unmounted_root_refuses_to_wipe_index(core: Core, repo: Path, tmp_path: Path) -> None:
    """A missing root (unmounted SSD, moved repo) must not be read as "all files deleted"."""
    core.projects.init_project(repo)
    core.index.index_project(repo, NO_GIT)
    moved = tmp_path / "moved-away"
    shutil.move(repo, moved)

    with pytest.raises(InvalidPathError, match="not accessible"):
        core.index.index_project(repo, NO_GIT)

    shutil.move(moved, repo)
    status = core.index.get_status(repo)
    assert status.file_count == 1
    assert status.last_run is not None and status.last_run.status is IndexRunStatus.SUCCEEDED


def test_projects_have_isolated_indexes(core: Core, tmp_path: Path) -> None:
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        (tmp_path / name / f"{name}.py").write_text("pass\n")
        core.projects.init_project(tmp_path / name)
    core.index.index_project(tmp_path / "one", NO_GIT)
    assert core.index.get_status(tmp_path / "one").file_count == 1
    assert core.index.get_status(tmp_path / "two").file_count == 0


def test_phase1_database_upgrades_in_place(tmp_path: Path, repo: Path) -> None:
    """A database created before indexing existed keeps its projects after upgrade."""
    import sqlite3

    from bitroot.storage import database

    db_path = tmp_path / "home" / "bitroot.db"
    db_path.parent.mkdir()
    raw = sqlite3.connect(db_path)
    raw.executescript(database.load_migrations()[0].sql)
    raw.execute(
        "INSERT INTO projects VALUES ('p1', 'old', ?, '2026-01-01T00:00:00+00:00',"
        " '2026-01-01T00:00:00+00:00')",
        (str(repo.resolve()),),
    )
    raw.execute("PRAGMA user_version = 1")
    raw.commit()
    raw.close()

    conn = connect(db_path)
    try:
        assert schema_version(conn) == latest_schema_version()
        assert conn.execute("SELECT name FROM projects").fetchone()[0] == "old"
    finally:
        conn.close()


def _age(root: Path) -> None:
    """Give every file an old timestamp, as if edited long before the scan."""
    import os

    old = 1_600_000_000_000_000_000
    for path in root.rglob("*"):
        if path.is_file():
            os.utime(path, ns=(old, old))


def _run_count(core: Core) -> int:
    row = core._conn.execute("SELECT COUNT(*) FROM index_runs").fetchone()
    return int(row[0])


def test_refresh_writes_nothing_when_nothing_changed(core: Core, repo: Path) -> None:
    core.projects.init_project(repo)
    _age(repo)
    first = core.index.refresh(repo, NO_GIT)  # never indexed: a full first index
    assert first is not None and first.changes.added == 1
    runs = _run_count(core)
    assert core.index.refresh(repo, NO_GIT) is None
    assert core.index.refresh(repo, NO_GIT) is None
    assert _run_count(core) == runs  # no run rows, no writes

    (repo / "src" / "new.py").write_text("def added():\n    pass\n")
    run = core.index.refresh(repo, NO_GIT)
    assert run is not None and run.changes.added == 1
    assert core.search.search(repo, "added").hits

    (repo / "src" / "new.py").unlink()
    run = core.index.refresh(repo, NO_GIT)
    assert run is not None and run.changes.deleted == 1


def test_refresh_settles_after_a_racy_edit(core: Core, repo: Path) -> None:
    core.projects.init_project(repo)
    core.index.index_project(repo, NO_GIT)  # files just written: recorded as untrusted
    runs = _run_count(core)
    _age(repo)
    # Re-read once; the content is the same, so only the now-trusted times are saved
    # and no run is recorded.
    assert core.index.refresh(repo, NO_GIT) is None
    assert _run_count(core) == runs
    stored = core.index._files.snapshot(core.projects.find_project(repo).id)
    assert all(f.mtime_ns != 0 for f in stored.values())


def test_full_index_rereads_everything(core: Core, repo: Path) -> None:
    core.projects.init_project(repo)
    _age(repo)
    core.index.index_project(repo, NO_GIT)
    main = repo / "src" / "main.py"
    main.write_text(main.read_text().replace("hi", "yo"))  # same size
    _age(repo)  # and the same timestamp: invisible to the fast path
    assert core.index.refresh(repo, NO_GIT) is None
    assert core.index.index_project(repo, NO_GIT, full=True).changes.modified == 1
