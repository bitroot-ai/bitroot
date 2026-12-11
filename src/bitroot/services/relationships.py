"""Relationship intelligence: derive relationships and answer graph questions.

Relationships are derived data, rebuilt from stored facts (imports, references,
symbols) plus project configuration (``package.json``, ``tsconfig.json``) whenever an
index run changes anything. Queries run over a NetworkX graph whose nodes are files
(``path``) and symbols (``path::Qualified.name``).

Every answer carries how each link was established and the weakest resolution along
its path, so an inferred connection is never presented as a resolved one.
"""

from __future__ import annotations

import hashlib
import sqlite3
from collections import Counter, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import networkx as nx

from bitroot.domain.errors import InvalidInputError
from bitroot.domain.models import Project
from bitroot.domain.relationships import (
    CodeTarget,
    GraphPath,
    GraphQueryResult,
    GraphStats,
    Link,
    RelatedEntity,
    RelationKind,
    Relationship,
    Resolution,
    is_test_path,
)
from bitroot.services.projects import ProjectService
from bitroot.services.resolver import (
    RESOLVER_VERSION,
    FileFacts,
    load_project_config,
    resolve_project,
)
from bitroot.storage.database import transaction
from bitroot.storage.index import FileRepository
from bitroot.storage.relationships import RelationshipRepository
from bitroot.storage.structure import StructureRepository

_CONFIG_NAMES = frozenset({"package.json", "tsconfig.json", "jsconfig.json", "go.mod"})
_PARSED_LANGUAGES = frozenset({"python", "typescript", "javascript", "go"})
MAX_DEPTH = 5
MAX_LIMIT = 500


@dataclass(frozen=True, slots=True)
class _Graph:
    fingerprint: tuple[int, int]
    graph: nx.MultiDiGraph  # type: ignore[type-arg]
    by_path: dict[str, list[str]]  # path -> node ids in that file


class RelationshipService:
    def __init__(
        self,
        conn: sqlite3.Connection,
        projects: ProjectService,
        files: FileRepository,
        structure: StructureRepository,
        relationships: RelationshipRepository,
    ) -> None:
        self._conn = conn
        self._projects = projects
        self._files = files
        self._structure = structure
        self._relationships = relationships
        self._cache: dict[str, _Graph] = {}

    # -- maintenance ---------------------------------------------------------------

    def is_current(self, project: Project) -> bool:
        return self._relationships.version(project.id) == RESOLVER_VERSION

    def counts(self, project: Project) -> dict[str, int]:
        """Internal links per kind (resolved + inferred), for status summaries."""
        return dict(count_by_kind(self._relationships.counts(project.id)))

    def refresh(self, project: Project, changed: bool) -> None:
        """Called by index runs (inside their transaction)."""
        if changed or not self.is_current(project):
            self.rebuild(project)

    def rebuild(self, project: Project) -> int:
        """Re-derive every relationship of a project. Call inside a transaction."""
        snapshot = self._files.snapshot(project.id)
        symbols = self._structure.symbols_by_path(project.id)
        imports = self._structure.imports_by_path(project.id)
        references = self._structure.references_by_path(project.id)
        facts = {
            path: FileFacts(
                path=path,
                language=file.language,
                symbols=symbols.get(path, []),
                imports=imports.get(path, []),
                references=references.get(path, []),
            )
            for path, file in snapshot.items()
            if file.language in _PARSED_LANGUAGES
        }

        def read(path: str) -> bytes | None:
            # Only configuration that matches what was indexed is trusted.
            file = snapshot.get(path)
            if file is None:
                return None
            try:
                data = (project.root_path / path).read_bytes()
            except OSError:
                return None
            return data if hashlib.sha256(data).hexdigest() == file.content_hash else None

        config = load_project_config(
            (p for p in snapshot if PurePosixPath(p).name in _CONFIG_NAMES), read
        )
        derived = resolve_project(facts, config, snapshot)
        count = self._relationships.replace_all(project.id, derived)
        self._relationships.set_version(project.id, RESOLVER_VERSION)
        self._cache.pop(project.id, None)
        return count

    # -- queries ---------------------------------------------------------------------

    def list_relationships(
        self, project_path: Path, source: Path | None = None
    ) -> list[Relationship]:
        """Stored relationships of a project, optionally only those from one file."""
        project = self._projects.find_project(project_path)
        self._graph(project)  # rebuilds if out of date
        relationships = self._relationships.all(project.id)
        if source is None:
            return relationships
        relative = self._target(project, source, None).path
        return [r for r in relationships if r.source_path == relative]

    def dependencies(
        self,
        project_path: Path,
        target: Path,
        symbol: str | None = None,
        depth: int = 1,
        include_inferred: bool = True,
        limit: int = 50,
    ) -> GraphQueryResult:
        """What the target uses (imports, calls, inherits, renders), transitively."""
        return self._query(
            project_path, target, symbol, "dependencies", depth, include_inferred, limit
        )

    def dependents(
        self,
        project_path: Path,
        target: Path,
        symbol: str | None = None,
        depth: int = 1,
        include_inferred: bool = True,
        limit: int = 50,
    ) -> GraphQueryResult:
        """What uses the target, transitively — the candidates a change could affect."""
        return self._query(
            project_path, target, symbol, "dependents", depth, include_inferred, limit
        )

    def tests_for(
        self,
        project_path: Path,
        target: Path,
        symbol: str | None = None,
        depth: int = 2,
        include_inferred: bool = True,
        limit: int = 50,
    ) -> GraphQueryResult:
        """Test code that reaches the target (directly, or through helpers within
        ``depth`` hops), plus test files linked to it by naming convention."""
        return self._query(project_path, target, symbol, "tests", depth, include_inferred, limit)

    def path_between(
        self,
        project_path: Path,
        source: Path,
        target: Path,
        source_symbol: str | None = None,
        target_symbol: str | None = None,
    ) -> GraphPath:
        """The shortest chain of relationships from ``source`` to ``target``."""
        project = self._projects.find_project(project_path)
        start = self._target(project, source, source_symbol)
        end = self._target(project, target, target_symbol)
        graph = self._graph(project)
        sources = self._nodes(graph, start)
        goals = set(self._nodes(graph, end))
        warnings = self._warnings(project)
        if not sources or not goals:
            return GraphPath(start, end, [], warnings)
        found = _bfs(graph.graph, sources, outgoing=True, max_depth=12, include_inferred=True)
        best: list[Link] | None = None
        for node in goals:
            if node in found and (best is None or len(found[node]) < len(best)):
                best = found[node]
        return GraphPath(start, end, best or [], warnings)

    def stats(self, project_path: Path, top: int = 10) -> GraphStats:
        project = self._projects.find_project(project_path)
        self._graph(project)  # rebuilds relationships if they are out of date
        file_graph: nx.DiGraph = nx.DiGraph()  # type: ignore[type-arg]
        import_graph: nx.DiGraph = nx.DiGraph()  # type: ignore[type-arg]
        external: dict[str, set[str]] = {}
        for rel in self._relationships.all(project.id):
            if rel.target_path is None:
                if rel.resolution is Resolution.EXTERNAL:
                    package = _package_name(rel.target_name, rel.source_path.endswith(".py"))
                    external.setdefault(package, set()).add(rel.source_path)
                continue
            if rel.target_path == rel.source_path:
                continue
            if not is_test_path(rel.source_path):
                file_graph.add_edge(rel.source_path, rel.target_path)
            if rel.kind is RelationKind.IMPORTS and rel.resolution is Resolution.RESOLVED:
                import_graph.add_edge(rel.source_path, rel.target_path)
        in_degree = sorted(
            ((n, int(d)) for n, d in file_graph.in_degree() if d), key=lambda x: (-x[1], x[0])
        )
        out_degree = sorted(
            ((n, int(d)) for n, d in file_graph.out_degree() if d), key=lambda x: (-x[1], x[0])
        )
        cycles = sorted(
            (sorted(c) for c in nx.strongly_connected_components(import_graph) if len(c) > 1),
            key=lambda c: (-len(c), c),
        )
        packages = sorted(((p, len(f)) for p, f in external.items()), key=lambda x: (-x[1], x[0]))
        return GraphStats(
            relationships=self._relationships.counts(project.id),
            most_depended_on=in_degree[:top],
            most_dependencies=out_degree[:top],
            external_packages=packages[:top],
            import_cycles=cycles[:top],
            warnings=self._warnings(project),
        )

    # -- graph access for other services ----------------------------------------------

    def has_node(self, project: Project, node: str) -> bool:
        """Whether ``path`` or ``path::Qualified.name`` takes part in any relationship."""
        return node in self._graph(project).graph

    def reach(
        self,
        project: Project,
        starts: Iterable[str],
        depth: int,
        include_inferred: bool = True,
        outgoing: bool = False,
    ) -> dict[str, list[Link]]:
        """Shortest link chains from the start nodes (default: towards dependents)."""
        graph = self._graph(project).graph
        present = [n for n in starts if n in graph]
        return _bfs(graph, present, outgoing, depth, include_inferred)

    def incoming(self, project: Project, node: str) -> list[Relationship]:
        """Relationships that point at ``node``."""
        graph = self._graph(project).graph
        if node not in graph:
            return []
        edges: Iterable[tuple[str, str, Relationship]] = graph.in_edges(node, data="rel")
        return [rel for _, _, rel in edges]

    def from_file(self, project: Project, path: str) -> list[Relationship]:
        """Relationships from ``path`` itself or from any symbol in it."""
        graph = self._graph(project).graph
        prefix = path + "::"
        found: list[Relationship] = []
        for node in graph:
            if node == path or node.startswith(prefix):
                edges: Iterable[tuple[str, str, Relationship]] = graph.out_edges(node, data="rel")
                found.extend(rel for _, _, rel in edges)
        return found

    def warnings(self, project: Project) -> list[str]:
        return self._warnings(project)

    # -- internals -------------------------------------------------------------------

    def _query(
        self,
        project_path: Path,
        target_path: Path,
        symbol: str | None,
        direction: str,
        depth: int,
        include_inferred: bool,
        limit: int,
    ) -> GraphQueryResult:
        if not 1 <= depth <= MAX_DEPTH:
            raise InvalidInputError(f"depth must be between 1 and {MAX_DEPTH}")
        if not 1 <= limit <= MAX_LIMIT:
            raise InvalidInputError(f"limit must be between 1 and {MAX_LIMIT}")
        project = self._projects.find_project(project_path)
        target = self._target(project, target_path, symbol)
        graph = self._graph(project)
        start = self._nodes(graph, target)
        reached = _bfs(
            graph.graph,
            start,
            outgoing=direction == "dependencies",
            max_depth=depth,
            include_inferred=include_inferred,
        )

        file_mode = target.symbol is None
        results: dict[str, RelatedEntity] = {}
        for node, links in reached.items():
            if not links:
                continue  # a start node
            path, node_symbol = _split(node)
            if file_mode:
                if path == target.path:
                    continue
                key, entity_symbol = path, None
            else:
                key, entity_symbol = node, node_symbol
            is_test = is_test_path(path)
            if direction == "tests" and not is_test:
                continue
            entity = RelatedEntity(
                path=path,
                symbol=entity_symbol,
                distance=len(links),
                resolution=_weakest(links),
                via=links,
                is_test=is_test,
            )
            if key not in results or _better(entity, results[key]):
                results[key] = entity
        ordered = sorted(
            results.values(),
            key=lambda e: (e.distance, -e.resolution.rank, e.is_test, e.path, e.symbol or ""),
        )
        return GraphQueryResult(
            target=target,
            direction=direction,
            depth=depth,
            total=len(ordered),
            results=ordered[:limit],
            warnings=self._warnings(project),
        )

    def _target(self, project: Project, path: Path, symbol: str | None) -> CodeTarget:
        absolute = path.expanduser().resolve()
        if not project.contains(absolute):
            raise InvalidInputError(f"{path} is outside project '{project.name}'")
        relative = absolute.relative_to(project.root_path).as_posix()
        if self._structure.parse_state(project.id, relative) is None:
            raise InvalidInputError(
                f"{relative} is not in the index; run `bitroot index` (or check it isn't excluded)"
            )
        if symbol is not None and not any(
            s.qualified_name == symbol for s in self._structure.symbols(project.id, relative)
        ):
            raise InvalidInputError(
                f"No symbol '{symbol}' in {relative}. "
                f"See `bitroot outline {relative}` for available names."
            )
        return CodeTarget(relative, symbol)

    def _nodes(self, graph: _Graph, target: CodeTarget) -> list[str]:
        nodes = graph.by_path.get(target.path, [])
        if target.symbol is None:
            return list(nodes)
        prefix = f"{target.path}::{target.symbol}"
        return [n for n in nodes if n == prefix or n.startswith(prefix + ".")]

    def _graph(self, project: Project) -> _Graph:
        if not self.is_current(project):
            with transaction(self._conn):
                self.rebuild(project)
        row = self._conn.execute(
            "SELECT COUNT(*), COALESCE(MAX(id), 0) FROM relationships WHERE project_id = ?",
            (project.id,),
        ).fetchone()
        fingerprint = (int(row[0]), int(row[1]))
        cached = self._cache.get(project.id)
        if cached is not None and cached.fingerprint == fingerprint:
            return cached
        graph = _build_graph(self._relationships.all(project.id))
        by_path: dict[str, list[str]] = {}
        for node in graph.nodes:
            by_path.setdefault(_split(node)[0], []).append(node)
        built = _Graph(fingerprint, graph, by_path)
        self._cache[project.id] = built
        return built

    def _warnings(self, project: Project) -> list[str]:
        warnings: list[str] = []
        stale = self._structure.issue_counts(project.id).get("stale")
        if stale:
            warnings.append(
                f"{stale} file(s) changed since they were parsed; relationships may be out of "
                "date — run `bitroot index`."
            )
        return warnings


def _build_graph(relationships: Iterable[Relationship]) -> nx.MultiDiGraph:  # type: ignore[type-arg]
    graph: nx.MultiDiGraph = nx.MultiDiGraph()  # type: ignore[type-arg]
    for rel in relationships:
        if rel.target_path is None:
            continue
        source = _node(rel.source_path, rel.source_symbol)
        target = _node(rel.target_path, rel.target_symbol)
        if source == target:
            continue
        graph.add_edge(source, target, rel=rel)
    return graph


def _bfs(
    graph: nx.MultiDiGraph,  # type: ignore[type-arg]
    start: Iterable[str],
    outgoing: bool,
    max_depth: int,
    include_inferred: bool,
) -> dict[str, list[Link]]:
    """Shortest chains of links from the start nodes; resolved links explored first."""
    paths: dict[str, list[Link]] = {node: [] for node in start}
    queue: deque[str] = deque(paths)
    edges: Callable[..., Iterable[tuple[str, str, Relationship]]] = (
        graph.out_edges if outgoing else graph.in_edges
    )
    while queue:
        node = queue.popleft()
        chain = paths[node]
        if len(chain) >= max_depth:
            continue
        candidates = sorted(
            edges(node, data="rel"), key=lambda e: (-e[2].resolution.rank, e[0], e[1])
        )
        for source, target, rel in candidates:
            if not include_inferred and rel.resolution is Resolution.INFERRED:
                continue
            neighbour = target if outgoing else source
            if neighbour in paths:
                continue
            link = Link(
                kind=rel.kind,
                resolution=rel.resolution,
                method=rel.method,
                source=source,
                target=target,
                line=rel.line,
            )
            paths[neighbour] = [*chain, link]
            queue.append(neighbour)
    return paths


def _node(path: str, symbol: str | None) -> str:
    return f"{path}::{symbol}" if symbol else path


def _split(node: str) -> tuple[str, str | None]:
    path, sep, symbol = node.partition("::")
    return (path, symbol) if sep else (path, None)


def _weakest(links: list[Link]) -> Resolution:
    return min((link.resolution for link in links), key=lambda r: r.rank)


def _better(a: RelatedEntity, b: RelatedEntity) -> bool:
    return (a.distance, -a.resolution.rank) < (b.distance, -b.resolution.rank)


def _package_name(spec: str, python: bool) -> str:
    """Top-level package: ``os.path`` → ``os``; ``@scope/pkg/sub`` → ``@scope/pkg``."""
    if python:
        return spec.split(".")[0]
    if spec.startswith("@"):
        return "/".join(spec.split("/")[:2])
    return spec.split("/")[0]


def count_by_kind(counts: dict[str, dict[str, int]]) -> Counter[str]:
    """Links per kind, excluding external/unresolved imports (for status summaries)."""
    totals: Counter[str] = Counter()
    for kind, by_resolution in counts.items():
        for resolution, n in by_resolution.items():
            if resolution in (Resolution.RESOLVED.value, Resolution.INFERRED.value):
                totals[kind] += n
    return totals
