"""Engineering memory use cases: record, read, verify, supersede and retract."""

from __future__ import annotations

import dataclasses
import hashlib
import sqlite3
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from bitroot.domain.errors import (
    InvalidInputError,
    InvalidStateError,
    MemoryNotFoundError,
)
from bitroot.domain.memory import (
    MAX_EVIDENCE,
    Anchor,
    Confidence,
    Evidence,
    Freshness,
    FreshnessFinding,
    FreshnessIssue,
    Memory,
    MemoryAction,
    MemoryDetail,
    MemoryEvent,
    MemoryKind,
    MemoryOverlap,
    MemoryStatus,
    Provenance,
    SourceType,
    capped_confidence,
    checked_evidence,
    find_overlaps,
    refuse_secrets,
)
from bitroot.domain.models import Project, new_id, utc_now
from bitroot.services.projects import ProjectService
from bitroot.services.search_index import SearchIndexer
from bitroot.storage.database import transaction
from bitroot.storage.memory import MemoryFilter, MemoryRepository
from bitroot.storage.structure import StructureRepository

# Rules an agent must not break come before background knowledge.
_RULE_ORDER = (
    MemoryKind.CONSTRAINT,
    MemoryKind.INSTRUCTION,
    MemoryKind.CONVENTION,
    MemoryKind.DECISION,
    MemoryKind.BUG,
    MemoryKind.FIX,
    MemoryKind.NOTE,
)

DEFAULT_REVIEW_AFTER = timedelta(days=180)
MAX_TITLE_CHARS = 200
MIN_ID_PREFIX = 4


@dataclass(frozen=True, slots=True)
class AnchorSpec:
    """A request to anchor a memory: a file, optionally narrowed to one symbol."""

    path: Path  # absolute, or relative to the current directory
    symbol: str | None = None


@dataclass(frozen=True, slots=True)
class NewMemory:
    kind: MemoryKind
    title: str
    body: str
    provenance: Provenance
    confidence: Confidence | None = None  # None → default for the source type
    tags: Sequence[str] = ()
    anchors: Sequence[AnchorSpec] = ()
    evidence: Sequence[Evidence] = ()  # kind and ref; checked and hashed on add


class MemoryService:
    def __init__(
        self,
        conn: sqlite3.Connection,
        projects: ProjectService,
        memories: MemoryRepository,
        structure: StructureRepository,
        clock: Callable[[], datetime] = utc_now,
        review_after: timedelta = DEFAULT_REVIEW_AFTER,
        search_indexer: SearchIndexer | None = None,
    ) -> None:
        self._conn = conn
        self._projects = projects
        self._memories = memories
        self._structure = structure
        self._clock = clock
        self._review_after = review_after
        self._search_indexer = search_indexer

    # -- commands ----------------------------------------------------------------

    def add(
        self,
        project_path: Path,
        new: NewMemory,
        supersedes: str | None = None,
        created_detail: str | None = None,
        also: Callable[[Memory], None] | None = None,
    ) -> Memory:
        """Record a memory. With ``supersedes``, it replaces an active memory atomically.
        ``also`` runs in the same transaction (approving a suggestion uses it)."""
        refuse_secrets(new.title, new.body, *new.tags)
        project = self._projects.find_project(project_path)
        title = " ".join(new.title.split())
        if not title:
            raise InvalidInputError("A memory needs a non-empty title")
        if len(title) > MAX_TITLE_CHARS:
            raise InvalidInputError(f"Title is longer than {MAX_TITLE_CHARS} characters")
        if not new.provenance.author.strip():
            raise InvalidInputError("A memory needs an author")
        anchors = self._dedupe([self._anchor(project, spec) for spec in new.anchors])
        now = self._clock()
        evidence = self._evidence(project, new.evidence, now)
        memory = Memory(
            id=new_id(),
            project_id=project.id,
            kind=new.kind,
            title=title,
            body=new.body.strip(),
            status=MemoryStatus.ACTIVE,
            confidence=capped_confidence(new.provenance.source_type, new.confidence),
            provenance=new.provenance,
            created_at=now,
            updated_at=now,
            # A human recording knowledge has, by doing so, verified it as of now.
            last_verified_at=now if new.provenance.source_type is SourceType.HUMAN else None,
            tags=sorted({t.strip().lower() for t in new.tags if t.strip()}),
            anchors=anchors,
            evidence=evidence,
        )
        with transaction(self._conn):
            previous = self._active(project, supersedes) if supersedes else None
            self._memories.add(memory)
            self._event(memory.id, MemoryAction.CREATED, new.provenance.author, now, created_detail)
            self._reindex(project, memory.id)
            if also is not None:
                also(memory)
            if previous is not None:
                self._memories.set_status(
                    previous.id, MemoryStatus.SUPERSEDED, now, superseded_by=memory.id
                )
                self._reindex(project, previous.id)
                self._event(
                    previous.id,
                    MemoryAction.SUPERSEDED,
                    new.provenance.author,
                    now,
                    f"superseded by {memory.id}",
                )
        return self._with_freshness(project, memory)

    def verify(
        self,
        project_path: Path,
        memory_id: str,
        actor: str,
        by: SourceType = SourceType.HUMAN,
        note: str | None = None,
    ) -> Memory:
        """Confirm a memory still holds, re-baselining its anchors to the current code.

        Only a human verification raises confidence to VERIFIED; an agent's check
        re-baselines anchors and records the event but leaves confidence unchanged.
        """
        project = self._projects.find_project(project_path)
        now = self._clock()
        with transaction(self._conn):
            memory = self._active(project, memory_id)
            rebased: list[Anchor] = []
            for anchor in memory.anchors:
                spec = AnchorSpec(project.root_path / anchor.path, anchor.symbol)
                try:
                    rebased.append(self._anchor(project, spec))
                except InvalidInputError as exc:
                    raise InvalidStateError(
                        f"Cannot verify: anchor {anchor.label} no longer resolves ({exc.message}). "
                        "Supersede the memory with a corrected one, or retract it."
                    ) from exc
            confidence = Confidence.VERIFIED if by is SourceType.HUMAN else memory.confidence
            self._memories.replace_anchors(memory.id, rebased)
            self._memories.mark_verified(memory.id, now, confidence)
            self._event(memory.id, MemoryAction.VERIFIED, actor, now, note)
            self._reindex(project, memory.id)
        return self.get(project_path, memory.id).memory

    def retract(self, project_path: Path, memory_id: str, actor: str, reason: str) -> Memory:
        """Withdraw a memory as wrong or irrelevant. It stays readable, with its history."""
        if not reason.strip():
            raise InvalidInputError("Retracting a memory requires a reason")
        project = self._projects.find_project(project_path)
        now = self._clock()
        with transaction(self._conn):
            memory = self._active(project, memory_id)
            self._memories.set_status(memory.id, MemoryStatus.RETRACTED, now)
            self._event(memory.id, MemoryAction.RETRACTED, actor, now, reason.strip())
            self._reindex(project, memory.id)
        return self.get(project_path, memory.id).memory

    # -- queries -----------------------------------------------------------------

    def require_active(self, project_path: Path, memory_id: str) -> Memory:
        """The active memory ``memory_id`` (a full id or unique prefix), or an error."""
        return self._active(self._projects.find_project(project_path), memory_id)

    def check_anchors(self, project_path: Path, anchors: Sequence[AnchorSpec]) -> None:
        """Raise InvalidInputError if any anchor cannot be resolved; writes nothing."""
        project = self._projects.find_project(project_path)
        for spec in anchors:
            self._anchor(project, spec)

    def check_evidence(self, project_path: Path, evidence: Sequence[Evidence]) -> list[Evidence]:
        """``evidence`` checked and normalised (kind and ref only); writes nothing."""
        project = self._projects.find_project(project_path)
        return [Evidence(e.kind, e.ref) for e in self._evidence(project, evidence, None)]

    def _evidence(
        self, project: Project, specs: Sequence[Evidence], now: datetime | None
    ) -> list[Evidence]:
        """Each item checked (ADR 0062); files must exist in the project and are hashed."""
        if len(specs) > MAX_EVIDENCE:
            raise InvalidInputError(f"A memory cites at most {MAX_EVIDENCE} pieces of evidence")
        out: list[Evidence] = []
        for spec in specs:
            e = checked_evidence(spec.kind, spec.ref)
            digest = None
            if e.path is not None:
                target = (project.root_path / e.path).resolve()
                if not project.contains(target) or not target.is_file():
                    raise InvalidInputError(
                        f"{e.kind.value} evidence '{e.path}' is not a file in project "
                        f"'{project.name}'"
                    )
                digest = hashlib.sha256(target.read_bytes()).hexdigest()
            e = Evidence(e.kind, e.ref, digest, now)
            if all((x.kind, x.ref) != (e.kind, e.ref) for x in out):
                out.append(e)
        return out

    def get(self, project_path: Path, memory_id: str) -> MemoryDetail:
        project = self._projects.find_project(project_path)
        memory = self._resolve(project, memory_id)
        return MemoryDetail(
            memory=self._with_freshness(project, memory),
            events=self._memories.events(memory.id),
        )

    def list_memories(
        self,
        project_path: Path,
        filters: MemoryFilter | None = None,
        needs_review_only: bool = False,
        anchored_to: Path | None = None,
    ) -> list[Memory]:
        """List memories, newest first. ``anchored_to`` keeps memories anchored to that
        file or to anything beneath that directory."""
        project = self._projects.find_project(project_path)
        filters = filters or MemoryFilter()
        if anchored_to is not None:
            target = anchored_to.expanduser().resolve()
            if not project.contains(target):
                raise InvalidInputError(f"{anchored_to} is outside project '{project.name}'")
            relative = target.relative_to(project.root_path).as_posix()
            if relative != ".":
                filters = dataclasses.replace(filters, path=relative)
        memories = [
            self._with_freshness(project, m) for m in self._memories.query(project.id, filters)
        ]
        if needs_review_only:
            memories = [m for m in memories if m.freshness and m.freshness.needs_review]
        return memories

    def anchored_to_paths(self, project_path: Path, paths: Iterable[str]) -> list[Memory]:
        """Active memories anchored to any of ``paths`` (relative to the project root),
        or to a directory containing one. Constraints and instructions first."""
        wanted = {p.strip("/") for p in paths if p}
        if not wanted:
            return []
        project = self._projects.find_project(project_path)
        found: list[Memory] = []
        for memory in self._memories.query(project.id, MemoryFilter()):
            for anchor in memory.anchors:
                prefix = anchor.path.rstrip("/") + "/"
                if anchor.path in wanted or any(p.startswith(prefix) for p in wanted):
                    found.append(self._with_freshness(project, memory))
                    break
        order = {kind: i for i, kind in enumerate(_RULE_ORDER)}
        found.sort(key=lambda m: (order.get(m.kind, len(order)), m.title))
        return found

    def overlaps(self, project_path: Path, memory_id: str | None = None) -> list[MemoryOverlap]:
        """Pairs of active memories that may conflict or duplicate each other (see
        ``find_overlaps``); with ``memory_id``, only pairs involving that memory."""
        project = self._projects.find_project(project_path)
        found = find_overlaps(self._memories.query(project.id, MemoryFilter()))
        if memory_id is not None:
            target = self._resolve(project, memory_id).id
            found = [o for o in found if target in (o.first, o.second)]
        return found

    def counts(self, project: Project) -> dict[str, int]:
        counts = self._memories.counts(project.id)
        active = self._memories.query(project.id, MemoryFilter())
        review = sum(1 for m in active if self.freshness(project, m).needs_review)
        if review:
            counts["needs_review"] = review
        return counts

    def freshness(self, project: Project, memory: Memory) -> Freshness:
        """Compare a memory's anchors and age with the current index."""
        now = self._clock()
        findings: list[FreshnessFinding] = []
        for anchor in memory.anchors:
            finding = self._check_anchor(project, anchor)
            if finding is not None:
                findings.append(finding)
        reference = memory.last_verified_at or memory.created_at
        if now - reference > self._review_after:
            days = (now - reference).days
            findings.append(FreshnessFinding(FreshnessIssue.AGED, f"not verified for {days} days"))
        return Freshness(findings=findings, checked_at=now)

    # -- internals ---------------------------------------------------------------

    def _check_anchor(self, project: Project, anchor: Anchor) -> FreshnessFinding | None:
        state = self._structure.parse_state(project.id, anchor.path)
        if state is None:
            return FreshnessFinding(
                FreshnessIssue.ANCHOR_MISSING, "file is no longer in the index", anchor.label
            )
        file_changed = state.content_hash != anchor.file_hash
        if anchor.symbol is None:
            if file_changed:
                return FreshnessFinding(
                    FreshnessIssue.ANCHOR_CHANGED, "file changed since verification", anchor.label
                )
            return None
        if state.status is None or state.is_stale:
            # Structure is unavailable or outdated: fall back to file-level comparison.
            if file_changed:
                return FreshnessFinding(
                    FreshnessIssue.ANCHOR_CHANGED,
                    "file changed since verification (symbol could not be re-checked)",
                    anchor.label,
                )
            return None
        hashes = self._structure.symbol_hashes(project.id, anchor.path, anchor.symbol)
        if not hashes:
            return FreshnessFinding(
                FreshnessIssue.ANCHOR_MISSING,
                "symbol no longer exists (renamed, moved or deleted)",
                anchor.label,
            )
        if anchor.symbol_hash not in hashes:
            return FreshnessFinding(
                FreshnessIssue.ANCHOR_CHANGED, "symbol changed since verification", anchor.label
            )
        return None

    def _anchor(self, project: Project, spec: AnchorSpec) -> Anchor:
        target = spec.path.expanduser().resolve()
        if not project.contains(target):
            raise InvalidInputError(f"{spec.path} is outside project '{project.name}'")
        relative = target.relative_to(project.root_path).as_posix()
        state = self._structure.parse_state(project.id, relative)
        if state is None:
            raise InvalidInputError(
                f"{relative} is not in the index. Anchors must point at indexed files — "
                "run `bitroot index` (or check it isn't excluded)."
            )
        if spec.symbol is None:
            return Anchor(relative, None, state.content_hash, None)
        if state.status is None:
            raise InvalidInputError(
                f"{relative} is not parsed (language {state.language or 'unknown'} has no "
                "parser), so it cannot be anchored to a symbol. Anchor to the file instead."
            )
        if state.is_stale:
            raise InvalidInputError(f"{relative} changed since it was parsed; run `bitroot index`")
        hashes = self._structure.symbol_hashes(project.id, relative, spec.symbol)
        if not hashes:
            raise InvalidInputError(
                f"No symbol '{spec.symbol}' in {relative}. "
                f"See `bitroot outline {relative}` for available names."
            )
        return Anchor(relative, spec.symbol, state.content_hash, hashes[0])

    @staticmethod
    def _dedupe(anchors: list[Anchor]) -> list[Anchor]:
        unique = {(a.path, a.symbol): a for a in anchors}
        return [unique[k] for k in sorted(unique, key=lambda k: (k[0], k[1] or ""))]

    def _resolve(self, project: Project, memory_id: str) -> Memory:
        memory_id = memory_id.strip().lower()
        if len(memory_id) < MIN_ID_PREFIX:
            raise InvalidInputError(f"Memory ids need at least {MIN_ID_PREFIX} characters")
        matches = self._memories.resolve_id(project.id, memory_id)
        if not matches:
            raise MemoryNotFoundError(f"No memory '{memory_id}' in project '{project.name}'")
        if len(matches) > 1:
            raise InvalidInputError(
                f"'{memory_id}' matches several memories ({', '.join(m[:8] for m in matches)}); "
                "use more characters"
            )
        memory = self._memories.get(matches[0])
        assert memory is not None  # resolved inside the same connection
        return memory

    def _active(self, project: Project, memory_id: str) -> Memory:
        memory = self._resolve(project, memory_id)
        if memory.status is not MemoryStatus.ACTIVE:
            raise InvalidStateError(f"Memory {memory.id[:8]} is {memory.status.value}, not active")
        return memory

    def _reindex(self, project: Project, memory_id: str) -> None:
        """Bring the memory's search document in line with its stored state."""
        if self._search_indexer is None:
            return
        stored = self._memories.get(memory_id)
        if stored is not None:
            self._search_indexer.refresh_memory(project, stored)

    def _with_freshness(self, project: Project, memory: Memory) -> Memory:
        if memory.status is not MemoryStatus.ACTIVE:
            return memory
        return dataclasses.replace(memory, freshness=self.freshness(project, memory))

    def _event(
        self,
        memory_id: str,
        action: MemoryAction,
        actor: str,
        at: datetime,
        detail: str | None = None,
    ) -> None:
        self._memories.add_event(MemoryEvent(memory_id, action, actor, at, detail))
