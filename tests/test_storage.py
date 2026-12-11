from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from bitroot.config import Settings
from bitroot.domain.errors import SchemaVersionError
from bitroot.storage.database import connect, latest_schema_version, load_migrations, schema_version


def test_migrations_are_contiguous_and_nonempty() -> None:
    migrations = load_migrations()
    assert [m.version for m in migrations] == list(range(1, len(migrations) + 1))
    assert all(m.sql.strip() for m in migrations)


def test_connect_creates_database_and_applies_schema(tmp_path: Path) -> None:
    db_path = tmp_path / "nested" / "dir" / "bitroot.db"
    conn = connect(db_path)
    try:
        assert db_path.exists()
        assert schema_version(conn) == latest_schema_version()
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "projects" in tables
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        conn.close()


def test_reconnect_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "bitroot.db"
    connect(db_path).close()
    conn = connect(db_path)
    try:
        assert schema_version(conn) == latest_schema_version()
    finally:
        conn.close()


def test_newer_schema_is_refused_not_downgraded(tmp_path: Path) -> None:
    db_path = tmp_path / "bitroot.db"
    raw = sqlite3.connect(db_path)
    raw.execute(f"PRAGMA user_version = {latest_schema_version() + 1}")
    raw.close()
    with pytest.raises(SchemaVersionError):
        connect(db_path)


def test_settings_from_env_override(tmp_path: Path) -> None:
    settings = Settings.from_env({"BITROOT_HOME": str(tmp_path / "home")})
    assert settings.home == (tmp_path / "home").resolve()
    assert settings.database_path == settings.home / "bitroot.db"


def test_settings_default_home() -> None:
    assert Settings.from_env({}).home == (Path.home() / ".bitroot").resolve()


def test_failed_migration_rolls_back_completely(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bitroot.domain.errors import StorageError
    from bitroot.storage import database

    good = database.load_migrations()
    broken = database.Migration(
        version=len(good) + 1,
        name="9999_broken.sql",
        sql="CREATE TABLE half_done (id TEXT) STRICT; THIS IS NOT SQL;",
    )
    db_path = tmp_path / "bitroot.db"
    connect(db_path).close()

    monkeypatch.setattr(database, "load_migrations", lambda: [*good, broken])
    with pytest.raises(StorageError, match="9999_broken"):
        connect(db_path)

    raw = sqlite3.connect(db_path)
    try:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == len(good)
        tables = {r[0] for r in raw.execute("SELECT name FROM sqlite_master")}
        assert "half_done" not in tables
    finally:
        raw.close()


def test_concurrent_first_opens_migrate_once(tmp_path: Path) -> None:
    """Two connections opening a new database at once (API worker and background
    indexer) must not both apply the same migration."""
    import threading

    for attempt in range(10):
        path = tmp_path / f"race-{attempt}.db"
        errors: list[BaseException] = []
        barrier = threading.Barrier(3)

        def open_db(
            target: Path = path,
            gate: threading.Barrier = barrier,
            errors: list[BaseException] = errors,
        ) -> None:
            gate.wait()
            try:
                connect(target).close()
            except BaseException as exc:  # collected and asserted below
                errors.append(exc)

        threads = [threading.Thread(target=open_db) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert errors == []
        conn = connect(path)
        assert schema_version(conn) == latest_schema_version()
        conn.close()


def test_file_words_migration_resets_search_documents(tmp_path: Path) -> None:
    """Upgrading a database from before file words: search documents are dropped and
    every project is marked for a rebuild."""
    import sqlite3

    from bitroot.storage.database import load_migrations

    path = tmp_path / "old.db"
    old = sqlite3.connect(path, autocommit=True)
    for migration in load_migrations()[:6]:
        old.executescript(migration.sql)
        old.execute(f"PRAGMA user_version = {migration.version}")
    old.execute(
        "INSERT INTO projects (id, name, root_path, created_at, updated_at, search_version) "
        "VALUES ('p', 'p', '/x', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00', 1)"
    )
    old.close()
    conn = connect(path)
    assert schema_version(conn) == latest_schema_version()
    assert conn.execute("SELECT search_version FROM projects").fetchone()[0] is None
    columns = [r[1] for r in conn.execute("PRAGMA table_info(search_index)")]
    assert columns == ["name", "context", "body", "words"]
    conn.close()


def test_hook_migration_keeps_briefing_history(tmp_path: Path) -> None:
    """Upgrading to 'hook' as an interface rebuilds context_queries without losing rows."""
    import sqlite3

    from bitroot.storage.database import load_migrations

    path = tmp_path / "old.db"
    old = sqlite3.connect(path, autocommit=True)
    for migration in load_migrations()[:11]:
        old.executescript(migration.sql)
        old.execute(f"PRAGMA user_version = {migration.version}")
    old.execute(
        "INSERT INTO projects (id, name, root_path, created_at, updated_at) "
        "VALUES ('p', 'p', '/x', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
    )
    old.execute(
        "INSERT INTO context_queries (id, project_id, interface, task, created_at, duration_ms, "
        "items_json, rating) VALUES ('q', 'p', 'mcp', 'task', '2026-01-01', 5, '[]', 'useful')"
    )
    old.close()
    conn = connect(path)
    rows = conn.execute("SELECT interface, rating FROM context_queries").fetchall()
    assert [tuple(r) for r in rows] == [("mcp", "useful")]
    conn.execute(
        "INSERT INTO context_queries (id, project_id, interface, task, created_at, duration_ms, "
        "items_json) VALUES ('h', 'p', 'hook', 'task', '2026-01-01', 5, '[]')"
    )
    conn.close()


def _old_database(path: Path, version: int) -> None:
    old = sqlite3.connect(path, autocommit=True)
    for migration in load_migrations()[:version]:
        old.executescript(migration.sql)
        old.execute(f"PRAGMA user_version = {migration.version}")
    old.execute(
        "INSERT INTO projects (id, name, root_path, created_at, updated_at) "
        "VALUES ('p', 'kept', '/x', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
    )
    old.close()


def test_upgrades_keep_a_backup_of_the_old_database(tmp_path: Path) -> None:
    path = tmp_path / "bitroot.db"
    _old_database(path, 11)
    connect(path).close()
    (backup,) = (tmp_path / "backups").glob("bitroot-v11-*.db")
    copy = sqlite3.connect(backup)
    assert schema_version(copy) == 11
    assert copy.execute("SELECT name FROM projects").fetchone()[0] == "kept"
    copy.close()
    connect(path).close()  # already current: no new backup
    assert len(list((tmp_path / "backups").glob("*.db"))) == 1
    assert not (tmp_path / "new" / "backups").exists()
    connect(tmp_path / "new" / "bitroot.db").close()  # a new database has nothing to keep
    assert not (tmp_path / "new" / "backups").exists()


def test_only_the_last_backups_are_kept(tmp_path: Path) -> None:
    from bitroot.storage import database

    path = tmp_path / "bitroot.db"
    folder = tmp_path / "backups"
    folder.mkdir()
    for n in range(4):
        (folder / f"bitroot-v1-2026010{n}T000000.db").write_bytes(b"")
    _old_database(path, 11)
    connect(path).close()
    left = sorted(p.name for p in folder.glob("*.db"))
    assert len(left) == database.KEEP_BACKUPS
    assert any(name.startswith("bitroot-v11-") for name in left)


def test_no_upgrade_without_a_backup(tmp_path: Path) -> None:
    from bitroot.domain.errors import StorageError

    path = tmp_path / "bitroot.db"
    _old_database(path, 11)
    (tmp_path / "backups").write_text("a file where the folder should be")
    with pytest.raises(StorageError, match="could not back it up"):
        connect(path)
    assert schema_version(sqlite3.connect(path)) == 11  # left as it was
