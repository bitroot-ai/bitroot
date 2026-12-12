"""Project search and context packages.

Ranking is deterministic and explainable:

    score = relevance x trust

* relevance — SQLite FTS5 BM25 over identifier-split, porter-stemmed text, with
  field weights name 8 : context 3 : body 1 : file words 1 (identifiers, comments
  and strings used anywhere in a file, so files are found by what their code says).
  Whole files score their words differently (ADR 0025): the sum of each matched
  query term's IDF among the project's files, with no length normalisation. BM25's
  normalisation divides every match by the file's vocabulary size, which buried
  large central files (a 1,200-word page component scored about a quarter of a
  small file for the same word).
* trust — multipliers, each reported on the hit:
    memory confidence: verified x1.0, asserted x0.85, inferred x0.6
    memory needs review x0.7
    code whose parse is stale (file changed since parsing) x0.8
    query coverage: hits matching only some query words, x(matched / total)
    whole-file hits x0.5 (specific symbols should outrank the files containing them)
    test code x0.8 (tests are useful context but should not outrank what they test)
"""

from __future__ import annotations

import math
import sqlite3
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from bitroot.domain.errors import InvalidInputError
from bitroot.domain.memory import (
    IMPORTED_TAG,
    Confidence,
    Memory,
    MemoryKind,
    MemoryStatus,
    find_overlaps,
    is_rules_file,
)
from bitroot.domain.models import IndexRunStatus, Project, SymbolKind, utc_now
from bitroot.domain.relationships import is_test_path
from bitroot.domain.scope import ChangeKind, rule_scope, talks_about_changes, task_kinds
from bitroot.domain.search import (
    UNANCHORED_PROCESS_RANK,
    ContextMemory,
    ContextPackage,
    ContextRelated,
    FileChanges,
    ResultKind,
    SearchHit,
    SearchResults,
    code_query,
    concern_queries,
    covered_units,
    memory_query,
    mentioned_paths,
    process_rank,
    query_terms,
    query_units,
    route_matches,
    task_terms_matched,
)
from bitroot.services.git_history import MAX_COMMIT_FILES
from bitroot.services.memory import MemoryService
from bitroot.services.memory_import import ADR_DIRS
from bitroot.services.projects import ProjectService
from bitroot.services.relationships import RelationshipService
from bitroot.services.search_index import SearchIndexer, parse_symbol_ref
from bitroot.storage.database import transaction
from bitroot.storage.git_history import GitHistoryRepository
from bitroot.storage.index import IndexRunRepository
from bitroot.storage.memory import MemoryFilter, MemoryRepository
from bitroot.storage.search import SearchRepository, SearchRow
from bitroot.storage.structure import StructureRepository

FIELD_WEIGHTS = (8.0, 3.0, 1.0, 1.0)
CONFIDENCE_FACTOR = {
    Confidence.VERIFIED: 1.0,
    Confidence.ASSERTED: 0.85,
    Confidence.INFERRED: 0.6,
}
NEEDS_REVIEW_FACTOR = 0.7
STALE_PARSE_FACTOR = 0.8
FILE_FACTOR = 0.5
TEST_FACTOR = 0.8
CANDIDATE_MULTIPLIER = 5  # rerank this many x limit BM25 candidates
MIN_CANDIDATES = 50
FILE_CANDIDATES = 300  # file candidates rescored by word IDF (ADR 0025)
MAX_LIMIT = 100
RELATED_SOURCES = 3  # top symbol hits whose tests and users are added to a context package
RELATED_PER_SOURCE = 3
ALL_KINDS = (ResultKind.SYMBOL, ResultKind.FILE, ResultKind.MEMORY)


def match_expression(terms: Sequence[str]) -> str:
    """FTS5 query: any term may match (BM25 rewards matching more of them).

    Terms of 3+ characters match as prefixes, so "auth" finds "authenticate".
    Terms are alphanumeric (from ``query_terms``), so quoting is always safe.
    """
    return " OR ".join(f'"{t}"*' if len(t) >= 3 else f'"{t}"' for t in terms)


RECENT_COMMITS = 2  # per file in a context package
# Recent activity (ADR 0020): code in files changed often lately is boosted by up to
# ACTIVITY_WEIGHT, scaled by log(1 + commits) relative to the busiest file.
ACTIVITY_WEIGHT = 0.5
ACTIVITY_WINDOW = 300  # newest non-bulk commits considered
# Memory ranking for briefings (ADR 0031). A memory's score is the sum of how well
# its text matches the task (relative to the best match) and how close its anchors
# are to the code the task is about (relative to the best code hit). Memories below
# MEMORY_FLOOR are left out rather than filling the remaining slots. ADR 0039: a rule
# that shares no words with the task counts its anchor at ANCHOR_ONLY_WEIGHT, so the
# other rules on a file the task touches do not crowd out rules that match the task
# on a module that file imports.
MEMORY_CANDIDATES = 30  # text candidates considered
ANCHOR_WEIGHT = 0.8  # anchored to the task's code, at that code's relative score
ANCHOR_ONLY_WEIGHT = 0.5  # the same, for a memory that shares no words with the task
ANCHOR_SOURCES = 8  # symbol and file hits each, from the cleaned query
MEMORIES_PER_FILE = 3  # memories anchored to any one file
DEPENDENCY_FACTOR = 0.6  # anchored to a module that code imports
DEPENDENCY_SOURCES = 5  # top files whose direct dependencies are considered
MEMORY_FLOOR = 0.3
# ADR 0041, 0047: rules about every change (domain/scope.py) follow the ranked rules,
# up to this many and at most the limit less two; then rules about the kinds of change
# the task involves, up to KIND_SLOTS and at most half the limit. SCOPE_PATHS: the
# task's most central files, which also say what kinds of change it involves.
EVERY_SLOTS = 6
KIND_SLOTS = 4
SCOPE_PATHS = 3
# Relevant high-severity rules taken before the per-file cap and the limit can drop
# them, at most this share of the limit (ADR 0043).
HIGH_SEVERITY_SHARE = 2
# The other high-severity rules on code the task reaches, listed by title after the
# rest (ADR 0044): the ranking cannot tell which of them apply, the agent can.
HIGH_TITLES = 8
HIGH_TITLE_REASON = "high severity, on code this task reaches"
PROCESS_KINDS = (MemoryKind.CONVENTION, MemoryKind.CONSTRAINT, MemoryKind.INSTRUCTION)
PROCESS_REASON = "applies to changes in general"
# ADR 0036: one more memory search per engineering concern the task implies
# (domain/search.py `concern_queries`), worth at most CONCERN_WEIGHT of a direct match.
CONCERN_WEIGHT = 0.6
# ADR 0066: imported decision records (docs/adr and the like) take at most this share
# of the rule slots while other rules qualify, so a team's few hand-written rules are
# not crowded out by dozens of long documents that match on everyday words.
RECORD_SHARE = 2


class SearchService:
    def __init__(
        self,
        conn: sqlite3.Connection,
        projects: ProjectService,
        search: SearchRepository,
        indexer: SearchIndexer,
        structure: StructureRepository,
        memories: MemoryRepository,
        memory_service: MemoryService,
        runs: IndexRunRepository,
        relationships: RelationshipService | None = None,
        clock: Callable[[], datetime] = utc_now,
        git_history: GitHistoryRepository | None = None,
    ) -> None:
        self._conn = conn
        self._projects = projects
        self._search = search
        self._indexer = indexer
        self._structure = structure
        self._memories = memories
        self._memory_service = memory_service
        self._runs = runs
        self._relationships = relationships
        self._clock = clock
        self._git_history = git_history
        self._as_of: str | None = None
        self.activity_weight = ACTIVITY_WEIGHT

    @contextmanager
    def history_as_of(self, commit: str | None) -> Iterator[None]:
        """Rank with only the git history older than ``commit``: what was known just
        before it. For evaluation against past commits; not thread-safe."""
        previous, self._as_of = self._as_of, commit
        try:
            yield
        finally:
            self._as_of = previous

    def _activity(self, project: Project) -> tuple[dict[str, int], float]:
        if self._git_history is None or self.activity_weight <= 0:
            return {}, 0.0
        counts = self._git_history.activity(
            project.id, ACTIVITY_WINDOW, MAX_COMMIT_FILES, before=self._as_of
        )
        busiest = max(counts.values(), default=0)
        return counts, math.log1p(busiest)

    def search(
        self,
        project_path: Path,
        query: str,
        kinds: Sequence[ResultKind] = ALL_KINDS,
        limit: int = 10,
    ) -> SearchResults:
        project = self._projects.find_project(project_path)
        return self._search_project(project, query, kinds, limit)

    def context(
        self,
        project_path: Path,
        task: str,
        max_code: int = 8,
        max_files: int = 5,
        max_memories: int = 8,
        max_related: int = 6,
        max_routes: int = 5,
        max_history_files: int = 3,
    ) -> ContextPackage:
        """Assemble what an agent should know before working on ``task``.

        A limit of 0 leaves that section out.
        """
        if not query_terms(task):
            raise InvalidInputError(f"'{task}' contains no searchable words")
        project = self._projects.find_project(project_path)

        query = code_query(task)

        def top(kind: ResultKind, limit: int) -> list[SearchHit]:
            return self._search_project(project, query, [kind], limit).hits if limit else []

        # Constants are searchable but not briefed: as pointers they cost held-out tasks
        # their only right file (ADR 0089).
        code = (
            [
                h
                for h in top(ResultKind.SYMBOL, min(max_code * 3, MAX_LIMIT))
                if h.symbol_kind != SymbolKind.CONSTANT.value
            ][:max_code]
            if max_code
            else []
        )
        files = top(ResultKind.FILE, max_files)
        memories = (
            self._briefing_memories(project, task, [*code, *files], max_memories)
            if max_memories
            else []
        )

        related = self._related(project, code, max_related)
        routes = route_matches(
            query_units(task),
            self._structure.routes(project.id) if max_routes else [],
            max_routes,
        )

        last_success = self._runs.latest(project.id, IndexRunStatus.SUCCEEDED)
        warnings: list[str] = []
        if last_success is None:
            warnings.append("Project has never been indexed: run `bitroot index` first.")
        issues = self._structure.issue_counts(project.id)
        if issues.get("stale"):
            warnings.append(
                f"{issues['stale']} file(s) changed since they were parsed; run `bitroot index`."
            )
        review = [m for m in memories if m.memory.freshness and m.memory.freshness.needs_review]
        if review:
            warnings.append(
                f"{len(review)} included memor{'y' if len(review) == 1 else 'ies'} need review: "
                "the code they describe changed or they have not been verified recently."
            )
        included = [m.memory for m in memories]
        for overlap in find_overlaps(included):
            titles = {m.id: m.title for m in included}
            warnings.append(
                f"Compare '{titles[overlap.first]}' with '{titles[overlap.second]}': "
                f"{overlap.detail}. They may disagree or repeat each other."
            )
        return ContextPackage(
            task=task,
            project_name=project.name,
            root_path=str(project.root_path),
            generated_at=self._clock(),
            indexed_at=last_success.started_at if last_success else None,
            memories=memories,
            code=code,
            files=files,
            related=related,
            warnings=warnings,
            routes=routes,
            recent_changes=self._recent_changes(project, code, max_history_files),
        )

    # -- internals ---------------------------------------------------------------

    def _briefing_memories(
        self, project: Project, task: str, hits: list[SearchHit], limit: int
    ) -> list[ContextMemory]:
        """The memories a task needs, ranked by text match and by anchors (ADR 0031).

        Text matching ignores file paths and generic working words ("add", "edit",
        "code"), which otherwise match unrelated rules once there are hundreds.
        Anchors count for the files the task names, the code it finds and, at a
        discount, the modules that code imports directly (resolved links only).
        """
        query = memory_query(task)
        searchable = bool(query_terms(query))
        found: dict[str, Memory] = {}
        matched = (
            self._search_project(project, query, [ResultKind.MEMORY], MEMORY_CANDIDATES).hits
            if searchable
            else []
        )
        for hit in matched:
            if hit.memory:
                found[hit.memory.id] = hit.memory

        # How central each file is to the task, 0..1, from the briefing's code hits and
        # from searches with the cleaned query (whose terms are not used up by
        # instructions such as "You are working in this repository").
        weights: dict[str, float] = {}
        lists = [hits]
        if searchable:
            for kind in (ResultKind.SYMBOL, ResultKind.FILE):
                lists.append(self._search_project(project, query, [kind], ANCHOR_SOURCES).hits)
        for listed in lists:
            # A rules file matching the task's words says nothing about which of its
            # sections apply (ADR 0048).
            listed = [h for h in listed if h.path and not is_rules_file(h.path)]
            best_hit = max((h.score for h in listed), default=0.0)
            for hit in listed:
                if hit.path and best_hit > 0:
                    weights[hit.path] = max(weights.get(hit.path, 0.0), hit.score / best_hit)
        for path in self._resolve_mentioned(project, task):
            weights[path] = 1.0
        central = sorted(weights.items(), key=lambda item: (-item[1], item[0]))[:SCOPE_PATHS]
        kinds = task_kinds(task, [path for path, _ in central])
        why = {path: path for path in weights}
        if self._relationships is not None:
            top = sorted(weights.items(), key=lambda item: (-item[1], item[0]))
            for source, weight in top[:DEPENDENCY_SOURCES]:
                result = self._relationships.dependencies(
                    project.root_path, project.root_path / source, include_inferred=False
                )
                for entity in result.results:
                    value = weight * DEPENDENCY_FACTOR
                    if not entity.is_test and value > weights.get(entity.path, 0.0):
                        weights[entity.path] = value
                        why[entity.path] = f"{entity.path}, which {source} uses"

        anchored: dict[str, tuple[float, str, str]] = {}  # memory id -> weight, path, why
        for path, weight in weights.items():
            for memory in self._memories.query(project.id, MemoryFilter(path=path)):
                if weight > anchored.get(memory.id, (0.0, "", ""))[0]:
                    label = next((a.label for a in memory.anchors if a.path == path), path)
                    anchored[memory.id] = (weight, path, why[path].replace(path, label, 1))
                    found.setdefault(memory.id, memory)

        text = self._text_scores(query, matched, set(anchored))
        implied_by: dict[str, str] = {}  # memory id -> the concern it matched through
        for concern in concern_queries(task):
            implied = self._search_project(
                project, concern, [ResultKind.MEMORY], MEMORY_CANDIDATES
            ).hits
            for hit in implied:
                if hit.memory:
                    found.setdefault(hit.memory.id, hit.memory)
            for memory_id, value in self._text_scores(concern, implied, set(anchored)).items():
                if CONCERN_WEIGHT * value > text.get(memory_id, 0.0):
                    text[memory_id] = CONCERN_WEIGHT * value
                    implied_by[memory_id] = concern.split()[0]
        scored: list[tuple[float, float, str, ContextMemory]] = []
        for memory_id, memory in found.items():
            by_text = text.get(memory_id, 0.0)
            weight, _, reason = anchored.get(memory_id, (0.0, "", ""))
            score = by_text + (ANCHOR_WEIGHT if by_text > 0 else ANCHOR_ONLY_WEIGHT) * weight
            if score < MEMORY_FLOOR:
                continue
            if by_text >= ANCHOR_WEIGHT * weight and memory_id in implied_by:
                why_included = f"the task involves {implied_by[memory_id]}"
            elif by_text >= ANCHOR_WEIGHT * weight:
                why_included = "matched the task"
            else:
                why_included = f"anchored to {reason}"
                memory = self._with_freshness(project, memory)
            scored.append((score, by_text, memory.title, ContextMemory(memory, why_included)))
        # Ties (rules on the same imported module) go to the better text match, then
        # by title, so a briefing does not depend on random memory ids.
        scored.sort(key=lambda item: (-item[0], -item[1], item[2]))
        # Relevant high-severity rules first (ADR 0043): the per-file cap and the limit
        # must not drop them, up to half the limit, so they cannot fill the briefing.
        high = [item for *_, item in scored if item.memory.high_severity]
        chosen: list[ContextMemory] = high[: limit // HIGH_SEVERITY_SHARE]
        taken = {c.memory.id for c in chosen}
        per_file: dict[str, int] = {}
        for item in chosen:
            for f in {a.path for a in item.memory.anchors if a.path}:
                per_file[f] = per_file.get(f, 0) + 1
        # Then no more than a few rules about any one file, so one module's rules cannot
        # crowd out the rest, and no more than a share of imported decision records
        # while other rules wait (ADR 0066); records held back fill any slots left.
        records = sum(1 for c in chosen if _is_record(c.memory))
        held: list[ContextMemory] = []
        for *_, item in scored:
            if len(chosen) >= limit:
                break
            if item.memory.id in taken:
                continue
            files = {a.path for a in item.memory.anchors if a.path}
            if any(per_file.get(f, 0) >= MEMORIES_PER_FILE for f in files):
                continue
            if _is_record(item.memory):
                if records >= limit // RECORD_SHARE:
                    held.append(item)
                    continue
                records += 1
            for f in files:
                per_file[f] = per_file.get(f, 0) + 1
            chosen.append(item)
        chosen += held[: max(0, limit - len(chosen))]
        scores = {item.memory.id: score for score, _, _, item in scored}
        process = self._scoped_rules(
            project, {c.memory.id for c in chosen}, text, scores, kinds, limit
        )
        shown = {c.memory.id for c in chosen} | {p.memory.id for p in process}
        titles = [
            ContextMemory(item.memory, HIGH_TITLE_REASON)
            for *_, item in scored
            if item.memory.high_severity
            and item.memory.id in anchored
            and item.memory.id not in shown
        ][:HIGH_TITLES]
        return chosen + process + titles

    def _scoped_rules(
        self,
        project: Project,
        chosen: set[str],
        text: dict[str, float],
        scores: dict[str, float],
        kinds: frozenset[ChangeKind],
        limit: int,
    ) -> list[ContextMemory]:
        """Rules about every change, then rules about the kinds of change the task
        involves, that the ranking did not pick (ADR 0041, 0047).

        Neither kind usually shares words with a task or sits on its code, yet they apply:
        tests and the changelog for every change, a migration for a database change.
        Rules about every change are ordered by text match, then test setup, changelog,
        build or CI, no anchor; rules about kinds of change by their score, then title.
        A rule whose title names a kind of change the task does not involve ("Docker
        image changes …") is neither.
        """
        every_slots = max(0, min(EVERY_SLOTS, limit - 2))
        kind_slots = max(0, min(KIND_SLOTS, limit // 2))
        if not every_slots and not kind_slots:
            return []
        every: list[tuple[float, int, str, Memory]] = []
        by_kind: list[tuple[float, str, Memory, str]] = []
        for memory in self._memories.query(project.id, MemoryFilter(kinds=PROCESS_KINDS)):
            if memory.id in chosen:
                continue
            paths = [a.path for a in memory.anchors if a.path]
            rank = process_rank(paths)
            about_changes = rank is not None
            only_rules_file = all(map(is_rules_file, paths)) and (
                bool(paths) or IMPORTED_TAG in memory.tags
            )
            if about_changes and only_rules_file:
                # A rules-file section that names no project file (ADR 0048): about every
                # change only if it talks about how changes are made; else ranked by text.
                about_changes = talks_about_changes(memory.title, memory.body)
            scope = rule_scope(memory.title, memory.tags, about_changes=about_changes)
            if scope.every:
                order = UNANCHORED_PROCESS_RANK + 1 if rank is None else rank
                every.append((-text.get(memory.id, 0.0), order, memory.title, memory))
            elif scope.applies_to(kinds):
                reason = f"applies to {scope.describe()}"
                by_kind.append((-scores.get(memory.id, 0.0), memory.title, memory, reason))
        every.sort(key=lambda item: item[:3])
        by_kind.sort(key=lambda item: item[:2])
        return [ContextMemory(m, PROCESS_REASON) for *_, m in every[:every_slots]] + [
            ContextMemory(m, reason) for *_, m, reason in by_kind[:kind_slots]
        ]

    def _text_scores(
        self, query: str, matched: list[SearchHit], on_task: set[str]
    ) -> dict[str, float]:
        """Text relevance of memory hits, 0..1 relative to the best.

        The search's "matched k of n words" factor is undone: one distinctive word
        ("timestamp") is reason enough for a rule, and BM25's IDF already weighs it.
        Rules anchored away from the task that match the same words as other such
        rules share their score: when twenty modules each have "X quantities are
        whole numbers", text alone cannot tell which one applies. The same holds for
        rules with no anchor, such as imported ones (QA-7: 300 "never call serviceN"
        rules matched by "service" and "handlers" alone).
        """
        units = query_units(query)
        relevance: dict[str, float] = {}
        groups: dict[frozenset[str], list[str]] = {}
        for hit in matched:
            if hit.memory is None:
                continue
            covered = min(max(covered_units(units, hit.matched), 1), len(units))
            relevance[hit.memory.id] = hit.score * len(units) / covered
            if hit.memory.id not in on_task:
                groups.setdefault(task_terms_matched(units, hit.matched), []).append(hit.memory.id)
        for members in groups.values():
            for memory_id in members:
                relevance[memory_id] /= len(members)
        best = max(relevance.values(), default=0.0)
        return {key: value / best for key, value in relevance.items()} if best > 0 else {}

    def _resolve_mentioned(self, project: Project, task: str) -> list[str]:
        """Project files the task names, written in full or by their last parts."""
        mentioned = mentioned_paths(task)
        if not mentioned:
            return []
        known = self._structure.parse_states(project.id)
        resolved: list[str] = []
        for name in mentioned:
            if name in known:
                resolved.append(name)
                continue
            matches = [path for path in known if path.endswith("/" + name)]
            if len(matches) == 1:  # ambiguous short names are left out
                resolved.append(matches[0])
        return resolved

    def _recent_changes(
        self, project: Project, code: list[SearchHit], files: int
    ) -> list[FileChanges]:
        """Why the top files last changed, from commit subjects. Bulk commits are left
        out: "format everything" says nothing about a file."""
        if self._git_history is None or files <= 0:
            return []
        found: list[FileChanges] = []
        for path in dict.fromkeys(h.path for h in code if h.path):
            commits = self._git_history.file_commits(
                project.id, path, RECENT_COMMITS, max_files=MAX_COMMIT_FILES
            )
            if commits:
                found.append(FileChanges(path, commits))
            if len(found) >= files:
                break
        return found

    def _related(self, project: Project, code: list[SearchHit], limit: int) -> list[ContextRelated]:
        """Tests and direct users of the top symbols, from the relationship graph."""
        if self._relationships is None or limit == 0 or not code:
            return []
        seen = {f"{h.path}::{h.title}" for h in code}
        tests: list[ContextRelated] = []
        users: list[ContextRelated] = []
        for hit in code[:RELATED_SOURCES]:
            if hit.path is None:
                continue
            target = project.root_path / hit.path
            for direction, bucket in (("tests", tests), ("dependents", users)):
                query = (
                    self._relationships.tests_for
                    if direction == "tests"
                    else self._relationships.dependents
                )
                result = query(project.root_path, target, hit.title, limit=RELATED_PER_SOURCE * 2)
                with_symbols = {e.path for e in result.results if e.symbol}
                entities = [e for e in result.results if e.symbol or e.path not in with_symbols]
                for entity in entities[:RELATED_PER_SOURCE]:
                    if entity.label in seen or (direction == "dependents" and entity.is_test):
                        continue
                    seen.add(entity.label)
                    link = entity.via[-1]
                    verb = "tests" if direction == "tests" else "uses"
                    hops = f" ({entity.distance} hops)" if entity.distance > 1 else ""
                    bucket.append(
                        ContextRelated(
                            path=entity.path,
                            symbol=entity.symbol,
                            reason=f"{verb} {hit.title}{hops}: {link.kind.value} "
                            f"({entity.resolution.value}, {link.method})",
                            resolution=entity.resolution,
                            is_test=entity.is_test,
                        )
                    )
        # Interleave so neither tests nor users crowd out the other.
        merged: list[ContextRelated] = []
        for pair in zip(tests, users, strict=False):
            merged.extend(pair)
        merged.extend(tests[len(users) :] or users[len(tests) :])
        return merged[:limit]

    def _search_project(
        self, project: Project, query: str, kinds: Sequence[ResultKind], limit: int
    ) -> SearchResults:
        if not 1 <= limit <= MAX_LIMIT:
            raise InvalidInputError(f"limit must be between 1 and {MAX_LIMIT}")
        terms = query_terms(query)
        if not terms:
            raise InvalidInputError(f"'{query}' contains no searchable words")
        if not self._indexer.is_current(project):
            with transaction(self._conn):
                self._indexer.rebuild(project)

        match = match_expression(terms)
        pool = max(limit * CANDIDATE_MULTIPLIER, MIN_CANDIDATES)
        others = [k for k in kinds if k is not ResultKind.FILE]
        rows = self._search.search(project.id, match, others, pool, FIELD_WEIGHTS) if others else []
        word_scores: dict[str, float] = {}
        if ResultKind.FILE in kinds:
            rows += self._search.search(
                project.id, match, [ResultKind.FILE], max(pool, FILE_CANDIDATES), FIELD_WEIGHTS
            )
            word_scores = self._file_word_scores(project, terms)
        stale_paths = self._stale_paths(project, rows)
        units = query_units(query)
        activity = self._activity(project) if kinds != [ResultKind.MEMORY] else ({}, 0.0)
        hits = [
            h
            for row in rows
            if (h := self._hydrate(project, row, stale_paths, units, activity, word_scores))
            is not None
        ]
        hits.sort(key=lambda h: (-h.score, h.ref))
        return SearchResults(query=query, terms=terms, hits=hits[:limit])

    def _file_word_scores(self, project: Project, terms: Sequence[str]) -> dict[str, float]:
        """Per file: the summed IDF of the query terms its words use (ADR 0025)."""
        total, matches = self._search.file_word_matches(project.id, terms)
        scores: dict[str, float] = {}
        for refs in matches.values():
            if not refs:
                continue
            idf = math.log(1 + (total - len(refs) + 0.5) / (len(refs) + 0.5))
            for ref in refs:
                scores[ref] = scores.get(ref, 0.0) + idf
        return scores

    def _stale_paths(self, project: Project, rows: list[SearchRow]) -> set[str]:
        stale: set[str] = set()
        for path in {r.path for r in rows if r.path}:
            state = self._structure.parse_state(project.id, path)
            if state is not None and state.is_stale:
                stale.add(path)
        return stale

    def _hydrate(
        self,
        project: Project,
        row: SearchRow,
        stale: set[str],
        units: list[list[str]],
        activity: tuple[dict[str, int], float] = ({}, 0.0),
        word_scores: dict[str, float] | None = None,
    ) -> SearchHit | None:
        relevance = -row.bm25  # bm25() is negative; flip so higher is better
        if row.kind is ResultKind.FILE and word_scores is not None:
            relevance = -row.bm25_text + word_scores.get(row.ref, 0.0)
        factor = 1.0
        adjustments: list[str] = []

        def apply(value: float, reason: str) -> None:
            nonlocal factor
            factor *= value
            adjustments.append(f"x{value:.3g} {reason}")

        if len(units) > 1:
            covered = covered_units(units, row.matched)
            if covered < len(units):
                apply(max(covered, 1) / len(units), f"matched {covered} of {len(units)} words")

        if row.kind is ResultKind.MEMORY:
            memory = self._memories.get(row.ref)
            if memory is None or memory.status is not MemoryStatus.ACTIVE:
                return None  # index lagging behind a status change; never surface it
            memory = self._with_freshness(project, memory)
            confidence = CONFIDENCE_FACTOR[memory.confidence]
            if confidence != 1.0:
                apply(confidence, f"{memory.confidence.value} memory")
            if memory.freshness and memory.freshness.needs_review:
                apply(NEEDS_REVIEW_FACTOR, "memory needs review")
            return SearchHit(
                kind=row.kind,
                ref=row.ref,
                score=round(relevance * factor, 6),
                title=memory.title,
                memory=memory,
                matched=row.matched,
                adjustments=adjustments,
            )

        if row.path in stale:
            apply(STALE_PARSE_FACTOR, "file changed since it was parsed")
        if row.path is not None and is_test_path(row.path):
            apply(TEST_FACTOR, "test code")
        counts, scale = activity
        changes = counts.get(row.path or row.ref, 0)
        if changes and scale > 0:
            apply(
                1 + self.activity_weight * math.log1p(changes) / scale,
                f"changed in {changes} recent commit(s)",
            )
        if row.kind is ResultKind.FILE:
            apply(FILE_FACTOR, "whole-file match")
            state = self._structure.parse_state(project.id, row.ref)
            return SearchHit(
                kind=row.kind,
                ref=row.ref,
                score=round(relevance * factor, 6),
                title=row.ref,
                path=row.ref,
                language=state.language if state else None,
                matched=row.matched,
                adjustments=adjustments,
            )

        path, qualified_name, line = parse_symbol_ref(row.ref)
        symbol = self._structure.find_symbol(project.id, path, qualified_name, line)
        if symbol is None:
            return None
        return SearchHit(
            kind=row.kind,
            ref=row.ref,
            score=round(relevance * factor, 6),
            title=symbol.qualified_name,
            path=path,
            start_line=symbol.start_line,
            end_line=symbol.end_line,
            symbol_kind=symbol.kind.value,
            signature=symbol.signature,
            doc=symbol.doc,
            matched=row.matched,
            adjustments=adjustments,
        )

    def _with_freshness(self, project: Project, memory: Memory) -> Memory:
        return replace(memory, freshness=self._memory_service.freshness(project, memory))


def render_markdown(package: ContextPackage) -> str:
    """A compact, agent-readable rendering of a context package."""
    out: list[str] = [f"# Context: {package.task}", ""]
    indexed = package.indexed_at.isoformat(timespec="seconds") if package.indexed_at else "never"
    out.append(f"Project `{package.project_name}` at `{package.root_path}` — indexed {indexed}.")
    for warning in package.warnings:
        out.append(f"> Warning: {warning}")
    out.append("")

    out.append("## Engineering memory")
    if not package.memories:
        out.append("_No recorded memories are relevant._")
    for item in package.memories:
        m = item.memory
        out.append(
            f"- **{m.title}** — {m.kind.value}, {m.confidence.value}, `{m.id[:8]}` ({item.reason})"
        )
        if m.freshness and m.freshness.needs_review:
            reasons = "; ".join(
                f"{f.anchor + ': ' if f.anchor else ''}{f.detail}" for f in m.freshness.findings
            )
            out.append(f"  - Needs review: {reasons}")
        for line in m.body.splitlines()[:6]:
            out.append(f"  {line}" if line.strip() else "")
    out.append("")

    out.append("## Relevant code")
    if not package.code:
        out.append("_No matching symbols._")
    by_path: dict[str, list[SearchHit]] = {}
    for hit in package.code:
        by_path.setdefault(hit.path or "", []).append(hit)
    for path, hits in by_path.items():
        out.append(f"- `{path}`")
        for hit in hits:
            doc = f" — {hit.doc}" if hit.doc else ""
            out.append(
                f"  - L{hit.start_line}-{hit.end_line} {hit.symbol_kind} `{hit.signature}`{doc}"
            )
    out.append("")

    if package.related:
        out.append("## Related code (relationship graph)")
        for related in package.related:
            out.append(f"- `{related.label}` — {related.reason}")
        out.append("")

    if package.routes:
        out.append("## HTTP endpoints (declared in code)")
        for r in package.routes:
            handler = f" → `{r.handler}`" if r.handler else ""
            out.append(f"- `{r.method} {r.route}`{handler} — `{r.path}:{r.line}`")
        out.append("")

    if package.recent_changes:
        out.append("## Recent changes (git)")
        for change in package.recent_changes:
            out.append(f"- `{change.path}`")
            for c in change.commits:
                out.append(f"  - {c.committed_at.date().isoformat()} `{c.sha[:10]}` {c.subject}")
        out.append("")

    out.append("## Relevant files")
    if not package.files:
        out.append("_No matching files._")
    for hit in package.files:
        shown = hit.matched[:6] + (["…"] if len(hit.matched) > 6 else [])
        matched = f" (matched: {', '.join(shown)})" if hit.matched else ""
        out.append(f"- `{hit.path}`{matched}")
    if package.query_id:
        out.append("")
        out.append(f"_Context id `{package.query_id[:12]}`: rate whether it helped._")
    return "\n".join(out).rstrip() + "\n"


def _is_record(memory: Memory) -> bool:
    """An imported architecture decision record: a decision from `bitroot memory
    import` anchored only to a file in an ADR folder."""
    paths = [a.path for a in memory.anchors if a.path]
    return (
        IMPORTED_TAG in memory.tags
        and memory.kind is MemoryKind.DECISION
        and bool(paths)
        and all(any(p.startswith(d + "/") for d in ADR_DIRS) for p in paths)
    )
