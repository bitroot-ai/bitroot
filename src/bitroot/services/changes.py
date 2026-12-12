"""Change intelligence: from a git diff to changed symbols to potential impact.

1. **What changed** — git (read-only) gives files and changed line ranges; both
   versions of each file are parsed with the ordinary parsers and their symbols are
   compared by qualified name and content hash. Moved code (same text, new lines) is
   not a change; a class counts as modified only for its own lines, not because one
   of its methods changed.
2. **What it may affect** — the stored relationship graph is walked backwards from
   every changed symbol (and from the file, when module-level code changed). One
   resolved link away is a *known dependent*; anything further, or reached through an
   inferred link, is *potentially affected*. Test code reached that way, plus test
   files linked by naming convention, are the *related tests*.
3. **What knowledge may be stale** — active memories anchored to changed files or
   symbols are listed for review.

The graph is the index's view of the code. When the index does not match the new
side of the diff (an older commit, un-indexed edits), the report says so.
"""

from __future__ import annotations

import dataclasses
import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from bitroot.domain.changes import (
    ChangedFile,
    ChangeType,
    ImpactCategory,
    ImpactItem,
    ImpactReport,
    MemoryToReview,
    SymbolChange,
)
from bitroot.domain.errors import InvalidInputError
from bitroot.domain.memory import Memory
from bitroot.domain.models import (
    CodeSymbol,
    ParsedFile,
    ParseStatus,
    Project,
    SourceFile,
    SymbolKind,
)
from bitroot.domain.relationships import Link, RelationKind, Resolution, is_test_path
from bitroot.parser import get_parser
from bitroot.scanner.languages import detect_language
from bitroot.services.projects import ProjectService
from bitroot.services.relationships import MAX_DEPTH, MAX_LIMIT, RelationshipService
from bitroot.services.resolver import COMMON_NAMES
from bitroot.storage.index import FileRepository
from bitroot.storage.memory import MemoryFilter, MemoryRepository
from bitroot.storage.structure import StructureRepository
from bitroot.vcs import DiffSpec, DiffStatus, FileDiff, GitRepository, Hunk

PER_SOURCE_LIMIT = 300  # beyond this many changed entities, walk the graph once for all
_TRIVIAL_PREFIXES = ("#", "//", "/*", "*")
_VERBS = {
    RelationKind.CALLS: "calls",
    RelationKind.IMPORTS: "imports",
    RelationKind.INHERITS: "inherits from",
    RelationKind.RENDERS: "renders",
    RelationKind.TESTS: "tests",
}


# -- changed symbols (pure) -------------------------------------------------------------


def compare_symbols(
    old_path: str | None,
    new_path: str | None,
    old: Sequence[CodeSymbol],
    new: Sequence[CodeSymbol],
    hunks: Sequence[Hunk],
    old_text: Sequence[str] = (),
    new_text: Sequence[str] = (),
    old_imports: Sequence[tuple[int, int]] = (),
    new_imports: Sequence[tuple[int, int]] = (),
) -> tuple[list[SymbolChange], list[int], list[int]]:
    """Symbols added, deleted or modified between two parses of a file, the changed
    module-level lines and the changed import lines (both in new-side numbering; a
    removal is reported at the line it happened after).

    ``*_imports`` are the import statements' line spans on each side. A changed line
    inside one is an import line, not module code: what a file imports does not change
    what its importers get from it. A hunk that changes both reports both.

    Symbols are matched by qualified name (and occurrence, for repeated names such as
    property getters and setters); equal content hashes mean unchanged, even when the
    code moved. ``*_text`` lines, when given, let blank and comment-only lines be
    ignored at module level.
    """
    old_changed = {n for h in hunks for n in h.old_lines}
    new_changed = {n for h in hunks for n in h.new_lines}
    old_by_key = _keyed(old)
    new_by_key = _keyed(new)
    changes: list[SymbolChange] = []
    differing: set[str] = set()
    pending: list[tuple[CodeSymbol, CodeSymbol]] = []

    for key, symbol in new_by_key.items():
        if key not in old_by_key and new_path is not None:
            changes.append(_change(new_path, symbol, ChangeType.ADDED))
            differing.add(symbol.qualified_name)
    for key, symbol in old_by_key.items():
        if key not in new_by_key and old_path is not None:
            changes.append(_change(old_path, symbol, ChangeType.DELETED))
            differing.add(symbol.qualified_name)
    for key, after in new_by_key.items():
        before = old_by_key.get(key)
        if before is None:
            continue
        if before.content_hash is not None and before.content_hash == after.content_hash:
            continue
        if before.content_hash is None and not (
            _touches(after, new_changed) or _touches(before, old_changed)
        ):
            continue
        differing.add(after.qualified_name)
        pending.append((before, after))

    for before, after in pending:
        signature_changed = before.signature != after.signature
        own = (
            signature_changed
            or _touches_own(after, new, new_changed, new_text)
            or _touches_own(before, old, old_changed, old_text)
        )
        prefix = after.qualified_name + "."
        if not own and any(q.startswith(prefix) for q in differing):
            continue  # only members changed; they are reported themselves
        assert new_path is not None
        changes.append(
            SymbolChange(
                path=new_path,
                qualified_name=after.qualified_name,
                kind=after.kind,
                change=ChangeType.MODIFIED,
                start_line=after.start_line,
                end_line=after.end_line,
                signature_changed=signature_changed,
                old_signature=before.signature,
                new_signature=after.signature,
            )
        )

    module: set[int] = set()
    imports: set[int] = set()
    whole_file = old_path is None or new_path is None
    for hunk in [] if whole_file else hunks:
        for n in hunk.new_lines:
            if not _inside(n, new) and not _trivial(new_text, n):
                (imports if _in_spans(n, new_imports) else module).add(n)
        removed = [n for n in hunk.old_lines if not _inside(n, old) and not _trivial(old_text, n)]
        if any(not _in_spans(n, old_imports) for n in removed):
            module.add(max(hunk.new_start, 1))
        elif removed:
            imports.add(max(hunk.new_start, 1))
    order = {ChangeType.MODIFIED: 0, ChangeType.ADDED: 1, ChangeType.DELETED: 2}
    changes.sort(key=lambda c: (order[c.change], c.start_line, c.qualified_name))
    return changes, sorted(module), sorted(imports)


def _in_spans(line: int, spans: Sequence[tuple[int, int]]) -> bool:
    return any(first <= line <= last for first, last in spans)


def _keyed(symbols: Sequence[CodeSymbol]) -> dict[tuple[str, int], CodeSymbol]:
    seen: dict[str, int] = {}
    keyed: dict[tuple[str, int], CodeSymbol] = {}
    for symbol in sorted(symbols, key=lambda s: (s.start_line, s.end_line)):
        index = seen.get(symbol.qualified_name, 0)
        seen[symbol.qualified_name] = index + 1
        keyed[(symbol.qualified_name, index)] = symbol
    return keyed


def _change(path: str, symbol: CodeSymbol, change: ChangeType) -> SymbolChange:
    return SymbolChange(
        path=path,
        qualified_name=symbol.qualified_name,
        kind=symbol.kind,
        change=change,
        start_line=symbol.start_line,
        end_line=symbol.end_line,
        old_signature=symbol.signature if change is ChangeType.DELETED else None,
        new_signature=symbol.signature if change is ChangeType.ADDED else None,
    )


def _touches(symbol: CodeSymbol, lines: set[int]) -> bool:
    return any(symbol.start_line <= n <= symbol.end_line for n in lines)


def _touches_own(
    symbol: CodeSymbol, all_symbols: Sequence[CodeSymbol], lines: set[int], text: Sequence[str]
) -> bool:
    """A changed line inside the symbol, outside every member it contains, that is not
    blank or a comment."""
    members = [s for s in all_symbols if s.parent == symbol.qualified_name]
    return any(
        symbol.start_line <= n <= symbol.end_line
        and not any(m.start_line <= n <= m.end_line for m in members)
        and not _trivial(text, n)
        for n in lines
    )


def _code_symbols(parsed: ParsedFile | None) -> list[CodeSymbol]:
    """Symbols for change analysis. Constants are left out (ADR 0089): nothing records
    who reads a constant, so an edit to one stays a module-level change, which flags
    the module's importers as before."""
    if parsed is None:
        return []
    return [s for s in parsed.symbols if s.kind is not SymbolKind.CONSTANT]


def _inside(line: int, symbols: Sequence[CodeSymbol]) -> bool:
    return any(s.start_line <= line <= s.end_line for s in symbols)


def _trivial(text: Sequence[str], line: int) -> bool:
    if not text or not 1 <= line <= len(text):
        return False
    stripped = text[line - 1].strip()
    return not stripped or stripped.startswith(_TRIVIAL_PREFIXES)


# -- the service -------------------------------------------------------------------------


@dataclass(slots=True)
class _Start:
    """A changed entity the impact walk starts from."""

    node: str
    label: str  # how the report names it
    description: str  # "its signature changed", "it was deleted", ...
    change: ChangeType
    exists: bool  # the node is in the index's graph


@dataclass(slots=True)
class _Found:
    item: ImpactItem
    sources: set[str] = field(default_factory=set)


class ChangeService:
    def __init__(
        self,
        projects: ProjectService,
        files: FileRepository,
        structure: StructureRepository,
        relationships: RelationshipService,
        memories: MemoryRepository,
    ) -> None:
        self._projects = projects
        self._files = files
        self._structure = structure
        self._relationships = relationships
        self._memories = memories

    def analyse(
        self,
        project_path: Path,
        spec: str | None = None,
        staged: bool = False,
        depth: int = 2,
        include_inferred: bool = True,
        limit: int = 50,
    ) -> ImpactReport:
        """Changed files and symbols for ``spec`` (see :mod:`bitroot.vcs`), and the
        code, tests and memories they may affect, up to ``depth`` hops away."""
        if not 1 <= depth <= MAX_DEPTH - 1:
            raise InvalidInputError(f"depth must be between 1 and {MAX_DEPTH - 1}")
        if not 1 <= limit <= MAX_LIMIT:
            raise InvalidInputError(f"limit must be between 1 and {MAX_LIMIT}")
        project = self._projects.find_project(project_path)
        snapshot = self._files.snapshot(project.id)
        files: list[ChangedFile] = []
        not_indexed: list[str] = []
        with GitRepository(project.root_path) as repo:
            diff_spec = repo.resolve_spec(spec, staged)
            subject = repo.subject(diff_spec.new) if diff_spec.new else None
            for diff in repo.diff(diff_spec):
                changed, matches_index = self._analyse_file(repo, diff_spec, diff, snapshot)
                files.append(changed)
                if not matches_index:
                    not_indexed.append(changed.path)

        warnings = list(self._relationships.warnings(project))
        if not_indexed:
            sample = ", ".join(not_indexed[:3]) + (" …" if len(not_indexed) > 3 else "")
            warnings.append(
                f"{len(not_indexed)} changed file(s) differ from the indexed version ({sample}); "
                "dependents come from the index, so links added or removed by this change "
                "may be missing — run `bitroot index` if the new side is your working tree."
            )

        starts = self._starts(project, files)
        found = self._walk(project, starts, depth, include_inferred)
        self._name_matches(project, files, starts, found)
        self._naming_tests(project, files, found)
        self._tests_in_diff(project, files, found)
        known, potential, tests = _ordered(found)
        memories = self._memories_to_review(project, files)
        return ImpactReport(
            project_name=project.name,
            spec=diff_spec.label,
            old=diff_spec.old_label,
            new=diff_spec.new_label,
            subject=subject,
            depth=depth,
            include_inferred=include_inferred,
            files=files,
            known=known[:limit],
            potential=potential[:limit],
            tests=tests[:limit],
            memories=memories,
            totals={
                "files": len(files),
                "symbols": sum(len(f.symbols) for f in files),
                "known_dependents": len(known),
                "potentially_affected": len(potential),
                "tests": len(tests),
                "memories": len(memories),
            },
            warnings=warnings,
        )

    # -- what changed ------------------------------------------------------------------

    def _analyse_file(
        self,
        repo: GitRepository,
        spec: DiffSpec,
        diff: FileDiff,
        snapshot: dict[str, SourceFile],
    ) -> tuple[ChangedFile, bool]:
        """The file's symbol changes, and whether the index has its new version."""
        language = detect_language(diff.path)
        base = ChangedFile(
            path=diff.path,
            old_path=diff.old_path if diff.old_path != diff.new_path else None,
            status=diff.status.value,
            language=language,
            lines_added=sum(h.new_count for h in diff.hunks),
            lines_removed=sum(h.old_count for h in diff.hunks),
            is_test=is_test_path(diff.path),
        )
        indexed = snapshot.get(diff.path)
        parser = get_parser(language)
        if diff.binary:
            return _skipped(base, "binary file"), True
        if parser is None:
            note = f"no parser for {language}" if language else "unrecognised file type"
            return _skipped(base, note), True
        # Renamed, copied or mode-changed with identical content: nothing to compare.
        identical = diff.old_path is not None and diff.new_path is not None and not diff.hunks
        old_bytes = (
            repo.read(spec, diff.old_path, "old") if diff.old_path and not identical else b""
        )
        new_bytes = repo.read(spec, diff.new_path, "new") if diff.new_path else b""
        if diff.new_path is None:
            matches_index = indexed is None
        else:
            digest = hashlib.sha256(new_bytes).hexdigest() if new_bytes is not None else None
            matches_index = indexed is not None and indexed.content_hash == digest
        if old_bytes is None or new_bytes is None:
            return _skipped(base, "too large or unreadable"), matches_index
        if identical:
            return base, matches_index
        old_parse = parser.parse(diff.old_path or diff.path, old_bytes) if diff.old_path else None
        new_parse = parser.parse(diff.new_path, new_bytes) if diff.new_path else None
        for parsed in (old_parse, new_parse):
            if parsed is not None and parsed.status is ParseStatus.FAILED:
                return _skipped(base, f"could not parse: {parsed.error}"), matches_index
        # A package's __init__.py imports names to offer them: those lines are its API.
        exports = Path(diff.path).name == "__init__.py"
        symbols, module, imports = compare_symbols(
            diff.old_path,
            diff.new_path,
            _code_symbols(old_parse),
            _code_symbols(new_parse),
            diff.hunks,
            old_bytes.decode("utf-8", errors="replace").splitlines(),
            new_bytes.decode("utf-8", errors="replace").splitlines(),
            old_parse.import_spans if old_parse and not exports else (),
            new_parse.import_spans if new_parse and not exports else (),
        )
        partial = any(
            p is not None and p.status is ParseStatus.PARTIAL for p in (old_parse, new_parse)
        )
        return (
            ChangedFile(
                path=base.path,
                old_path=base.old_path,
                status=base.status,
                language=language,
                lines_added=base.lines_added,
                lines_removed=base.lines_removed,
                symbols=symbols,
                module_lines=module,
                import_lines=imports,
                note="syntax errors present; symbols may be incomplete" if partial else None,
                is_test=base.is_test,
            ),
            matches_index,
        )

    # -- what it may affect --------------------------------------------------------------

    def _starts(self, project: Project, files: list[ChangedFile]) -> list[_Start]:
        starts: list[_Start] = []
        for file in files:
            for symbol in file.symbols:
                description = _describe(symbol)
                node = None
                for path in (symbol.path, file.old_path):
                    candidate = f"{path}::{symbol.qualified_name}" if path else None
                    if candidate and self._relationships.has_node(project, candidate):
                        node = candidate
                        break
                starts.append(
                    _Start(
                        node=node or symbol.label,
                        label=symbol.label,
                        description=description,
                        change=symbol.change,
                        exists=node is not None,
                    )
                )
            whole_file = file.status in (DiffStatus.DELETED.value, DiffStatus.ADDED.value)
            if file.module_lines or not file.analysed or whole_file:
                path = file.old_path if file.status == DiffStatus.DELETED.value else file.path
                path = path or file.path
                if whole_file:
                    description = f"the file was {file.status}"
                elif file.module_lines:
                    description = "module-level code changed"
                else:
                    description = f"the file changed ({file.note})"
                starts.append(
                    _Start(
                        node=path,
                        label=path,
                        description=description,
                        change=ChangeType.DELETED
                        if file.status == DiffStatus.DELETED.value
                        else ChangeType.MODIFIED,
                        exists=self._relationships.has_node(project, path),
                    )
                )
        return starts

    def _walk(
        self, project: Project, starts: list[_Start], depth: int, include_inferred: bool
    ) -> dict[str, _Found]:
        """Walk dependents from each changed entity; tests get one extra hop, since
        tests often reach code through a fixture or helper."""
        present = [s for s in starts if s.exists]
        changed_nodes = {s.node for s in starts}
        by_node = {s.node: s for s in present}
        found: dict[str, _Found] = {}
        groups: list[list[_Start]] = (
            [[s] for s in present] if len(present) <= PER_SOURCE_LIMIT else [present]
        )
        for group in groups:
            reached = self._relationships.reach(
                project, [s.node for s in group], depth + 1, include_inferred
            )
            for node, links in reached.items():
                if not links:
                    continue
                start = by_node[links[0].target]
                path, _, symbol = node.partition("::")
                is_test = is_test_path(path)
                # Changed code is already listed as changed — except tests: a test edited
                # with the code it exercises is the first one to run.
                if (node in changed_nodes and not is_test) or (not is_test and len(links) > depth):
                    continue
                item = _item(path, symbol or None, links, start, is_test)
                if node in changed_nodes:
                    item = dataclasses.replace(item, changed_in_diff=True)
                _keep(found, node, item, start.node)
        return found

    def _name_matches(
        self, project: Project, files: list[ChangedFile], starts: list[_Start],
        found: dict[str, _Found],
    ) -> None:  # fmt: skip
        """Deleted symbols the index no longer knows: code that still refers to their
        name may be affected. A name match only — the reference may mean something else."""
        missing = [
            s for s in starts if s.change is ChangeType.DELETED and not s.exists and "::" in s.label
        ]
        if not missing:
            return
        deleted_paths = {
            f.old_path or f.path for f in files if f.status == DiffStatus.DELETED.value
        }
        names: dict[str, list[_Start]] = {}
        for start in missing:
            name = start.label.rpartition("::")[2].rpartition(".")[2]
            if len(name) >= 3 and name not in COMMON_NAMES:
                names.setdefault(name, []).append(start)
        if not names:
            return
        for path, references in self._structure.references_by_path(project.id).items():
            if path in deleted_paths:
                continue
            for ref in references:
                matched = names.get(ref.target.rpartition(".")[2])
                if not matched:
                    continue
                for start in matched:
                    if start.label.partition("::")[0] == path:
                        continue  # the same file: covered by the diff itself
                    node = f"{path}::{ref.source}" if ref.source else path
                    if node in {s.node for s in starts}:
                        continue
                    item = ImpactItem(
                        path=path,
                        symbol=ref.source,
                        category=ImpactCategory.TEST
                        if is_test_path(path)
                        else ImpactCategory.POTENTIAL,
                        distance=0,
                        resolution=Resolution.INFERRED,
                        reason=f"refers to '{ref.target}' (line {ref.line}); {start.label} "
                        "was deleted — name match only",
                        changed=start.label,
                        is_test=is_test_path(path),
                    )
                    _keep(found, node, item, start.label)

    def _naming_tests(
        self, project: Project, files: list[ChangedFile], found: dict[str, _Found]
    ) -> None:
        for file in files:
            path = file.old_path if file.status == DiffStatus.DELETED.value else file.path
            path = path or file.path
            for rel in self._relationships.incoming(project, path):
                if rel.kind is not RelationKind.TESTS:
                    continue
                link = Link(rel.kind, rel.resolution, rel.method, rel.source_path, path, rel.line)
                item = ImpactItem(
                    path=rel.source_path,
                    symbol=None,
                    category=ImpactCategory.TEST,
                    distance=1,
                    resolution=rel.resolution,
                    reason=f"test file for {path} by naming convention ({rel.resolution.value})",
                    changed=path,
                    via=[link],
                    is_test=True,
                )
                _keep(found, rel.source_path, item, path)

    def _tests_in_diff(
        self, project: Project, files: list[ChangedFile], found: dict[str, _Found]
    ) -> None:
        """Test files edited in this diff that use a changed code file: the first tests to
        run, even when no changed symbol reaches them (a module-level registration, an
        import-only change)."""
        code = {p for f in files if not f.is_test for p in (f.path, f.old_path) if p}
        for file in files:
            if not file.is_test or file.status == DiffStatus.DELETED.value:
                continue
            used = [
                rel
                for rel in self._relationships.from_file(project, file.path)
                if rel.target_path in code
            ]
            listed = any(k == file.path or k.startswith(file.path + "::") for k in found)
            if not used or listed:
                continue
            rel = used[0]
            assert rel.target_path is not None
            target = (
                f"{rel.target_path}::{rel.target_symbol}" if rel.target_symbol else rel.target_path
            )
            source = f"{file.path}::{rel.source_symbol}" if rel.source_symbol else file.path
            link = Link(rel.kind, rel.resolution, rel.method, source, target, rel.line)
            item = ImpactItem(
                path=file.path,
                symbol=None,
                category=ImpactCategory.TEST,
                distance=1,
                resolution=rel.resolution,
                reason=f"test changed in this diff; it uses {rel.target_path}",
                changed=rel.target_path,
                via=[link],
                is_test=True,
                changed_in_diff=True,
            )
            _keep(found, file.path, item, rel.target_path)

    # -- stale knowledge -------------------------------------------------------------------

    def _memories_to_review(
        self, project: Project, files: list[ChangedFile]
    ) -> list[MemoryToReview]:
        by_path: dict[str, ChangedFile] = {}
        for file in files:
            by_path[file.path] = file
            if file.old_path:
                by_path[file.old_path] = file
        result: list[MemoryToReview] = []
        for memory in self._memories.query(project.id, MemoryFilter()):
            touched, reasons = _touched_anchors(memory, by_path)
            if touched:
                result.append(MemoryToReview(memory, touched, "; ".join(reasons)))
        return result


# -- helpers ---------------------------------------------------------------------------


def _skipped(base: ChangedFile, note: str) -> ChangedFile:
    return ChangedFile(
        path=base.path,
        old_path=base.old_path,
        status=base.status,
        language=base.language,
        lines_added=base.lines_added,
        lines_removed=base.lines_removed,
        analysed=False,
        note=note,
        is_test=base.is_test,
    )


def _describe(symbol: SymbolChange) -> str:
    if symbol.change is ChangeType.DELETED:
        return "it was deleted"
    if symbol.change is ChangeType.ADDED:
        return "it was added"
    if symbol.signature_changed:
        return "its signature changed"
    return "its body changed"


def _item(
    path: str, symbol: str | None, links: list[Link], start: _Start, is_test: bool
) -> ImpactItem:
    weakest = min((link.resolution for link in links), key=lambda r: r.rank)
    first = links[0]  # the link into the changed entity
    if is_test:
        category = ImpactCategory.TEST
    elif len(links) == 1 and first.resolution is Resolution.RESOLVED:
        category = ImpactCategory.KNOWN
    else:
        category = ImpactCategory.POTENTIAL
    if len(links) == 1:
        reason = (
            f"{_VERBS[first.kind]} {start.label} — {start.description} "
            f"({first.resolution.value}, {first.method})"
        )
    else:
        reason = (
            f"{len(links)} hops from {start.label} — {start.description}; "
            f"weakest link {weakest.value}"
        )
    return ImpactItem(
        path=path,
        symbol=symbol,
        category=category,
        distance=len(links),
        resolution=weakest,
        reason=reason,
        changed=start.label,
        via=list(links),
        is_test=is_test,
    )


_CATEGORY_RANK = {ImpactCategory.KNOWN: 0, ImpactCategory.TEST: 0, ImpactCategory.POTENTIAL: 1}


def _keep(found: dict[str, _Found], key: str, item: ImpactItem, source: str) -> None:
    current = found.get(key)
    if current is None:
        found[key] = _Found(item, {source})
        return
    current.sources.add(source)
    if _rank(item) < _rank(current.item):
        current.item = item


def _rank(item: ImpactItem) -> tuple[int, int, int]:
    distance = item.distance if item.distance else 99  # name matches rank last
    return (_CATEGORY_RANK[item.category], distance, -item.resolution.rank)


def _ordered(
    found: dict[str, _Found],
) -> tuple[list[ImpactItem], list[ImpactItem], list[ImpactItem]]:
    items: list[ImpactItem] = []
    for entry in found.values():
        item = entry.item
        if len(entry.sources) > 1:
            item = dataclasses.replace(
                item,
                reason=item.reason
                + f" (also reached from {len(entry.sources) - 1} other change(s))",
                reached_from=len(entry.sources),
            )
        items.append(item)
    # A file-level entry adds nothing when symbols of the same file are listed.
    with_symbols = {(i.path, i.category) for i in items if i.symbol}
    items = [i for i in items if i.symbol or (i.path, i.category) not in with_symbols]
    items.sort(key=lambda i: (*_rank(i), -i.reached_from, i.path, i.symbol or ""))
    known = [i for i in items if i.category is ImpactCategory.KNOWN]
    potential = [i for i in items if i.category is ImpactCategory.POTENTIAL]
    tests = [i for i in items if i.category is ImpactCategory.TEST]
    return known, potential, tests


def _touched_anchors(
    memory: Memory, by_path: dict[str, ChangedFile]
) -> tuple[list[str], list[str]]:
    touched: list[str] = []
    reasons: list[str] = []
    for anchor in memory.anchors:
        file = by_path.get(anchor.path)
        if file is None:
            continue
        if anchor.symbol is None:
            touched.append(anchor.path)
            reasons.append(f"{anchor.path} was {file.status}")
            continue
        for symbol in file.symbols:
            name = symbol.qualified_name
            if (
                name == anchor.symbol
                or name.startswith(anchor.symbol + ".")
                or anchor.symbol.startswith(name + ".")
            ):
                touched.append(f"{anchor.path}::{anchor.symbol}")
                reasons.append(f"{symbol.label} was {symbol.change.value}")
                break
        else:
            if not file.analysed or file.status == DiffStatus.DELETED.value:
                touched.append(f"{anchor.path}::{anchor.symbol}")
                reasons.append(f"{anchor.path} was {file.status}")
    return touched, reasons
