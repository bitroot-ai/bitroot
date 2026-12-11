"""Relationships between code entities, and how sure BitRoot is about each one.

Every relationship records *how* it was established (``method``) and a
``resolution`` level, so a deterministic link (a relative import, a call through an
import binding) is never presented the same way as a heuristic one (a naming
convention, a unique-name match).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum


class RelationKind(StrEnum):
    IMPORTS = "imports"  # file imports a module / a module's symbol
    CALLS = "calls"  # symbol (or module-level code) calls or instantiates a symbol
    INHERITS = "inherits"  # class/interface extends or implements another
    RENDERS = "renders"  # JSX: component renders another component
    TESTS = "tests"  # test file exercises code (only stored when inferred by naming)


class Resolution(StrEnum):
    RESOLVED = "resolved"  # followed deterministically from what the code says
    INFERRED = "inferred"  # chosen by a heuristic; may be wrong
    EXTERNAL = "external"  # outside the project (third-party or standard library)
    UNRESOLVED = "unresolved"  # looks project-local, but the target was not found

    @property
    def rank(self) -> int:
        """Higher is more certain; used to keep the strongest of duplicate links."""
        return _RANK[self]


_RANK = {
    Resolution.RESOLVED: 3,
    Resolution.INFERRED: 2,
    Resolution.EXTERNAL: 1,
    Resolution.UNRESOLVED: 0,
}


@dataclass(frozen=True, slots=True)
class Relationship:
    kind: RelationKind
    source_path: str
    source_symbol: str | None  # None = module level / the whole file
    target_path: str | None  # None for external and unresolved imports
    target_symbol: str | None  # None = the whole file or module
    target_name: str  # as written in the code: import specifier or dotted callee
    resolution: Resolution
    method: str  # how it was established, e.g. "relative_path", "import_binding"
    line: int | None = None


_TEST_PATH = re.compile(
    r"(^|/)(tests?|__tests__|specs?)/"  # test directories
    r"|(^|/)test_[^/]*$|_test\.[a-z]+$"  # test_x.py, x_test.go
    r"|\.(test|spec)\.[a-z]+$"  # x.test.ts, x.spec.js
)


def is_test_path(path: str) -> bool:
    """Path-convention test detection (a heuristic, used for ranking and test mapping)."""
    return _TEST_PATH.search(path) is not None


@dataclass(frozen=True, slots=True)
class CodeTarget:
    """A file, or a symbol within it, that a graph query is about."""

    path: str
    symbol: str | None = None

    @property
    def label(self) -> str:
        return f"{self.path}::{self.symbol}" if self.symbol else self.path


@dataclass(frozen=True, slots=True)
class Link:
    """One edge as seen from a query result."""

    kind: RelationKind
    resolution: Resolution
    method: str
    source: str  # label of the edge's source
    target: str  # label of the edge's target
    line: int | None


@dataclass(frozen=True, slots=True)
class RelatedEntity:
    """Something reached from the query target through the graph."""

    path: str
    symbol: str | None
    distance: int  # hops from the target
    resolution: Resolution  # weakest link on the path: inferred if any hop was inferred
    via: list[Link]  # the path, hop by hop, from the target outwards
    is_test: bool = False

    @property
    def label(self) -> str:
        return f"{self.path}::{self.symbol}" if self.symbol else self.path


@dataclass(frozen=True, slots=True)
class GraphQueryResult:
    target: CodeTarget
    direction: str  # "dependencies", "dependents" or "tests"
    depth: int
    total: int  # matches before the limit was applied
    results: list[RelatedEntity]
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class GraphPath:
    source: CodeTarget
    target: CodeTarget
    links: list[Link]  # empty when no path exists
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class GraphStats:
    relationships: dict[str, dict[str, int]]  # kind -> resolution -> count
    most_depended_on: list[tuple[str, int]]  # (file, distinct dependent files)
    most_dependencies: list[tuple[str, int]]  # (file, distinct files it depends on)
    external_packages: list[tuple[str, int]]  # (package, importing files)
    import_cycles: list[list[str]]  # groups of files that import each other (SCCs)
    warnings: list[str] = field(default_factory=list)
