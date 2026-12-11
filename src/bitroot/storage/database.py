"""SQLite connection management and schema migrations.

Migrations are plain SQL files shipped inside the package. The schema version is
stored in SQLite's ``user_version`` header, and each migration runs in its own
transaction together with the version bump, so a failed migration leaves the
database exactly as it was. Before an existing database is upgraded, a copy is kept in
``backups/`` beside it (the last ``KEEP_BACKUPS``), so a faulty migration can never cost
the only copy of hand-recorded memories (TECHNICAL_DEBT R3).
"""

from __future__ import annotations

import re
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from bitroot.domain.errors import SchemaVersionError, StorageError

LOCK_WAIT_S = 30.0  # how long a write waits for another connection's write

_MIGRATION_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")
KEEP_BACKUPS = 3


@dataclass(frozen=True, slots=True)
class Migration:
    version: int
    name: str
    sql: str


def load_migrations() -> list[Migration]:
    package = resources.files("bitroot.storage.migrations")
    migrations: list[Migration] = []
    for entry in package.iterdir():
        match = _MIGRATION_NAME.match(entry.name)
        if match:
            migrations.append(Migration(int(match.group(1)), entry.name, entry.read_text("utf-8")))
    migrations.sort(key=lambda m: m.version)
    expected = list(range(1, len(migrations) + 1))
    if [m.version for m in migrations] != expected:
        found = [m.name for m in migrations]
        raise StorageError(f"Migrations must be numbered contiguously from 0001; found {found}")
    return migrations


def latest_schema_version() -> int:
    return len(load_migrations())


def storage_problem(path: Path, exc: sqlite3.DatabaseError) -> str | None:
    """A recovery message when SQLite reports a damaged or unwritable database file;
    None for other errors (busy, locked, bugs)."""
    text = str(exc).lower()
    if "malformed" in text or "not a database" in text:
        return (
            f"The BitRoot database at {path} is damaged ({exc}). Move it aside "
            f"(for example: mv '{path}' '{path}.damaged'), then run `bitroot setup` in "
            "each project to rebuild the index and re-import written rules. Memories "
            "recorded only in BitRoot are in the damaged file."
        )
    if "readonly" in text or "read-only" in text:
        return (
            f"BitRoot cannot write to its data folder {path.parent} ({exc}). Make it "
            "writable for your user, or set BITROOT_HOME to a folder that is."
        )
    return None


def connect(path: Path) -> sqlite3.Connection:
    """Open (creating if necessary) a BitRoot database and bring its schema up to date."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, autocommit=True)
    except (OSError, sqlite3.Error) as exc:
        raise StorageError(f"Cannot open database at {path}: {exc}") from exc
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        # Two connections may write (the API worker and the background indexer); a writer
        # waits for the other rather than failing.
        set_lock_wait(conn, LOCK_WAIT_S)
        _enable_wal(conn)
        migrate(conn)
    except Exception:
        conn.close()
        raise
    return conn


def _enable_wal(conn: sqlite3.Connection, timeout: float = 30.0) -> None:
    """Switch to WAL. Changing the journal mode ignores busy_timeout, so when another
    connection is opening the same new database at the same moment, retry briefly.
    The mode is stored in the file, so later opens find it already set."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            return
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc) or time.monotonic() >= deadline:
                raise
            time.sleep(0.01)


def set_lock_wait(conn: sqlite3.Connection, seconds: float) -> None:
    conn.execute(f"PRAGMA busy_timeout = {max(0, int(seconds * 1000))}")


def is_lock_error(exc: BaseException) -> bool:
    """Another connection held the write lock for longer than this one would wait."""
    text = str(exc).lower()
    return isinstance(exc, sqlite3.OperationalError) and ("locked" in text or "busy" in text)


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[None]:
    """Run a block atomically. ``IMMEDIATE`` takes the write lock up front so
    read-then-write sequences inside the block cannot interleave with another writer."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def schema_version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def migrate(conn: sqlite3.Connection) -> int:
    """Apply pending migrations. Returns the resulting schema version."""
    migrations = load_migrations()
    current = schema_version(conn)
    latest = len(migrations)
    if current > latest:
        raise SchemaVersionError(
            f"Database schema version {current} is newer than this BitRoot supports "
            f"({latest}). Upgrade BitRoot instead of downgrading the database."
        )
    if 0 < current < latest:
        backup_before_upgrade(conn, current)
    for migration in migrations[current:]:
        try:
            conn.execute("BEGIN IMMEDIATE")
            # Another connection may have applied it while we waited for the lock.
            if schema_version(conn) >= migration.version:
                conn.execute("COMMIT")
                continue
            conn.executescript(migration.sql)
            conn.execute(f"PRAGMA user_version = {migration.version}")
            conn.execute("COMMIT")
        except sqlite3.Error as exc:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise StorageError(f"Migration {migration.name} failed: {exc}") from exc
    return schema_version(conn)


def backup_before_upgrade(conn: sqlite3.Connection, version: int) -> Path | None:
    """Copy the database to ``backups/bitroot-v<version>-<time>.db`` beside it.

    Refuses (raises) rather than upgrading without a copy. In-memory databases have
    nothing to keep."""
    row = conn.execute("PRAGMA database_list").fetchone()
    if row is None or not row[2]:
        return None
    source = Path(row[2])
    folder = source.parent / "backups"
    stamp = time.strftime("%Y%m%dT%H%M%S")
    # Unique per process: two processes may open and upgrade the database at once.
    target = folder / f"{source.stem}-v{version}-{stamp}-{uuid.uuid4().hex[:8]}.db"
    try:
        folder.mkdir(exist_ok=True)
        conn.execute("VACUUM INTO ?", (str(target),))
    except (OSError, sqlite3.Error) as exc:
        raise StorageError(
            f"Not upgrading {source}: could not back it up to {folder} first ({exc}). "
            "Free some space or check permissions, then try again."
        ) from exc
    copies = sorted(folder.glob(f"{source.stem}-v*.db"), key=lambda p: p.stat().st_mtime)
    for old in copies[:-KEEP_BACKUPS]:
        with suppress(OSError):
            old.unlink()
    return target
