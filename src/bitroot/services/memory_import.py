"""Import knowledge a repository already writes down (ADR 0021).

Agent instruction files (AGENTS.md, CLAUDE.md, …) become ``instruction`` memories, one
per ``##`` section; architecture decision records become ``decision`` memories, one per
file. Files are only read, never written. Each memory records the file and section it
came from (``source_ref = "import:<path>#<section>"``), is labelled ``asserted`` (the
file states it; nobody verified it) and is anchored to its file, so an edit to the file
flags it for review until the next import. A section of an instruction file is also
anchored to the project files it names, up to ``MAX_CODE_ANCHORS`` (ADR 0048): it is
then a rule about that code. One that names none is about how the project is changed.

Re-importing is idempotent: unchanged sections are left alone, changed ones supersede
the old memory, and sections that disappeared are retracted (kept, with history).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from bitroot.domain.errors import InvalidInputError
from bitroot.domain.memory import (
    HIGH_SEVERITY_TAG,
    IMPORT_REF_PREFIX,
    IMPORTED_TAG,
    Confidence,
    Memory,
    MemoryKind,
    Provenance,
    SourceType,
    secret_in,
)
from bitroot.domain.search import mentioned_paths
from bitroot.services.memory import MAX_TITLE_CHARS, AnchorSpec, MemoryService, NewMemory
from bitroot.services.projects import ProjectService
from bitroot.storage.memory import MemoryFilter

INSTRUCTION_FILES = (
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    ".cursorrules",
    ".windsurfrules",
    ".github/copilot-instructions.md",
)
INSTRUCTION_GLOBS = (".cursor/rules/*.md", ".cursor/rules/*.mdc")
ADR_DIRS = ("docs/adr", "docs/adrs", "docs/decisions", "doc/adr", "adr", "architecture/decisions")
INACTIVE_ADR = re.compile(
    r"^\s*[-*]?\s*\**status\**\s*:?\**\s*:?\s*(superseded|deprecated|rejected)", re.I | re.M
)
MAX_FILE_BYTES = 256 * 1024
MAX_BODY_CHARS = 4000
MAX_CODE_ANCHORS = 5  # project files a section names, anchored besides its own file
AUTHOR = "bitroot-import"
TAG = IMPORTED_TAG
REF_PREFIX = IMPORT_REF_PREFIX
# How rules files mark a rule as one that must not be broken (ADR 0043): capitalised
# emphasis ("NEVER", "MUST NOT", "IMPORTANT", "CRITICAL"), "severity: high", or a
# heading about security or critical rules. Such sections are imported high severity.
EMPHASIS = re.compile(r"\b(?:NEVER|MUST(?: NOT)?|IMPORTANT|CRITICAL)\b")
SEVERITY_WORDS = re.compile(r"severity\s*:\s*high|\bhigh[- ]severity\b", re.I)
SEVERE_HEADING = re.compile(r"\b(?:security|critical)\b", re.I)


@dataclass(frozen=True, slots=True)
class Section:
    path: str  # POSIX, relative to the project root
    key: str  # unique within the file
    kind: MemoryKind
    title: str
    body: str
    high: bool = False

    @property
    def ref(self) -> str:
        return f"{REF_PREFIX}{self.path}#{self.key}"


@dataclass(slots=True)
class ImportReport:
    dry_run: bool
    files: list[str] = field(default_factory=list)
    added: list[str] = field(default_factory=list)  # titles
    updated: list[str] = field(default_factory=list)
    unchanged: int = 0
    retracted: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # "path: reason"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"


def _clip(text: str) -> str:
    text = text.strip()
    if len(text) <= MAX_BODY_CHARS:
        return text
    return text[:MAX_BODY_CHARS].rstrip() + "\n\n[… truncated; see the source file]"


def _title(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_TITLE_CHARS else text[: MAX_TITLE_CHARS - 1] + "…"


def split_sections(path: str, text: str) -> list[Section]:
    """One section per ``##`` heading (``#`` headings outside code fences start a new
    section too); text before the first heading is its own section."""
    chunks: list[tuple[str | None, list[str]]] = [(None, [])]
    fence = False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
        found = None if fence else re.match(r"^(#{1,2})\s+(.+?)\s*#*\s*$", line)
        if found:
            chunks.append((found.group(2), []))
        else:
            chunks[-1][1].append(line)
    sections: list[Section] = []
    seen: dict[str, int] = {}
    for heading, lines in chunks:
        body = "\n".join(lines).strip()
        if not body:
            continue
        name = heading or "Overview"
        key = _slug(name)
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            key = f"{key}-{seen[key]}"
        high = is_emphasised(heading or "", body)
        sections.append(
            Section(path, key, MemoryKind.INSTRUCTION, _title(f"{path}: {name}"), _clip(body), high)
        )
    return sections


def is_emphasised(heading: str, body: str) -> bool:
    """Whether a rules-file section is written as one that must not be broken."""
    text = f"{heading}\n{body}"
    return bool(
        EMPHASIS.search(text) or SEVERITY_WORDS.search(text) or SEVERE_HEADING.search(heading)
    )


def adr_section(path: str, text: str) -> Section | None:
    """One decision per ADR file; None for superseded, deprecated or rejected ones."""
    if INACTIVE_ADR.search(text):
        return None
    match = re.search(r"^#\s+(.+?)\s*$", text, re.M)
    title = match.group(1) if match else Path(path).stem.replace("-", " ")
    body = text[: match.start()] + text[match.end() :] if match else text
    return Section(path, "adr", MemoryKind.DECISION, _title(title), _clip(body))


class MemoryImportService:
    def __init__(self, projects: ProjectService, memory: MemoryService) -> None:
        self._projects = projects
        self._memory = memory

    def sources(self, root: Path) -> list[tuple[Path, bool]]:
        """Candidate files under ``root`` as (path, is_adr)."""
        found: list[tuple[Path, bool]] = [(root / name, False) for name in INSTRUCTION_FILES]
        for pattern in INSTRUCTION_GLOBS:
            found += [(p, False) for p in sorted(root.glob(pattern))]
        for folder in ADR_DIRS:
            found += [(p, True) for p in sorted((root / folder).glob("*.md"))]
        return [(p, adr) for p, adr in found if p.is_file()]

    def run(self, project_path: Path, dry_run: bool = False) -> ImportReport:
        project = self._projects.find_project(project_path)
        root = project.root_path
        report = ImportReport(dry_run=dry_run)
        wanted: dict[str, Section] = {}
        for path, is_adr in self.sources(root):
            relative = path.relative_to(root).as_posix()
            real = path.resolve()
            if not project.contains(real):
                report.skipped.append(f"{relative}: links outside the project")
                continue
            if real.stat().st_size > MAX_FILE_BYTES:
                report.skipped.append(f"{relative}: larger than {MAX_FILE_BYTES // 1024} KiB")
                continue
            try:
                text = real.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                report.skipped.append(f"{relative}: unreadable ({type(exc).__name__})")
                continue
            report.files.append(relative)
            if is_adr:
                section = adr_section(relative, text)
                if section is None:
                    report.skipped.append(f"{relative}: superseded, deprecated or rejected")
                    continue
                found = [section]
            else:
                found = split_sections(relative, text)
            for s in found:
                wanted[s.ref] = s

        existing: dict[str, Memory] = {}
        for m in self._memory.list_memories(project.root_path, MemoryFilter(tags=[TAG])):
            ref = m.provenance.source_ref or ""
            if ref.startswith(REF_PREFIX):
                existing[ref] = m

        for ref, section in wanted.items():
            secret = secret_in(f"{section.title}\n{section.body}")
            if secret:  # never copied into memory; an existing copy is left for a person
                report.skipped.append(f"{ref[len(REF_PREFIX) :]}: appears to contain {secret}")
                existing.pop(ref, None)
                continue
            old = existing.get(ref)
            new = self._new(project.root_path, section)
            if (
                old is not None
                and old.title == section.title
                and old.body == section.body
                and old.high_severity == section.high
                and _anchor_paths(old) == {a.path.relative_to(root).as_posix() for a in new.anchors}
            ):
                report.unchanged += 1
                continue
            (report.updated if old else report.added).append(section.title)
            if not dry_run:
                self._memory.add(project.root_path, new, supersedes=old.id if old else None)
        for ref, old in existing.items():
            if ref not in wanted:
                report.retracted.append(old.title)
                if not dry_run:
                    self._memory.retract(
                        project.root_path,
                        old.id,
                        AUTHOR,
                        f"no longer in {ref[len(REF_PREFIX) :].split('#')[0]}",
                    )
        return report

    def _new(self, root: Path, section: Section) -> NewMemory:
        anchors: list[AnchorSpec] = [AnchorSpec(root / section.path)]
        if section.kind is MemoryKind.INSTRUCTION:
            anchors += self._named_files(root, section)
        new = NewMemory(
            kind=section.kind,
            title=section.title,
            body=section.body,
            provenance=Provenance(SourceType.SYSTEM, AUTHOR, section.ref),
            confidence=Confidence.ASSERTED,
            tags=[TAG, *([HIGH_SEVERITY_TAG] if section.high else [])],
            anchors=anchors,
        )
        try:
            self._memory.check_anchors(root, anchors[:1])
        except InvalidInputError:
            # Not indexed (e.g. excluded dotfile): keep the memory, without an anchor.
            new = NewMemory(new.kind, new.title, new.body, new.provenance, new.confidence,
                            new.tags, anchors[1:])  # fmt: skip
        return new

    def _named_files(self, root: Path, section: Section) -> list[AnchorSpec]:
        """Indexed project files the section names by their path from the root."""
        found: list[AnchorSpec] = []
        for path in mentioned_paths(f"{section.title}\n{section.body}"):
            spec = AnchorSpec(root / path)
            if path == section.path or not (root / path).is_file():
                continue
            try:
                self._memory.check_anchors(root, [spec])
            except InvalidInputError:
                continue  # not indexed: a file outside the code BitRoot reads
            found.append(spec)
            if len(found) == MAX_CODE_ANCHORS:
                break
        return found


def _anchor_paths(memory: Memory) -> set[str]:
    return {a.path for a in memory.anchors if a.path}
