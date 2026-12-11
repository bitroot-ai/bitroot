"""Error hierarchy shared by every interface (CLI, HTTP API, MCP).

Each error carries a stable machine-readable ``code``. Interfaces map codes to
their own conventions (exit codes, HTTP statuses, MCP error payloads) so the
Core never needs to know which interface called it.
"""

from __future__ import annotations


class BitrootError(Exception):
    """Base class for all expected, user-facing BitRoot errors."""

    code: str = "bitroot_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidPathError(BitrootError):
    code = "invalid_path"


class ProjectNotFoundError(BitrootError):
    code = "project_not_found"


class FileNotIndexedError(BitrootError):
    code = "file_not_indexed"


class InvalidInputError(BitrootError):
    code = "invalid_input"


class MemoryNotFoundError(BitrootError):
    code = "memory_not_found"


class QueryNotFoundError(BitrootError):
    code = "query_not_found"


class InvalidStateError(BitrootError):
    """The operation is not allowed in the object's current state."""

    code = "invalid_state"


class ProjectConflictError(BitrootError):
    """A requested project overlaps (nests inside or contains) an existing one."""

    code = "project_conflict"


class StorageError(BitrootError):
    code = "storage_error"


class SchemaVersionError(StorageError):
    """The database was written by a newer BitRoot than the one running."""

    code = "schema_version_unsupported"


class GitError(BitrootError):
    """Git is unavailable, the project is not in a work tree, or a git command failed."""

    code = "git_error"
