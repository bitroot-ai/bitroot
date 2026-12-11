"""Agents suggest memories; people decide what becomes engineering knowledge (ADR 0034).

An agent's memory is stored as a *suggestion* unless the project's policy lets that
kind be recorded directly. Suggestions are kept apart from memories, so search,
briefings and retrieval never see them. A person approves one (it becomes a memory
with the agent's provenance and `asserted` confidence; `verify` is a separate,
explicit step) or rejects it with a reason. Nothing is deleted: decisions are kept
with who made them and when.

The policy is per project and per memory kind, and only people change it (CLI and
HTTP API; never MCP). The default for every kind is review.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from bitroot.domain.errors import (
    InvalidInputError,
    InvalidStateError,
    MemoryNotFoundError,
)
from bitroot.domain.memory import (
    ALL_KINDS,
    Memory,
    MemoryKind,
    MemoryPolicy,
    MemorySuggestion,
    RecordingMode,
    SourceType,
    SuggestedAnchor,
    SuggestionStatus,
    refuse_secrets,
)
from bitroot.domain.models import Project, new_id, utc_now
from bitroot.services.memory import (
    MAX_TITLE_CHARS,
    MIN_ID_PREFIX,
    AnchorSpec,
    MemoryService,
    NewMemory,
)
from bitroot.services.projects import ProjectService
from bitroot.storage.database import transaction
from bitroot.storage.memory import MemoryFilter
from bitroot.storage.suggestions import SuggestionRepository


@dataclass(frozen=True, slots=True)
class Submission:
    """What happened to something an agent asked to record."""

    outcome: str  # recorded, suggested, already_suggested, already_known
    memory: Memory | None = None
    suggestion: MemorySuggestion | None = None


@dataclass(frozen=True, slots=True)
class Approval:
    suggestion: MemorySuggestion
    memory: Memory


def _key(kind: MemoryKind, title: str, body: str) -> tuple[MemoryKind, str, str]:
    return kind, " ".join(title.split()), body.strip()


class MemoryReviewService:
    def __init__(
        self,
        conn: sqlite3.Connection,
        projects: ProjectService,
        memory: MemoryService,
        suggestions: SuggestionRepository,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._conn = conn
        self._projects = projects
        self._memory = memory
        self._suggestions = suggestions
        self._clock = clock

    # -- policy --------------------------------------------------------------------

    def policy(self, project_path: Path) -> MemoryPolicy:
        return self._suggestions.policy(self._projects.find_project(project_path).id)

    def set_policy(
        self,
        project_path: Path,
        mode: RecordingMode,
        actor: str,
        kinds: Sequence[MemoryKind] = (),
    ) -> MemoryPolicy:
        """Set the mode for ``kinds``, or the project's default when none are given."""
        if not actor.strip():
            raise InvalidInputError("Changing the memory policy needs an actor")
        project = self._projects.find_project(project_path)
        now = self._clock()
        with transaction(self._conn):
            for kind in [k.value for k in kinds] or [ALL_KINDS]:
                self._suggestions.set_policy(project.id, kind, mode, actor.strip(), now)
        return self._suggestions.policy(project.id)

    # -- agents --------------------------------------------------------------------

    def submit(
        self, project_path: Path, new: NewMemory, supersedes: str | None = None
    ) -> Submission:
        """Record ``new`` if its source and the policy allow it; else keep it as a
        suggestion for a person. A person's own memory is always recorded."""
        refuse_secrets(new.title, new.body, *new.tags)
        project = self._projects.find_project(project_path)
        source = new.provenance.source_type
        key = _key(new.kind, " ".join(new.title.split()), new.body)
        if source is not SourceType.HUMAN:  # e.g. two agents recording the same thing
            known = self._known(project_path, key)
            if known is not None:
                return Submission("already_known", memory=known)
        # What BitRoot observes itself always waits for a person (ADR 0063).
        if source is SourceType.HUMAN or (
            source is not SourceType.SYSTEM
            and self._suggestions.policy(project.id).mode(new.kind) is RecordingMode.RECORD
        ):
            return Submission(
                "recorded", memory=self._memory.add(project_path, new, supersedes=supersedes)
            )
        title = " ".join(new.title.split())
        if not title:
            raise InvalidInputError("A memory needs a non-empty title")
        if len(title) > MAX_TITLE_CHARS:
            raise InvalidInputError(f"Title is longer than {MAX_TITLE_CHARS} characters")
        if not new.provenance.author.strip():
            raise InvalidInputError("A memory needs an author")
        self._memory.check_anchors(project_path, new.anchors)
        evidence = self._memory.check_evidence(project_path, new.evidence)
        replaced = self._memory.require_active(project_path, supersedes).id if supersedes else None
        for pending in self._suggestions.query(project.id):
            if _key(pending.kind, pending.title, pending.body) == key:
                return Submission("already_suggested", suggestion=pending)
        suggestion = MemorySuggestion(
            id=new_id(),
            project_id=project.id,
            kind=new.kind,
            title=title,
            body=new.body.strip(),
            provenance=new.provenance,
            status=SuggestionStatus.PENDING,
            suggested_at=self._clock(),
            tags=sorted({t.strip().lower() for t in new.tags if t.strip()}),
            anchors=self._anchors(project, new.anchors),
            supersedes=replaced,
            evidence=evidence,
        )
        with transaction(self._conn):
            self._suggestions.add(suggestion)
        return Submission("suggested", suggestion=suggestion)

    def _known(self, project_path: Path, key: tuple[MemoryKind, str, str]) -> Memory | None:
        """An active memory with the same kind, title and body, if there is one."""
        for memory in self._memory.list_memories(project_path, MemoryFilter(kinds=[key[0]])):
            if _key(memory.kind, memory.title, memory.body) == key:
                return memory
        return None

    # -- people --------------------------------------------------------------------

    def list_suggestions(
        self,
        project_path: Path,
        statuses: Sequence[SuggestionStatus] = (SuggestionStatus.PENDING,),
    ) -> list[MemorySuggestion]:
        return self._suggestions.query(self._projects.find_project(project_path).id, statuses)

    def pending_count(self, project: Project) -> int:
        return self._suggestions.count_pending(project.id)

    def get(self, project_path: Path, suggestion_id: str) -> MemorySuggestion:
        return self._resolve(self._projects.find_project(project_path), suggestion_id)

    def approve(
        self,
        project_path: Path,
        suggestion_id: str,
        actor: str,
        verify: bool = False,
        note: str | None = None,
    ) -> Approval:
        """Turn a pending suggestion into a memory. It keeps the agent's provenance and
        `asserted` confidence; with ``verify`` the person also verifies it."""
        if not actor.strip():
            raise InvalidInputError("Approving needs an actor")
        project = self._projects.find_project(project_path)
        suggestion = self._pending(project, suggestion_id)
        new = NewMemory(
            kind=suggestion.kind,
            title=suggestion.title,
            body=suggestion.body,
            provenance=suggestion.provenance,
            tags=suggestion.tags,
            anchors=[AnchorSpec(project.root_path / a.path, a.symbol) for a in suggestion.anchors],
            evidence=suggestion.evidence,
        )
        now = self._clock()

        def decide(memory: Memory) -> None:  # in add's transaction: both or neither
            if not self._suggestions.decide(
                suggestion.id, SuggestionStatus.APPROVED, now, actor.strip(), note, memory.id
            ):
                raise InvalidStateError(f"Suggestion {suggestion.id[:8]} was decided meanwhile")

        detail = (
            f"approved by {actor.strip()} from suggestion {suggestion.id[:8]} "
            f"(suggested {suggestion.suggested_at.isoformat(timespec='seconds')})"
        )
        try:
            memory = self._memory.add(
                project_path, new, suggestion.supersedes, created_detail=detail, also=decide
            )
        except InvalidInputError as exc:
            raise InvalidStateError(
                f"Cannot approve {suggestion.id[:8]}: {exc.message} The code changed since it "
                "was suggested; reject it, or record a corrected memory yourself."
            ) from exc
        if verify:
            memory = self._memory.verify(
                project_path, memory.id, actor.strip(), SourceType.HUMAN, note
            )
        return Approval(self._resolve(project, suggestion.id), memory)

    def reject(
        self, project_path: Path, suggestion_id: str, actor: str, reason: str
    ) -> MemorySuggestion:
        if not reason.strip():
            raise InvalidInputError("Rejecting a suggestion requires a reason")
        if not actor.strip():
            raise InvalidInputError("Rejecting needs an actor")
        project = self._projects.find_project(project_path)
        with transaction(self._conn):
            suggestion = self._pending(project, suggestion_id)
            self._suggestions.decide(
                suggestion.id,
                SuggestionStatus.REJECTED,
                self._clock(),
                actor.strip(),
                reason.strip(),
            )  # fmt: skip  (inside the lock, so it is still pending)
        return self._resolve(project, suggestion.id)

    # -- internals -----------------------------------------------------------------

    @staticmethod
    def _anchors(project: Project, specs: Sequence[AnchorSpec]) -> list[SuggestedAnchor]:
        found = {
            (spec.path.expanduser().resolve().relative_to(project.root_path).as_posix(), s)
            for spec in specs
            for s in [spec.symbol]
        }
        return [SuggestedAnchor(p, s) for p, s in sorted(found, key=lambda k: (k[0], k[1] or ""))]

    def _resolve(self, project: Project, suggestion_id: str) -> MemorySuggestion:
        wanted = suggestion_id.strip().lower()
        if len(wanted) < MIN_ID_PREFIX:
            raise InvalidInputError(f"Suggestion ids need at least {MIN_ID_PREFIX} characters")
        matches = self._suggestions.resolve_id(project.id, wanted)
        if not matches:
            raise MemoryNotFoundError(
                f"No suggestion '{wanted}' in project '{project.name}' "
                "(see `bitroot memory suggestions`)"
            )
        if len(matches) > 1:
            raise InvalidInputError(f"'{wanted}' matches several suggestions; use more characters")
        found = self._suggestions.get(matches[0])
        assert found is not None
        return found

    def _pending(self, project: Project, suggestion_id: str) -> MemorySuggestion:
        suggestion = self._resolve(project, suggestion_id)
        if suggestion.status is not SuggestionStatus.PENDING:
            raise InvalidStateError(
                f"Suggestion {suggestion.id[:8]} was already {suggestion.status.value}"
                + (f" by {suggestion.decided_by}" if suggestion.decided_by else "")
            )
        return suggestion
