"""Core domain models.

Models are immutable dataclasses so they can be passed safely across layers and
serialized identically by every interface. Timestamps are always timezone-aware
UTC; paths are always absolute and resolved.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    """Opaque, globally unique identifier (safe to sync across machines later)."""
    return uuid.uuid4().hex


def path_within(root: Path, path: Path) -> bool:
    """True if ``path`` is ``root`` or inside it. Both must be absolute and resolved."""
    return path == root or root in path.parents


@dataclass(frozen=True, slots=True)
class Project:
    """A software repository registered with BitRoot."""

    id: str
    name: str
    root_path: Path
    created_at: datetime
    updated_at: datetime

    def contains(self, path: Path) -> bool:
        """True if ``path`` (absolute, resolved) is this project's root or inside it."""
        return path_within(self.root_path, path)


class IndexState(StrEnum):
    """Whether a project has at least one successful index run."""

    NEVER_INDEXED = "never_indexed"
    INDEXED = "indexed"


class IndexRunStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class SourceFile:
    """A file BitRoot has observed in a project's working tree."""

    path: str  # POSIX-style, relative to the project root
    language: str | None  # None when the language is not recognised
    size_bytes: int
    mtime_ns: int  # 0 when modified too close to the scan for the time to be trusted
    content_hash: str  # SHA-256 hex digest of the file's bytes


@dataclass(frozen=True, slots=True)
class FileChanges:
    """How a run's view of the working tree differs from the previous index."""

    added: int = 0
    modified: int = 0
    deleted: int = 0
    unchanged: int = 0

    @property
    def total(self) -> int:
        """Files present after the run."""
        return self.added + self.modified + self.unchanged


class SymbolKind(StrEnum):
    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    INTERFACE = "interface"
    TYPE = "type"
    ENUM = "enum"
    SECTION = "section"  # a headed part of a markup page (HTML), ADR 0071
    CONSTANT = "constant"  # module-level UPPER_CASE value, ADR 0089


@dataclass(frozen=True, slots=True)
class CodeSymbol:
    """A named declaration found by parsing. A syntactic fact, not an inference."""

    kind: SymbolKind
    name: str
    qualified_name: str  # dotted path within the file, e.g. "Service.fetch"
    parent: str | None  # qualified_name of the enclosing symbol, if any
    start_line: int  # 1-based, inclusive
    end_line: int  # 1-based, inclusive
    signature: str  # declaration header, whitespace-collapsed and truncated
    doc: str | None = None  # first line of the docstring / JSDoc comment
    content_hash: str | None = None  # SHA-256 of the symbol's source span


@dataclass(frozen=True, slots=True)
class ImportRef:
    """An import statement exactly as written. Resolution to files happens later."""

    module: str  # e.g. "os.path", "..pkg", "./util", "react"
    name: str | None  # imported member; "*" for wildcard/namespace; None = whole module
    alias: str | None
    line: int  # 1-based


class ReferenceKind(StrEnum):
    CALL = "call"  # f(), obj.m(), new C()
    INHERIT = "inherit"  # class bases, TS extends/implements
    RENDER = "render"  # JSX <Component />
    ATTRIBUTE = "attribute"  # instance attribute's declared or constructed type:
    # source "Class.attr", target the type name (used to resolve self.attr.method())


@dataclass(frozen=True, slots=True)
class CodeReference:
    """A use of a name, exactly as written. Resolution to definitions happens later.

    One record per (kind, source, target) in a file, at its first occurrence.
    """

    kind: ReferenceKind
    source: str | None  # qualified name of the enclosing symbol; None = module level
    target: str  # dotted name as written: "foo", "self.save", "models.User"
    line: int  # 1-based, first occurrence


@dataclass(frozen=True, slots=True)
class HttpRoute:
    """An HTTP endpoint declared in code, recognised from a known convention (ADR 0018).

    The path is as written: router prefixes mounted elsewhere are not applied.
    """

    method: str  # GET, POST, ...; ANY when the convention does not say; WS for websockets
    route: str  # "/users/{id}", "/api/items/:id", "^articles/$"
    handler: str | None  # qualified name in this file, or the name as written
    line: int  # 1-based
    framework: str  # decorator, django, express-style, next-app, next-pages


@dataclass(frozen=True, slots=True)
class ProjectRoute:
    """An HTTP route with the file it is declared in."""

    path: str
    method: str
    route: str
    handler: str | None
    line: int
    framework: str
    is_stale: bool = False  # the file changed since it was parsed


class ParseStatus(StrEnum):
    PARSED = "parsed"
    PARTIAL = "partial"  # syntax errors present; facts extracted from recoverable parts
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ParsedFile:
    status: ParseStatus
    symbols: list[CodeSymbol] = field(default_factory=list)
    imports: list[ImportRef] = field(default_factory=list)
    references: list[CodeReference] = field(default_factory=list)
    routes: list[HttpRoute] = field(default_factory=list)
    error: str | None = None
    # Lines (first, last; 1-based) of each import statement. Re-exports
    # (``export … from``) are not imports here: they change what the file offers.
    import_spans: list[tuple[int, int]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ParseStats:
    """Parsing work done by one index run (files whose content or parser changed)."""

    parsed: int = 0
    partial: int = 0
    failed: int = 0


@dataclass(frozen=True, slots=True)
class FileOutline:
    """The structure of one indexed file."""

    project_id: str
    path: str
    language: str | None
    parse_status: ParseStatus | None  # None when the language has no parser
    is_stale: bool  # the file changed after it was parsed; re-run `bitroot index`
    symbols: list[CodeSymbol]
    imports: list[ImportRef]


@dataclass(frozen=True, slots=True)
class IndexRun:
    """One execution of `bitroot index` for a project, kept for provenance."""

    id: str
    project_id: str
    status: IndexRunStatus
    started_at: datetime
    scanner_version: int
    finished_at: datetime | None = None
    source: str | None = None  # how files were listed: "git" or "filesystem"
    changes: FileChanges | None = None
    parsing: ParseStats | None = None
    skipped: dict[str, int] = field(default_factory=dict)  # skip reason -> file count
    error: str | None = None
    revision: str | None = None  # git commit checked out when scanned, if any
    owner_pid: int | None = None  # process that ran it (to detect interrupted runs)


@dataclass(frozen=True, slots=True)
class ProjectStatus:
    project: Project
    index_state: IndexState
    last_run: IndexRun | None = None
    last_successful_run: IndexRun | None = None
    file_count: int = 0
    languages: dict[str, int] = field(default_factory=dict)  # language -> files, most first
    symbol_count: int = 0
    import_count: int = 0
    parse_issues: dict[str, int] = field(default_factory=dict)  # partial/failed/stale -> files
    memories: dict[str, int] = field(default_factory=dict)  # status / needs_review -> count
    relationships: dict[str, int] = field(default_factory=dict)  # kind -> resolved+inferred
    roles: dict[str, int] = field(default_factory=dict)  # source/test/config/docs/other -> files


@dataclass(frozen=True, slots=True)
class InitResult:
    project: Project
    created: bool  # False when the project was already registered (init is idempotent)
