"""Export and load a project's memories as JSON (TECHNICAL_DEBT R4).

Hand-recorded memory is the one thing BitRoot cannot rebuild from the repository. An
export is a plain file a person can keep, read, move to another machine or share with
a teammate; loading it into a project (the same one, or a clone elsewhere) adds what
is not there yet.

Loading never raises trust: provenance (who recorded it, and how) is kept, but a
memory's confidence is at most what its source would get when recorded directly, so an
agent's memory is never loaded as verified. Anchors are re-checked against this
project's index; anchors to files or symbols it does not have are dropped and
reported. Loading is idempotent: a memory whose kind, title and body match an active
one is skipped.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from bitroot.domain.errors import BitrootError, InvalidInputError
from bitroot.domain.memory import (
    Confidence,
    EvidenceKind,
    Memory,
    MemoryKind,
    MemoryStatus,
    Provenance,
    SourceType,
    capped_confidence,
    checked_evidence,
)
from bitroot.domain.models import utc_now
from bitroot.services.memory import AnchorSpec, MemoryService, NewMemory
from bitroot.services.projects import ProjectService
from bitroot.storage.memory import MemoryFilter

FORMAT = "bitroot-memories"
VERSION = 1


@dataclass(slots=True)
class LoadReport:
    dry_run: bool
    added: list[str] = field(default_factory=list)  # titles
    already_present: int = 0
    skipped: list[str] = field(default_factory=list)  # "title: why"
    dropped_anchors: list[str] = field(default_factory=list)  # "title: anchor (why)"


def _memory_json(memory: Memory) -> dict[str, Any]:
    p = memory.provenance
    return {
        "id": memory.id,
        "kind": memory.kind.value,
        "title": memory.title,
        "body": memory.body,
        "status": memory.status.value,
        "confidence": memory.confidence.value,
        "provenance": {
            "source_type": p.source_type.value,
            "author": p.author,
            "source_ref": p.source_ref,
        },
        "tags": list(memory.tags),
        "anchors": [{"path": a.path, "symbol": a.symbol} for a in memory.anchors],
        "evidence": [{"kind": e.kind.value, "ref": e.ref} for e in memory.evidence],
        "created_at": memory.created_at.isoformat(),
        "last_verified_at": memory.last_verified_at.isoformat()
        if memory.last_verified_at
        else None,
        "superseded_by": memory.superseded_by,
    }


class MemoryTransferService:
    def __init__(self, projects: ProjectService, memory: MemoryService) -> None:
        self._projects = projects
        self._memory = memory

    def export(self, project_path: Path, include_inactive: bool = False) -> dict[str, Any]:
        """Every active memory (with ``include_inactive``, superseded and retracted ones
        too), oldest first, as a JSON-ready document."""
        project = self._projects.find_project(project_path)
        statuses = tuple(MemoryStatus) if include_inactive else (MemoryStatus.ACTIVE,)
        memories = self._memory.list_memories(project.root_path, MemoryFilter(statuses=statuses))
        memories.sort(key=lambda m: (m.created_at, m.id))
        return {
            "format": FORMAT,
            "version": VERSION,
            "project": project.name,
            "exported_at": utc_now().isoformat(),
            "memories": [_memory_json(m) for m in memories],
        }

    def load(self, project_path: Path, document: object, dry_run: bool = False) -> LoadReport:
        """Add the active memories of an export that this project does not have yet."""
        if not isinstance(document, dict) or document.get("format") != FORMAT:
            raise InvalidInputError("Not a BitRoot memory export (missing format marker)")
        if document.get("version") != VERSION:
            raise InvalidInputError(
                f"Unsupported export version {document.get('version')!r}; this BitRoot "
                f"reads version {VERSION}"
            )
        entries = document.get("memories")
        if not isinstance(entries, list):
            raise InvalidInputError("The export has no 'memories' list")
        project = self._projects.find_project(project_path)
        root = project.root_path
        present = {
            (m.kind, m.title, m.body) for m in self._memory.list_memories(root, MemoryFilter())
        }
        report = LoadReport(dry_run)
        for entry in entries:
            try:
                new, anchors = self._parse(entry, root)
            except (InvalidInputError, KeyError, TypeError, ValueError) as exc:
                title = entry.get("title") if isinstance(entry, dict) else None
                report.skipped.append(f"{title or '(no title)'}: {exc}")
                continue
            if entry.get("status", "active") != MemoryStatus.ACTIVE.value:
                continue  # history is exported for reading, not loaded back
            key = (new.kind, " ".join(new.title.split()), new.body.strip())
            if key in present:
                report.already_present += 1
                continue
            kept: list[AnchorSpec] = []
            for spec in anchors:
                try:
                    self._memory.check_anchors(root, [spec])
                    kept.append(spec)
                except BitrootError as exc:
                    label = spec.path.relative_to(root).as_posix()
                    label += f"::{spec.symbol}" if spec.symbol else ""
                    report.dropped_anchors.append(f"{new.title}: {label} ({exc})")
            evidence = []
            for item in new.evidence:  # a cited file this project lacks is dropped
                try:
                    self._memory.check_evidence(root, [item])
                    evidence.append(item)
                except BitrootError as exc:
                    report.dropped_anchors.append(f"{new.title}: evidence {item.ref} ({exc})")
            new = NewMemory(
                new.kind, new.title, new.body, new.provenance, new.confidence, new.tags, kept,
                evidence,
            )  # fmt: skip
            if not dry_run:
                try:
                    self._memory.add(root, new)
                except InvalidInputError as exc:
                    report.skipped.append(f"{new.title}: {exc}")
                    continue
            present.add(key)
            report.added.append(new.title)
        return report

    @staticmethod
    def _parse_anchors(entry: dict[str, Any], root: Path) -> list[AnchorSpec]:
        specs = []
        for anchor in entry.get("anchors") or []:
            path = str(anchor["path"])
            if Path(path).is_absolute() or ".." in Path(path).parts:
                raise InvalidInputError(f"anchor path {path!r} must be inside the project")
            specs.append(AnchorSpec(root / path, anchor.get("symbol") or None))
        return specs

    def _parse(self, entry: object, root: Path) -> tuple[NewMemory, list[AnchorSpec]]:
        if not isinstance(entry, dict):
            raise InvalidInputError("not an object")
        source = entry["provenance"]
        provenance = Provenance(
            SourceType(source["source_type"]),
            str(source["author"]),
            str(source["source_ref"]) if source.get("source_ref") else None,
        )
        claimed = Confidence(entry.get("confidence", Confidence.ASSERTED.value))
        confidence = capped_confidence(provenance.source_type, claimed)
        new = NewMemory(
            kind=MemoryKind(entry["kind"]),
            title=str(entry["title"]),
            body=str(entry.get("body") or ""),
            provenance=provenance,
            confidence=confidence,
            tags=[str(t) for t in entry.get("tags") or []],
            evidence=[
                checked_evidence(EvidenceKind(str(e["kind"])), str(e["ref"]))
                for e in entry.get("evidence") or []
            ],
        )
        return new, self._parse_anchors(entry, root)
