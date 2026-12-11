"""List and fingerprint the files of a repository.

Candidate files come from git when the root is inside a git work tree
(``git ls-files --cached --others --exclude-standard``: tracked plus untracked,
honouring every .gitignore, .git/info/exclude and the global excludes file, exactly
as git does). Otherwise the filesystem is walked and nested .gitignore files are
applied with git's last-match-wins precedence. Built-in rules (see ``rules``) then
remove dependency/build/cache directories and generated files in both modes.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import subprocess
import time
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path, PurePosixPath

import pathspec

from bitroot.domain.errors import InvalidPathError
from bitroot.domain.models import SourceFile
from bitroot.scanner.languages import detect_language
from bitroot.scanner.rules import (
    AMBIGUOUS_DIR_NAMES,
    SkipReason,
    exclusion_reason,
    in_go_module,
    is_excluded_dir,
)

# Bump whenever listing, exclusion or fingerprinting rules change, so stored index
# runs record which rules produced them.
SCANNER_VERSION = 1

_BINARY_SNIFF_BYTES = 8192

# A file modified this close to the scan may change again within the same timestamp
# tick (exFAT and FAT keep 2-second times), so its timestamp proves nothing later.
# Such files are recorded with mtime_ns = UNTRUSTED_MTIME and always re-read.
RACY_WINDOW_NS = 3_000_000_000
UNTRUSTED_MTIME = 0
_GIT_TIMEOUT_SECONDS = 120


class ScanSource(StrEnum):
    GIT = "git"
    FILESYSTEM = "filesystem"


@dataclass(frozen=True, slots=True)
class ScanOptions:
    max_file_bytes: int = 1024 * 1024
    use_git: bool = True


@dataclass(frozen=True, slots=True)
class ScanResult:
    source: ScanSource
    files: list[SourceFile]  # sorted by path
    skipped: dict[str, int] = field(default_factory=dict)  # SkipReason value -> count
    revision: str | None = None  # git HEAD when scanned (git source only)


def scan_repository(
    root: Path,
    options: ScanOptions | None = None,
    known: Mapping[str, SourceFile] | None = None,
) -> ScanResult:
    """Scan the directory ``root`` (absolute, resolved). Read-only.

    ``known`` is the stored snapshot: a file whose size and modification time match
    its stored entry is not read again (git trusts the same stat fields). Entries
    recorded with an untrusted timestamp never match.
    """
    options = options or ScanOptions()
    known = known or {}
    started_ns = time.time_ns()
    if not root.is_dir():
        raise InvalidPathError(f"Project root is not an accessible directory: {root}")

    candidates = _git_candidates(root) if options.use_git else None
    source = ScanSource.GIT
    revision = _git_head(root) if candidates is not None else None
    if candidates is None:
        candidates = _filesystem_candidates(root)
        source = ScanSource.FILESYSTEM
    go_modules = _go_modules(candidates)

    files: list[SourceFile] = []
    skipped: Counter[str] = Counter()
    for rel in sorted(set(candidates)):
        outcome = _inspect(root, rel, options, known.get(rel), started_ns, go_modules)
        if isinstance(outcome, SourceFile):
            files.append(outcome)
        elif outcome is not None:
            skipped[outcome.value] += 1
    return ScanResult(
        source=source, files=files, skipped=dict(sorted(skipped.items())), revision=revision
    )


def _inspect(
    root: Path,
    rel: str,
    options: ScanOptions,
    previous: SourceFile | None = None,
    started_ns: int = 0,
    go_modules: frozenset[str] = frozenset(),
) -> SourceFile | SkipReason | None:
    """Fingerprint one candidate. None means "not a file here" (silently ignored)."""
    reason = exclusion_reason(rel, go_modules)
    if reason is SkipReason.EXCLUDED:
        # Silent, like .gitignore'd files: the filesystem walk prunes these
        # directories without visiting them, so counting them only in git mode
        # would make the two modes disagree.
        return None
    if reason is not None:
        return reason
    path = root / rel
    try:
        st = path.lstat()
    except FileNotFoundError:
        return None  # e.g. deleted from the working tree but still in git's index
    except OSError:
        return SkipReason.UNREADABLE
    if stat.S_ISLNK(st.st_mode):
        return SkipReason.SYMLINK
    if not stat.S_ISREG(st.st_mode):
        return None  # directories (git submodules), sockets, devices
    if st.st_size > options.max_file_bytes:
        return SkipReason.TOO_LARGE
    if (
        previous is not None
        and previous.mtime_ns != UNTRUSTED_MTIME
        and previous.mtime_ns == st.st_mtime_ns
        and previous.size_bytes == st.st_size
        and previous.language == detect_language(rel)
    ):
        return previous
    try:
        with path.open("rb") as handle:
            data = handle.read(options.max_file_bytes + 1)
    except OSError:
        return SkipReason.UNREADABLE
    if len(data) > options.max_file_bytes:
        return SkipReason.TOO_LARGE  # grew between stat and read
    if b"\x00" in data[:_BINARY_SNIFF_BYTES]:
        return SkipReason.BINARY
    return SourceFile(
        path=rel,
        language=detect_language(rel),
        size_bytes=len(data),
        mtime_ns=(
            UNTRUSTED_MTIME if st.st_mtime_ns >= started_ns - RACY_WINDOW_NS else st.st_mtime_ns
        ),
        content_hash=hashlib.sha256(data).hexdigest(),
    )


def _git_candidates(root: Path) -> list[str] | None:
    """Files git considers part of the working tree, or None if git can't tell us."""
    git = shutil.which("git")
    if git is None:
        return None
    try:
        proc = subprocess.run(
            [git, "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True,
            timeout=_GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None  # not a work tree, unsafe ownership, corrupt repo, ...
    return [p for p in os.fsdecode(proc.stdout).split("\0") if p]


def _git_head(root: Path) -> str | None:
    """The commit checked out, or None (no commits yet, or git unavailable)."""
    git = shutil.which("git")
    if git is None:
        return None
    try:
        proc = subprocess.run(
            [git, "-C", str(root), "rev-parse", "--verify", "--quiet", "HEAD"],
            capture_output=True,
            timeout=_GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    head = proc.stdout.decode("ascii", "replace").strip()
    return head if proc.returncode == 0 and head else None


def _go_modules(candidates: list[str]) -> frozenset[str]:
    """Directories holding a ``go.mod`` that is not itself in an excluded directory."""
    found: set[str] = set()
    for rel in candidates:
        pure = PurePosixPath(rel)
        if pure.name == "go.mod" and not any(is_excluded_dir(p) for p in pure.parts[:-1]):
            found.add("" if str(pure.parent) == "." else pure.parent.as_posix())
    return frozenset(found)


def _filesystem_candidates(root: Path) -> list[str]:
    """Walk ``root`` without following symlinked directories, honouring .gitignore files."""
    specs: list[tuple[str, pathspec.GitIgnoreSpec]] = []  # (dir prefix, spec), outermost first
    results: list[str] = []
    go_modules: set[str] = set()  # seen top-down, so parents are known before children
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        prefix = "" if rel_dir == "." else f"{rel_dir}/"
        spec = _load_gitignore(Path(dirpath) / ".gitignore")
        if spec is not None:
            specs.append((prefix, spec))
        active = [(p, s) for p, s in specs if prefix.startswith(p)]

        if "go.mod" in filenames and not any(
            is_excluded_dir(p) for p in PurePosixPath(rel_dir).parts if p != "."
        ):
            go_modules.add("" if rel_dir == "." else rel_dir)

        dirnames[:] = sorted(d for d in dirnames if _descend(d, prefix, active, go_modules))
        results.extend(
            f"{prefix}{name}" for name in filenames if not _ignored(active, f"{prefix}{name}")
        )
    return results


def _descend(
    name: str, prefix: str, active: list[tuple[str, pathspec.GitIgnoreSpec]], go_modules: set[str]
) -> bool:
    if _ignored(active, f"{prefix}{name}/"):
        return False
    if not is_excluded_dir(name):
        return True
    # Descend into ambiguous build-output names inside a Go module: their .go files are
    # kept by exclusion_reason; everything else there is dropped (ADR 0023).
    return name in AMBIGUOUS_DIR_NAMES and in_go_module(f"{prefix}{name}", go_modules)


def _load_gitignore(path: Path) -> pathspec.GitIgnoreSpec | None:
    try:
        lines = path.read_text("utf-8", errors="replace").splitlines()
    except OSError:
        return None  # absent or unreadable: treat as no rules
    return pathspec.GitIgnoreSpec.from_lines(lines)


def _ignored(specs: list[tuple[str, pathspec.GitIgnoreSpec]], rel: str) -> bool:
    """Git precedence: deeper .gitignore files override shallower ones; last match wins."""
    decision: bool | None = None
    for prefix, spec in specs:
        result = spec.check_file(rel[len(prefix) :])
        if result.include is not None:
            decision = result.include
    return bool(decision)
