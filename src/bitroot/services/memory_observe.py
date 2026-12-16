"""Observed knowledge (ADR 0063): candidates BitRoot finds itself, with no AI.

- **Commands** a project declares for testing, linting, type-checking and building,
  read from `package.json`, `pyproject.toml` and `Makefile`, become `instruction`
  suggestions anchored to that file.
- **Fix commits**, recent focused commits whose subject says they fix something,
  become `fix` suggestions anchored to the indexed files they changed, with the commit
  as evidence.

Everything is submitted as `SourceType.SYSTEM` by "bitroot" and always waits for a
person: the review service never records system suggestions directly. Re-running is
safe, because the same suggestion or memory is not added twice.
"""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from bitroot.domain.errors import BitrootError
from bitroot.domain.memory import (
    Evidence,
    EvidenceKind,
    MemoryKind,
    Provenance,
    SourceType,
    SuggestionStatus,
)
from bitroot.domain.models import Project
from bitroot.services.memory import MAX_TITLE_CHARS, AnchorSpec, NewMemory
from bitroot.services.memory_review import MemoryReviewService
from bitroot.services.projects import ProjectService
from bitroot.services.review_comments import ReviewComment, is_guidance, title_of
from bitroot.storage.git_history import GitHistoryRepository
from bitroot.storage.structure import StructureRepository

AUTHOR = "bitroot"
TAG = "observed"
SCRIPT_NAMES = ("test", "lint", "typecheck", "type-check", "check", "format", "build")
MAKE_TARGETS = ("test", "lint", "check", "typecheck", "format", "fmt", "build")
FIX_SUBJECT = re.compile(
    r"^(?:fix(?:e[sd])?|hotfix|bug ?fix|revert)\b|\bfix(?:e[sd])? (?:a |the )?(?:bug|crash|"
    r"regression|race|leak)|\bregression\b",
    re.IGNORECASE,
)
MAX_FIX_FILES = 5  # larger commits are not one focused fix
# A "fix" that changed only prose (plans, notes, articles) is an edit, not a code lesson.
DOC_SUFFIXES = (".md", ".mdx", ".rst", ".txt", ".adoc")
COMMITS_SCANNED = 300


@dataclass
class ObserveReport:
    suggested: list[str] = field(default_factory=list)
    already: int = 0  # already suggested, or already a memory
    skipped: list[str] = field(default_factory=list)  # "title: why"


@dataclass(frozen=True)
class _Candidate:
    kind: MemoryKind
    title: str
    body: str
    anchors: tuple[str, ...]
    evidence: tuple[Evidence, ...]


def _runner(root: Path) -> str:
    for lock, tool in (
        ("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lockb", "bun"),
        ("bun.lock", "bun"),
    ):  # fmt: skip
        if (root / lock).exists():
            return tool
    return "npm"


def _package_json(root: Path, rel: str) -> _Candidate | None:
    try:
        scripts = json.loads((root / rel).read_text("utf-8")).get("scripts") or {}
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(scripts, dict):
        return None
    tool = _runner(root)
    lines = []
    for name in SCRIPT_NAMES:
        if isinstance(scripts.get(name), str):
            run = f"{tool} test" if name == "test" else f"{tool} run {name}"
            lines.append(f"- {name}: `{run}` (runs `{scripts[name]}`)")
    return _commands(rel, lines)


def _pyproject(root: Path, rel: str) -> _Candidate | None:
    try:
        data = tomllib.loads((root / rel).read_text("utf-8"))
    except (OSError, ValueError):
        return None
    tool = data.get("tool") or {}
    prefix = "uv run " if (root / "uv.lock").exists() or "uv" in tool else ""
    lines = []
    if "pytest" in tool or (root / "tests").is_dir():
        lines.append(f"- test: `{prefix}pytest`")
    if "ruff" in tool:
        lines.append(f"- lint: `{prefix}ruff check .`")
    if "mypy" in tool:
        lines.append(f"- typecheck: `{prefix}mypy`")
    if "pyright" in tool:
        lines.append(f"- typecheck: `{prefix}pyright`")
    return _commands(rel, lines)


def _makefile(root: Path, rel: str) -> _Candidate | None:
    try:
        text = (root / rel).read_text("utf-8")
    except (OSError, ValueError):
        return None
    found = {m.group(1) for m in re.finditer(r"^([A-Za-z][\w-]*)\s*:(?!=)", text, re.MULTILINE)}
    lines = [f"- {t}: `make {t}`" for t in MAKE_TARGETS if t in found]
    return _commands(rel, lines)


def _commands(rel: str, lines: list[str]) -> _Candidate | None:
    if not lines:
        return None
    return _Candidate(
        MemoryKind.INSTRUCTION,
        f"Check changes with the commands in {rel}",
        "Before finishing a change, run the checks this project declares:\n" + "\n".join(lines),
        (rel,),
        (Evidence(EvidenceKind.FILE, rel),),
    )


BUILD_FILES = {"package.json": _package_json, "pyproject.toml": _pyproject, "Makefile": _makefile}


class MemoryObserveService:
    def __init__(
        self,
        projects: ProjectService,
        review: MemoryReviewService,
        structure: StructureRepository,
        history: GitHistoryRepository,
    ) -> None:
        self._projects = projects
        self._review = review
        self._structure = structure
        self._history = history

    def observe(
        self,
        project_path: Path,
        dry_run: bool = False,
        reviews: list[ReviewComment] | None = None,
    ) -> ObserveReport:
        """Suggest what the build files, recent fix commits and, when given, code-review
        comments show."""
        project = self._projects.find_project(project_path)
        report = ObserveReport()
        # Anything suggested before, including what a person rejected, is not re-suggested.
        seen = {
            (s.kind, s.title)
            for s in self._review.list_suggestions(project.root_path, list(SuggestionStatus))
        }
        candidates = [
            *self._build_commands(project),
            *self._fix_commits(project),
            *self._review_guidance(project, reviews or []),
        ]
        for candidate in candidates:
            if (candidate.kind, candidate.title) in seen:
                report.already += 1
                continue
            new = NewMemory(
                kind=candidate.kind,
                title=candidate.title,
                body=candidate.body,
                provenance=Provenance(SourceType.SYSTEM, AUTHOR),
                tags=[TAG],
                anchors=[AnchorSpec(project.root_path / a) for a in candidate.anchors],
                evidence=candidate.evidence,
            )
            if dry_run:
                report.suggested.append(candidate.title)
                continue
            try:
                done = self._review.submit(project.root_path, new)
            except BitrootError as exc:
                report.skipped.append(f"{candidate.title}: {exc}")
                continue
            if done.outcome == "suggested":
                report.suggested.append(candidate.title)
            else:
                report.already += 1
        return report

    def _indexed(self, project: Project) -> set[str]:
        return set(self._structure.parse_states(project.id))

    def _build_commands(self, project: Project) -> list[_Candidate]:
        indexed = self._indexed(project)
        out = []
        for rel, read in BUILD_FILES.items():
            if rel in indexed:
                found = read(project.root_path, rel)
                if found is not None:
                    out.append(found)
        return out

    def _fix_commits(self, project: Project) -> list[_Candidate]:
        indexed = self._indexed(project)
        out = []
        for commit, paths in self._history.recent_with_files(
            project.id, COMMITS_SCANNED, MAX_FIX_FILES
        ):
            subject = " ".join(commit.subject.split())
            if not FIX_SUBJECT.search(subject):
                continue
            anchors = tuple(p for p in paths if p in indexed)
            if not anchors or all(p.lower().endswith(DOC_SUFFIXES) for p in paths):
                continue
            title = subject[:MAX_TITLE_CHARS]
            out.append(
                _Candidate(
                    MemoryKind.FIX,
                    title,
                    f"Commit {commit.sha[:10]} ({commit.committed_at.date().isoformat()}) "
                    f"changed {', '.join(paths)}. Approve it if the fix holds a lesson worth "
                    "keeping; reject it otherwise.",
                    anchors,
                    (Evidence(EvidenceKind.COMMIT, commit.sha),),
                )
            )
        return out

    def _review_guidance(self, project: Project, comments: list[ReviewComment]) -> list[_Candidate]:
        """Reviewer comments that read like guidance, anchored to the file they were on."""
        indexed = self._indexed(project)
        out: list[_Candidate] = []
        titles: set[str] = set()
        for c in comments:
            if c.path not in indexed or not is_guidance(c):
                continue
            title = title_of(c.body, MAX_TITLE_CHARS)
            if title in titles:
                continue
            titles.add(title)
            quoted = "\n".join(f"> {line}" for line in c.body.strip().splitlines())
            out.append(
                _Candidate(
                    MemoryKind.CONVENTION,
                    title,
                    f"{quoted}\n\nFrom {c.author or 'a reviewer'}'s review on pull request "
                    f"#{c.pr}, on {c.path}. Approve it if it applies beyond that change.",
                    (c.path,),
                    (Evidence(EvidenceKind.URL, c.url),),
                )
            )
        return out
