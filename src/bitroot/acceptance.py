"""The blueprint's first acceptance test, runnable against any real repository.

    1. A developer points BitRoot at a repository.
    2. BitRoot scans and indexes the project.
    3. It extracts code structure and relationships supported by available evidence.
    4. The developer records engineering knowledge with provenance.
    5. BitRoot generates relevant context for an engineering question.
    6. The developer closes BitRoot and returns later.
    7. BitRoot retrieves useful stored knowledge without starting from zero.

Plus freshness: an edit must mark knowledge anchored to the edited code for review.

Every check is verified against evidence BitRoot did not produce itself where possible:
git's own file list, SHA-256 of the bytes on disk, and the source text at the line a
relationship claims to come from. The repository is only read. All data goes into the
``home`` passed in (normally a temporary directory); the freshness check edits a
temporary copy of one file, never the repository.

Checks either pass or fail against a stated threshold, or are *measurements*: numbers
reported without a pass mark because no honest threshold exists yet.
"""

from __future__ import annotations

import hashlib
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.memory import FreshnessIssue, MemoryKind, Provenance, SourceType
from bitroot.domain.models import CodeSymbol, IndexRunStatus, IndexState, SymbolKind
from bitroot.domain.relationships import RelationKind, Resolution
from bitroot.domain.search import query_terms
from bitroot.scanner import ScanOptions
from bitroot.services.memory import AnchorSpec, NewMemory

AUTHOR = "bitroot-acceptance"
SAMPLE = 40  # files / relationships / symbols sampled per evidence check
SEED = 20261204  # sampling is deterministic, so reruns check the same things


class Outcome(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    MEASURED = "measured"  # a number reported without a pass mark
    SKIPPED = "skipped"


Result = tuple[Outcome, str, dict[str, Any]]


@dataclass(slots=True)
class Check:
    step: str
    name: str
    outcome: Outcome
    detail: str
    metrics: dict[str, Any] = field(default_factory=dict)
    seconds: float = 0.0


@dataclass(slots=True)
class AcceptanceReport:
    repository: str
    checks: list[Check] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)  # files, languages, symbols…

    @property
    def passed(self) -> bool:
        return all(c.outcome is not Outcome.FAILED for c in self.checks)


class _Failed(Exception):
    def __init__(self, message: str, metrics: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.metrics = metrics or {}


def run_acceptance(root: Path, home: Path) -> AcceptanceReport:
    """Run the acceptance test on the repository at ``root``, storing data in ``home``."""
    root = root.resolve()
    report = AcceptanceReport(repository=str(root))
    state: dict[str, Any] = {}
    settings = Settings(home=home)

    def check(step: str, name: str, fn: Callable[[], Result]) -> bool:
        started = time.perf_counter()
        try:
            outcome, detail, metrics = fn()
        except _Failed as exc:
            outcome, detail, metrics = Outcome.FAILED, str(exc), exc.metrics
        except Exception as exc:  # an error is a failed check, reported, not a crash
            outcome, detail, metrics = Outcome.FAILED, f"{type(exc).__name__}: {exc}", {}
        report.checks.append(
            Check(step, name, outcome, detail, metrics, round(time.perf_counter() - started, 3))
        )
        return outcome is not Outcome.FAILED

    core = Core.open(settings)
    try:
        if not check("1 register", "project registered", lambda: _register(core, root, state)):
            return report
        if not check("2 index", "index run succeeded", lambda: _index(core, root, state)):
            return report
        check("2 index", "every candidate file accounted for", lambda: _coverage(root, state))
        check("2 index", "stored hashes match the bytes on disk", lambda: _hashes(root, state))
        check("3 structure", "code structure extracted", lambda: _structure(core, root, state))
        check("3 structure", "relationships backed by source", lambda: _evidence(core, root))
        report.facts.update(state.get("facts", {}))
        if not check("4 memory", "knowledge recorded", lambda: _record(core, root, state)):
            return report
        check("5 context", "brief finds the code and memory", lambda: _brief(core, root, state))
        check("5 context", "retrieval relevance", lambda: _relevance(core, root, state))
    finally:
        core.close()

    def reopen() -> Result:
        state["core"] = Core.open(settings)
        return Outcome.PASSED, "closed and reopened from disk", {}

    check("6 reopen", "BitRoot reopened", reopen)
    reopened: Core | None = state.get("core")
    if reopened is not None:
        try:
            check("7 return", "index survived", lambda: _survived(reopened, root, state))
            check("7 return", "knowledge retrieved", lambda: _recall(reopened, root, state))
            check("7 return", "index consistent", lambda: _consistent(reopened, root))
        finally:
            reopened.close()
    check("freshness", "edits flag anchored knowledge", lambda: _freshness(root, state))
    return report


# -- steps ---------------------------------------------------------------------------------


def _register(core: Core, root: Path, state: dict[str, Any]) -> Result:
    result = core.projects.init_project(root)
    state["project"] = result.project
    return Outcome.PASSED, f"registered as {result.project.name}", {}


def _index(core: Core, root: Path, state: dict[str, Any]) -> Result:
    started = time.perf_counter()
    run = core.index.index_project(root)
    seconds = time.perf_counter() - started
    if run.status is not IndexRunStatus.SUCCEEDED:
        raise _Failed(f"run ended {run.status}: {run.error}")
    status = core.index.get_status(root)
    state["run"] = run
    state["files"] = core.index._files.snapshot(status.project.id)
    state["facts"] = {
        "files_indexed": status.file_count,
        "languages": dict(sorted(status.languages.items(), key=lambda kv: -kv[1])[:6]),
        "symbols": status.symbol_count,
        "imports": status.import_count,
        "source": run.source,
        "skipped": run.skipped,
        "index_seconds": round(seconds, 2),
    }
    return (
        Outcome.PASSED,
        f"{status.file_count} files, {status.symbol_count} symbols in {seconds:.2f} s",
        {"seconds": round(seconds, 2)},
    )


def _git_candidates(root: Path) -> set[str] | None:
    git = shutil.which("git")
    if git is None or not (root / ".git").exists():
        return None
    out = subprocess.run(
        [git, "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        capture_output=True,
        check=True,
        timeout=60,
    ).stdout
    return {p for p in out.decode("utf-8", "surrogateescape").split("\0") if p}


def _coverage(root: Path, state: dict[str, Any]) -> Result:
    """Ground truth is git's own file list: each file must be indexed or skipped by
    a stated rule, and nothing outside it may be indexed."""
    candidates = _git_candidates(root)
    if candidates is None:
        return Outcome.SKIPPED, "not a git repository; no independent file list", {}
    present = {p for p in candidates if os.path.lexists(root / p)}  # deleted-but-tracked aside
    indexed = set(state["files"])
    skipped = sum(state["run"].skipped.values())
    extra = sorted(indexed - present)
    unaccounted = len(present) - len(indexed & present) - skipped
    metrics = {
        "git_files": len(present),
        "indexed": len(indexed),
        "skipped_by_rule": skipped,
        "unaccounted": unaccounted,
        "outside_git": len(extra),
    }
    if extra or unaccounted:
        raise _Failed(
            f"{len(extra)} indexed files git does not list; {unaccounted} unaccounted", metrics
        )
    return (
        Outcome.PASSED,
        f"{len(indexed)} indexed + {skipped} skipped by rule = {len(present)} files git lists",
        metrics,
    )


def _hashes(root: Path, state: dict[str, Any]) -> Result:
    files = sorted(state["files"].values(), key=lambda f: f.path)
    sample = random.Random(SEED).sample(files, min(SAMPLE, len(files)))
    wrong = [
        f.path
        for f in sample
        if hashlib.sha256((root / f.path).read_bytes()).hexdigest() != f.content_hash
    ]
    if wrong:
        raise _Failed(f"hash mismatch (file edited during the test?): {wrong[:3]}")
    return Outcome.PASSED, f"{len(sample)} sampled files re-hashed", {"sampled": len(sample)}


def _structure(core: Core, root: Path, state: dict[str, Any]) -> Result:
    status = core.index.get_status(root)
    issues = status.parse_issues
    parsed = sum(1 for f in state["files"].values() if f.language in _PARSED)
    failed = issues.get("failed", 0)
    rate = failed / parsed if parsed else 0.0
    metrics = {"parseable_files": parsed, "symbols": status.symbol_count, **issues}
    if parsed == 0:
        return Outcome.SKIPPED, "no files in a parsed language", metrics
    if status.symbol_count == 0:
        raise _Failed("no symbols extracted")
    if rate > 0.02:
        raise _Failed(f"{failed} of {parsed} parseable files failed to parse ({rate:.1%})")
    return (
        Outcome.PASSED,
        f"{status.symbol_count} symbols from {parsed} files; {failed} failed to parse",
        metrics,
    )


_PARSED = {"python", "typescript", "tsx", "javascript", "jsx"}


def _evidence(core: Core, root: Path) -> Result:
    """A resolved relationship claims the code at ``source_path:line`` names its target.
    Read that source text and confirm it does, for a sample of each kind."""
    relationships = core.relationships.list_relationships(root)
    by_kind: dict[str, Counter_] = {}
    for r in relationships:
        by_kind.setdefault(r.kind.value, Counter_()).add(r.resolution.value)
    rng = random.Random(SEED)
    resolved = [
        r
        for r in relationships
        if r.resolution is Resolution.RESOLVED and r.line and r.target_path is not None
    ]
    checked = backed = 0
    unbacked: list[str] = []
    lines_cache: dict[str, list[str]] = {}
    for kind in (RelationKind.IMPORTS, RelationKind.CALLS, RelationKind.INHERITS):
        pool = [r for r in resolved if r.kind is kind]
        for r in rng.sample(pool, min(SAMPLE, len(pool))):
            checked += 1
            if r.source_path not in lines_cache:
                text = (root / r.source_path).read_text("utf-8", errors="replace")
                lines_cache[r.source_path] = text.splitlines()
            lines = lines_cache[r.source_path]
            assert r.line is not None
            # A statement can span lines (multi-line imports name the module last).
            window = "\n".join(lines[max(0, r.line - 1) : r.line + 40])
            needle = _needle(r.target_name, kind)
            target_exists = (root / r.target_path).is_file() if r.target_path else False
            if _named(needle, window, kind) and target_exists:
                backed += 1
            else:
                unbacked.append(f"{r.source_path}:{r.line} {kind.value} {r.target_name}")
    metrics = {
        "relationships": {k: dict(v.items()) for k, v in sorted(by_kind.items())},
        "sampled_resolved": checked,
        "backed_by_source": backed,
        "unbacked_examples": unbacked[:12],
    }
    if checked == 0:
        return Outcome.SKIPPED, "no resolved relationships to check", metrics
    share = backed / checked
    metrics["backed_share"] = round(share, 3)
    if share < 0.98:
        raise _Failed(
            f"only {backed}/{checked} sampled resolved links found in the source", metrics
        )
    return Outcome.PASSED, f"{backed}/{checked} sampled resolved links found in the source", metrics


class Counter_(dict[str, int]):
    def add(self, key: str) -> None:
        self[key] = self.get(key, 0) + 1


def _needle(target_name: str, kind: RelationKind) -> str:
    if kind is RelationKind.IMPORTS:
        return target_name  # the specifier exactly as written
    return re.split(r"[.]", target_name.replace("new ", ""))[-1]  # the called name


def _named(needle: str, window: str, kind: RelationKind) -> bool:
    """Whether the source text names the target. ``from pkg import mod`` imports the
    module ``pkg.mod`` without spelling it out, so a dotted import also counts when its
    package and its last part both appear."""
    if needle in window:
        return True
    if kind is RelationKind.IMPORTS and "." in needle.strip("."):
        package, _, last = needle.rpartition(".")
        return package in window and re.search(rf"\b{re.escape(last)}\b", window) is not None
    return False


def _words(name: str) -> list[str]:
    parts = re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+", name)
    return [p.lower() for p in parts]


def _pick_anchor(core: Core, root: Path) -> tuple[str, CodeSymbol]:
    """The most depended-on file's first sizeable function or class: central code a
    developer would plausibly write knowledge about."""
    stats = core.relationships.stats(root, top=25)
    project = core.projects.find_project(root)
    candidates = [path for path, _ in stats.most_depended_on]
    candidates += sorted(core.index._files.snapshot(project.id))
    for path in candidates:
        for symbol in core.index._structure.symbols(project.id, path):
            if symbol.kind in {SymbolKind.FUNCTION, SymbolKind.CLASS} and (
                len(_words(symbol.name)) >= 2 or len(symbol.name) >= 6
            ):
                return path, symbol
    raise _Failed("no function or class to anchor knowledge to")


def _record(core: Core, root: Path, state: dict[str, Any]) -> Result:
    path, symbol = _pick_anchor(core, root)
    words = " ".join(_words(symbol.name))
    memory = core.memory.add(
        root,
        NewMemory(
            kind=MemoryKind.CONSTRAINT,
            title=f"Keep {symbol.name} backwards compatible",
            body=f"Many files depend on {path}; changes to {words} must keep its contract.",
            provenance=Provenance(SourceType.HUMAN, AUTHOR, "acceptance test"),
            tags=["acceptance"],
            anchors=[AnchorSpec(root / path, symbol.qualified_name)],
        ),
    )
    state.update(anchor_path=path, anchor=symbol, memory=memory)
    if memory.freshness is None or memory.freshness.needs_review:
        raise _Failed("a just-recorded memory is not fresh")
    return (
        Outcome.PASSED,
        f"anchored to {path}::{symbol.qualified_name}, confidence {memory.confidence}",
        {"anchor": f"{path}::{symbol.qualified_name}"},
    )


def _task(symbol: CodeSymbol) -> str:
    return f"change how {' '.join(_words(symbol.name))} works"


def _brief(core: Core, root: Path, state: dict[str, Any]) -> Result:
    task = _task(state["anchor"])
    package = core.search.context(root, task)
    paths = [h.path for h in package.code] + [h.path for h in package.files]
    found_code = state["anchor_path"] in paths
    found_memory = any(m.memory.id == state["memory"].id for m in package.memories)
    metrics = {"task": task, "code_items": len(package.code), "memories": len(package.memories)}
    if not (found_code and found_memory):
        missing = [n for n, ok in (("code", found_code), ("memory", found_memory)) if not ok]
        raise _Failed(f"brief for '{task}' is missing the anchored {' and '.join(missing)}")
    return Outcome.PASSED, f"'{task}' brought up the anchored code and memory", metrics


def _commits(root: Path, limit: int = 300) -> list[tuple[str, list[str], str]]:
    """Recent non-merge commits as (subject, changed paths, commit id)."""
    git = shutil.which("git")
    if git is None or not (root / ".git").exists():
        return []
    out = subprocess.run(
        [git, "-C", str(root), "log", "--no-merges", f"-n{limit}", "--format=%x00%H %s",
         "--name-only"],
        capture_output=True, check=True, timeout=60,
    ).stdout.decode("utf-8", "replace")  # fmt: skip
    commits = []
    for chunk in out.split("\0")[1:]:
        header, _, rest = chunk.partition("\n")
        sha, _, subject = header.partition(" ")
        commits.append((subject.strip(), [p for p in rest.split("\n") if p.strip()], sha))
    return commits


def _relevance(core: Core, root: Path, state: dict[str, Any]) -> Result:
    """Retrieval relevance against human judgement BitRoot never saw: each recent
    commit's subject is a task description, and the source files that commit changed
    are what a developer actually needed. Ask for a brief with the subject and see
    whether those files come up. The index is of today's tree, not the commit's, and a
    subject can be terse ("fix typo"), so this understates what a real task finds."""
    files = state["files"]
    cases = []
    for subject, paths, sha in _commits(root):
        code = [p for p in paths if p in files and files[p].language in _PARSED]
        words = re.findall(r"[A-Za-z]{3,}", subject)
        if 1 <= len(code) <= 8 and len(words) >= 3:
            cases.append((subject, code, sha))
    if not cases:
        return Outcome.SKIPPED, "no usable commits (needs git history touching source)", {}
    sample = random.Random(SEED).sample(cases, min(SAMPLE, len(cases)))
    texts = {
        p: (p + "\n" + (root / p).read_text("utf-8", errors="replace")).lower()
        for p, f in files.items()
        if f.language in _PARSED
    }

    def bitroot(subject: str, sha: str) -> list[str]:
        # Only history older than the commit counts: what BitRoot knew just before it.
        with core.search.history_as_of(sha):
            package = core.search.context(root, subject, max_code=10, max_files=10)
        return list(dict.fromkeys(h.path for h in [*package.code, *package.files] if h.path))

    def grep(subject: str, sha: str) -> list[str]:
        """Baseline: files containing the most of the query's words, then most often."""
        terms = query_terms(subject)
        scored = []
        for path, text in texts.items():
            counts = [text.count(t) for t in terms]
            present = sum(1 for c in counts if c)
            if present:
                scored.append((-present, -sum(counts), path))
        return [path for _, _, path in sorted(scored)[:10]]

    def score(rank: Callable[[str, str], list[str]]) -> dict[str, float]:
        hit5 = hit10 = 0
        recall = 0.0
        for subject, changed, sha in sample:
            ranked = rank(subject, sha)
            hit5 += any(p in ranked[:5] for p in changed)
            hit10 += any(p in ranked[:10] for p in changed)
            recall += sum(p in ranked[:10] for p in changed) / len(changed)
        n = len(sample)
        return {
            "any_changed_file_in_top_5": round(hit5 / n, 3),
            "any_changed_file_in_top_10": round(hit10 / n, 3),
            "changed_files_recalled_at_10": round(recall / n, 3),
        }

    ours, base = score(bitroot), score(grep)
    metrics = {"commits": len(sample), "bitroot": ours, "grep_baseline": base}
    return (
        Outcome.MEASURED,
        f"{len(sample)} commit subjects: a changed file in the top 5 for "
        f"{ours['any_changed_file_in_top_5']:.0%} (grep baseline "
        f"{base['any_changed_file_in_top_5']:.0%}), top 10 for "
        f"{ours['any_changed_file_in_top_10']:.0%} ({base['any_changed_file_in_top_10']:.0%})",
        metrics,
    )


def _survived(core: Core, root: Path, state: dict[str, Any]) -> Result:
    status = core.index.get_status(root)
    if status.index_state is not IndexState.INDEXED:
        raise _Failed("index state lost on reopen")
    if status.file_count != len(state["files"]):
        raise _Failed(f"file count {status.file_count} != {len(state['files'])} before")
    started = time.perf_counter()
    run = core.index.refresh(root)
    seconds = time.perf_counter() - started
    metrics = {"refresh_seconds": round(seconds, 3), "recorded_run": run is not None}
    if run is not None and run.changes is not None and (run.changes.added or run.changes.deleted):
        raise _Failed(f"refresh after reopen found changes: {run.changes}")
    return (
        Outcome.PASSED,
        f"{status.file_count} files still indexed; refresh took {seconds:.2f} s"
        + ("" if run is None else " (files changed on disk meanwhile)"),
        metrics,
    )


def _recall(core: Core, root: Path, state: dict[str, Any]) -> Result:
    memory_id = state["memory"].id
    listed = [m.id for m in core.memory.list_memories(root)]
    package = core.search.context(root, _task(state["anchor"]))
    in_brief = any(m.memory.id == memory_id for m in package.memories)
    if memory_id not in listed or not in_brief:
        raise _Failed("the recorded memory was not retrieved after reopening")
    detail = core.memory.get(root, memory_id)
    return (
        Outcome.PASSED,
        f"memory listed and briefed with provenance {detail.memory.provenance.author}",
        {"events": len(detail.events)},
    )


def _consistent(core: Core, root: Path) -> Result:
    from bitroot.services.doctor import Health

    report = core.doctor.check(root)
    issues = [f"{f.check}: {f.detail}" for f in report.findings if f.health is not Health.OK]
    if report.health is Health.PROBLEM:
        raise _Failed("; ".join(issues), {"findings": issues})
    return (
        Outcome.PASSED,
        "doctor: all checks ok" if not issues else f"doctor warnings: {'; '.join(issues)}",
        {"warnings": issues},
    )


@contextmanager
def _scratch() -> Iterator[Path]:
    with tempfile.TemporaryDirectory(prefix="bitroot-acceptance-") as tmp:
        yield Path(tmp)


_COMMENT = {"python": "#", "typescript": "//", "tsx": "//", "javascript": "//", "jsx": "//"}


def _freshness(root: Path, state: dict[str, Any]) -> Result:
    """Copy the anchored file into a scratch project, anchor knowledge to it, edit the
    copy and check the knowledge is flagged and the brief warns. Never edits ``root``."""
    path: str | None = state.get("anchor_path")
    symbol: CodeSymbol | None = state.get("anchor")
    if path is None or symbol is None:
        return Outcome.SKIPPED, "no anchored knowledge to check", {}
    with _scratch() as tmp:
        project_root = tmp / "repo"
        target = project_root / path
        target.parent.mkdir(parents=True)
        shutil.copyfile(root / path, target)
        no_git = ScanOptions(use_git=False)
        with Core.open(Settings(home=tmp / "home")) as core:
            core.projects.init_project(project_root)
            core.index.index_project(project_root, no_git)
            memory = core.memory.add(
                project_root,
                NewMemory(
                    kind=MemoryKind.NOTE,
                    title=f"Behaviour of {symbol.name}",
                    body="Anchored to the whole file for the freshness check.",
                    provenance=Provenance(SourceType.HUMAN, AUTHOR),
                    anchors=[AnchorSpec(target)],
                ),
            )
            language = state["files"][path].language
            marker = _COMMENT.get(language or "", "#")
            with target.open("a", encoding="utf-8") as fh:
                fh.write(f"\n{marker} edited by the BitRoot acceptance test\n")
            run = core.index.refresh(project_root, no_git)
            after = core.memory.get(project_root, memory.id).memory
            flagged = bool(
                after.freshness
                and any(f.issue is FreshnessIssue.ANCHOR_CHANGED for f in after.freshness.findings)
            )
            package = core.search.context(project_root, _task(symbol))
            briefed = next((m for m in package.memories if m.memory.id == memory.id), None)
            warned = bool(
                briefed and briefed.memory.freshness and briefed.memory.freshness.needs_review
            )
    picked_up = run is not None and run.changes is not None and run.changes.modified == 1
    metrics = {"edit_indexed": picked_up, "memory_flagged": flagged, "brief_shows_review": warned}
    if not (picked_up and flagged and warned):
        raise _Failed("edit not reflected", metrics)
    return Outcome.PASSED, "edit indexed; anchored memory flagged for review in the brief", metrics


def render_text(report: AcceptanceReport) -> Iterator[str]:
    mark = {
        Outcome.PASSED: "PASS",
        Outcome.FAILED: "FAIL",
        Outcome.MEASURED: "MEASURE",
        Outcome.SKIPPED: "SKIP",
    }
    yield report.repository
    for c in report.checks:
        yield f"  {mark[c.outcome]:<7} {c.step:<11} {c.name}: {c.detail}"
    verdict = "PASSED" if report.passed else "FAILED"
    yield f"  => {verdict}"
