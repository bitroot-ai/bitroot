"""Change intelligence: what a change touched, and what it may affect.

An impact report keeps three things apart, because they are known with different
certainty:

* **changed** — symbols and module code the diff itself touched (a fact from git and
  the parsers);
* **known dependents** — code with a *resolved* link straight to something changed;
* **potentially affected** — code further away, or reached through an inferred link,
  or that refers by name to something the change deleted.

None of these means "broken". A dependent of a changed function is a place to look,
not a predicted failure.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from bitroot.domain.memory import Memory
from bitroot.domain.models import SymbolKind
from bitroot.domain.relationships import Link, Resolution


class ChangeType(StrEnum):
    ADDED = "added"
    MODIFIED = "modified"
    DELETED = "deleted"


@dataclass(frozen=True, slots=True)
class SymbolChange:
    path: str  # the file the symbol is in on the side where it exists (new, else old)
    qualified_name: str
    kind: SymbolKind
    change: ChangeType
    start_line: int  # on that side
    end_line: int
    signature_changed: bool = False  # modified only: the declaration header differs
    old_signature: str | None = None
    new_signature: str | None = None

    @property
    def label(self) -> str:
        return f"{self.path}::{self.qualified_name}"


@dataclass(frozen=True, slots=True)
class ChangedFile:
    path: str  # new path (old path for deleted files)
    old_path: str | None  # set when renamed/copied, or deleted
    status: str  # git status: added, modified, deleted, renamed, copied, type_changed
    language: str | None
    lines_added: int
    lines_removed: int
    symbols: list[SymbolChange] = field(default_factory=list)
    module_lines: list[int] = field(default_factory=list)  # changed lines outside symbols
    # Changed import statements, kept apart from module_lines: what a file imports does
    # not change what its importers get from it (ADR 0049). Re-exports, and imports in
    # a Python package's __init__.py, count as module lines instead.
    import_lines: list[int] = field(default_factory=list)
    analysed: bool = True  # False: no parser, binary, too large or unreadable
    note: str | None = None  # why it was not analysed
    is_test: bool = False


class ImpactCategory(StrEnum):
    KNOWN = "known_dependent"  # one resolved link from something changed
    POTENTIAL = "potentially_affected"  # further away, inferred, or a name match only
    TEST = "test"  # test code that reaches something changed


@dataclass(frozen=True, slots=True)
class ImpactItem:
    path: str
    symbol: str | None
    category: ImpactCategory
    distance: int  # hops from the nearest changed entity (0 for name matches)
    resolution: Resolution  # weakest link on the way
    reason: str  # human-readable: what it uses and how that changed
    changed: str  # label of the changed entity it was reached from
    via: list[Link] = field(default_factory=list)  # from the dependent towards the change
    reached_from: int = 1  # how many changed entities reach it
    is_test: bool = False
    changed_in_diff: bool = False  # tests only: the test itself is part of the change

    @property
    def label(self) -> str:
        return f"{self.path}::{self.symbol}" if self.symbol else self.path


@dataclass(frozen=True, slots=True)
class MemoryToReview:
    memory: Memory
    anchors: list[str]  # anchor labels that the change touched
    reason: str


@dataclass(frozen=True, slots=True)
class ImpactReport:
    project_name: str
    spec: str  # what was compared, e.g. "working tree vs HEAD"
    old: str  # old side label (commit id)
    new: str  # new side label (commit id, "working tree", "staging area")
    subject: str | None  # commit subject when the new side is a commit
    depth: int
    include_inferred: bool
    files: list[ChangedFile]
    known: list[ImpactItem]
    potential: list[ImpactItem]
    tests: list[ImpactItem]
    memories: list[MemoryToReview]
    totals: dict[str, int] = field(default_factory=dict)  # before limits were applied
    warnings: list[str] = field(default_factory=list)

    @property
    def changed_symbols(self) -> list[SymbolChange]:
        return [s for f in self.files for s in f.symbols]
