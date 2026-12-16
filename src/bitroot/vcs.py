"""Read-only access to a project's Git history.

BitRoot never writes to a repository: every command here only reads (``diff``, ``log``,
``rev-parse``, ``merge-base``, ``cat-file``, ``ls-files``). Paths are relative to the project root,
which may be a sub-directory of the repository (``git -C root … --relative``).

A *diff spec* says which two versions to compare:

=================  ===========================================================
``None``           working tree (including untracked files) against ``HEAD``
``staged=True``    the staging area against ``HEAD``
``REV``            the commit against its first parent (root commit: empty tree)
``A..B``           ``A`` against ``B``
``A...B``          the merge base of ``A`` and ``B`` against ``B``
=================  ===========================================================
"""

from __future__ import annotations

import os
import re
import select
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from bitroot.domain.errors import GitError, InvalidInputError
from bitroot.domain.git_history import GitCommit

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # git's well-known empty tree
MAX_BLOB_BYTES = 1024 * 1024  # same limit as the scanner: larger files are not parsed
# How long a blob read waits for `git cat-file` to answer before giving up: a stuck git
# (seen intermittently in the test suite) must not hang an agent's hook forever.
BLOB_TIMEOUT_S = 20.0
_TIMEOUT_SECONDS = 60
_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_SAFE_REV = re.compile(r"^[^\s\-:][^\s:]*$")  # no options, whitespace or path syntax
_DIFF_OPTIONS = (
    "--no-color",
    "--no-ext-diff",
    "--no-textconv",
    "--relative",
    "-M",
)


class SpecKind(StrEnum):
    WORKTREE = "worktree"
    STAGED = "staged"
    COMMIT = "commit"
    RANGE = "range"


@dataclass(frozen=True, slots=True)
class DiffSpec:
    """Two resolved versions. ``new`` is None for the working tree, ``":"`` for the
    staging area, otherwise a commit id; ``old`` is a commit id or the empty tree."""

    kind: SpecKind
    label: str  # what the user asked for, e.g. "working tree vs HEAD", "a1b2c3d..HEAD"
    old: str
    new: str | None
    old_label: str
    new_label: str


class DiffStatus(StrEnum):
    ADDED = "added"
    MODIFIED = "modified"
    DELETED = "deleted"
    RENAMED = "renamed"
    COPIED = "copied"
    TYPE_CHANGED = "type_changed"


_STATUS = {
    "A": DiffStatus.ADDED,
    "M": DiffStatus.MODIFIED,
    "D": DiffStatus.DELETED,
    "R": DiffStatus.RENAMED,
    "C": DiffStatus.COPIED,
    "T": DiffStatus.TYPE_CHANGED,
}


@dataclass(frozen=True, slots=True)
class Hunk:
    """A changed region (``-U0``: no context lines). A count of 0 means the region is
    empty on that side, positioned after line ``start``."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int

    @property
    def old_lines(self) -> range:
        return range(self.old_start, self.old_start + self.old_count)

    @property
    def new_lines(self) -> range:
        return range(self.new_start, self.new_start + self.new_count)


@dataclass(frozen=True, slots=True)
class FileDiff:
    status: DiffStatus
    old_path: str | None  # None when added
    new_path: str | None  # None when deleted
    hunks: list[Hunk] = field(default_factory=list)
    binary: bool = False
    similarity: int | None = None  # renames and copies: percent, from git
    untracked: bool = False

    @property
    def path(self) -> str:
        """The file's current name (its old name if it was deleted)."""
        return self.new_path or self.old_path or ""

    @property
    def old_changed(self) -> set[int]:
        return {n for h in self.hunks for n in h.old_lines}

    @property
    def new_changed(self) -> set[int]:
        return {n for h in self.hunks for n in h.new_lines}


class GitRepository:
    """A read-only view of the repository containing ``root``."""

    def __init__(self, root: Path) -> None:
        git = shutil.which("git")
        if git is None:
            raise GitError("git is not installed or not on PATH")
        self._git = git
        self.root = root
        self._batch: subprocess.Popen[bytes] | None = None
        inside = self._run("rev-parse", "--is-inside-work-tree", check=False)
        if inside.returncode != 0 or inside.stdout.strip() != b"true":
            detail = _stderr(inside) or "not a git work tree"
            raise GitError(f"{root} is not inside a git work tree ({detail})")

    # -- specs -------------------------------------------------------------------------

    def resolve_spec(self, spec: str | None = None, staged: bool = False) -> DiffSpec:
        if staged and spec:
            raise InvalidInputError("Use either a revision/range or --staged, not both")
        head = self._commit("HEAD", required=False)
        if staged:
            return DiffSpec(
                SpecKind.STAGED, "staged changes vs HEAD", head or EMPTY_TREE, ":", _short(head),
                "staging area",
            )  # fmt: skip
        if not spec:
            return DiffSpec(
                SpecKind.WORKTREE, "working tree vs HEAD", head or EMPTY_TREE, None, _short(head),
                "working tree",
            )  # fmt: skip
        for separator in ("...", ".."):
            if separator in spec:
                left, _, right = spec.partition(separator)
                old = self._need(left or "HEAD")
                new = self._need(right or "HEAD")
                if separator == "...":
                    base = self._run("merge-base", old, new, check=False)
                    if base.returncode != 0:
                        raise GitError(f"'{left}' and '{right}' have no common ancestor")
                    old = base.stdout.decode().strip()
                return DiffSpec(SpecKind.RANGE, spec, old, new, _short(old), _short(new))
        commit = self._need(spec)
        parents = self._run("rev-list", "--parents", "-n", "1", commit).stdout.decode().split()
        parent = parents[1] if len(parents) > 1 else EMPTY_TREE
        return DiffSpec(
            SpecKind.COMMIT, spec, parent, commit,
            _short(parent) if parent != EMPTY_TREE else "(empty)", _short(commit),
        )  # fmt: skip

    def subject(self, commit: str) -> str | None:
        """First line of a commit message (None for the working tree / index)."""
        if commit in (":", EMPTY_TREE):
            return None
        out = self._run("log", "-1", "--format=%s", commit, check=False)
        if out.returncode != 0:
            return None
        return out.stdout.decode(errors="replace").strip() or None

    # -- history -----------------------------------------------------------------------

    def head(self) -> str | None:
        return self._commit("HEAD", required=False)

    def is_ancestor(self, older: str, newer: str) -> bool:
        if not (_SAFE_REV.match(older) and _SAFE_REV.match(newer)):
            return False
        out = self._run("merge-base", "--is-ancestor", older, newer, check=False)
        return out.returncode == 0

    def commits(self, head: str, exclude: str | None = None, limit: int = 5000) -> list[GitCommit]:
        """Non-merge commits reachable from ``head`` (minus those reachable from
        ``exclude``), newest first, with the project-relative paths each touched.
        Commits that touch nothing inside the project are omitted."""
        revs = [self._need(head)]
        if exclude:
            revs.append("^" + self._need(exclude))
        out = self._run(
            "log", "--no-merges", "--no-renames", "--relative", "--name-only", "-z",
            "--format=%x1e%H%x1f%ct%x1f%s", f"--max-count={limit}", *revs, "--", ".",
        )  # fmt: skip
        commits: list[GitCommit] = []
        for record in out.stdout.split(b"\x1e")[1:]:
            header, _, rest = record.partition(b"\0")
            sha, _, tail = header.partition(b"\x1f")
            stamp, _, subject = tail.partition(b"\x1f")
            paths = [p.decode(errors="replace") for p in rest.strip(b"\n").split(b"\0") if p]
            paths = [p.lstrip("\n") for p in paths]
            if not paths:
                continue
            commits.append(
                GitCommit(
                    sha=sha.decode(),
                    committed_at=datetime.fromtimestamp(int(stamp), tz=UTC),
                    subject=subject.decode(errors="replace").strip()[:300],
                    files=sorted(set(paths)),
                )
            )
        return commits

    # -- diffs -------------------------------------------------------------------------

    def diff(self, spec: DiffSpec) -> list[FileDiff]:
        if spec.kind is SpecKind.WORKTREE:
            sides = [spec.old]
        elif spec.kind is SpecKind.STAGED:
            sides = ["--cached", spec.old]
        else:
            sides = [spec.old, spec.new or "HEAD"]
        names = self._run("diff", "-z", "--name-status", *_DIFF_OPTIONS, *sides, "--")
        patch = self._run(
            "diff", "-U0", "--src-prefix=a/", "--dst-prefix=b/", *_DIFF_OPTIONS, *sides, "--"
        )
        entries = _parse_name_status(names.stdout)
        sections = _parse_patch(patch.stdout)
        if len(entries) != len(sections):
            raise GitError(
                f"Unexpected git output: {len(entries)} changed files but {len(sections)} patches"
            )
        diffs = [
            FileDiff(e.status, e.old_path, e.new_path, hunks, binary, e.similarity)
            for e, (hunks, binary) in zip(entries, sections, strict=True)
        ]
        if spec.kind is SpecKind.WORKTREE:
            diffs.extend(self._untracked())
        return diffs

    def read(self, spec: DiffSpec, path: str, side: str) -> bytes | None:
        """File content on the ``"old"`` or ``"new"`` side; None when absent or too big."""
        if side == "new" and spec.new is None:  # the working tree
            target = self.root / path
            try:
                if not target.is_file() or target.stat().st_size > MAX_BLOB_BYTES:
                    return None
                return target.read_bytes()
            except OSError:
                return None
        rev = spec.old if side == "old" else spec.new
        if rev == EMPTY_TREE:
            return None
        if "\n" in path:
            return None
        return self._blob(f":./{path}" if rev == ":" else f"{rev}:./{path}")

    def close(self) -> None:
        """Stop the blob reader, if one was started."""
        batch, self._batch = self._batch, None
        if batch is not None:
            if batch.stdin:
                batch.stdin.close()
            try:
                batch.wait(timeout=5)
            except subprocess.TimeoutExpired:
                batch.kill()

    def __enter__(self) -> GitRepository:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _blob(self, obj: str) -> bytes | None:
        """One long-lived ``git cat-file --batch`` serves every read (one process
        instead of two per file)."""
        if self._batch is None:
            self._batch = subprocess.Popen(
                [self._git, "-C", str(self.root), "cat-file", "--batch"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=_env(),
            )
        batch = self._batch
        assert batch.stdin is not None and batch.stdout is not None
        try:
            batch.stdin.write(obj.encode() + b"\n")
            batch.stdin.flush()
            ready, _, _ = select.select([batch.stdout], [], [], BLOB_TIMEOUT_S)
            if not ready:
                batch.kill()  # stuck: no point waiting for a clean exit
                raise OSError(f"no answer for {obj!r} in {BLOB_TIMEOUT_S:.0f} s")
            header = batch.stdout.readline().split()
            if len(header) != 3:  # "<name> missing" / "ambiguous"
                return None
            size = int(header[2])
            data = batch.stdout.read(size + 1)[:size]  # content + trailing newline
        except (OSError, ValueError) as exc:
            self.close()
            raise GitError(f"git cat-file failed: {exc}") from exc
        if header[1] != b"blob" or size > MAX_BLOB_BYTES:
            return None
        return data

    # -- internals ---------------------------------------------------------------------

    def _untracked(self) -> list[FileDiff]:
        out = self._run("ls-files", "-z", "--others", "--exclude-standard")
        diffs: list[FileDiff] = []
        for path in (p for p in os.fsdecode(out.stdout).split("\0") if p):
            lines = 0
            try:
                data = (self.root / path).read_bytes()[: MAX_BLOB_BYTES + 1]
                binary = b"\0" in data[:8000]
                lines = data.count(b"\n") + (0 if data.endswith(b"\n") or not data else 1)
            except OSError:
                binary = False
            hunks = [] if binary or not lines else [Hunk(0, 0, 1, lines)]
            diffs.append(
                FileDiff(DiffStatus.ADDED, None, path, hunks, binary, None, untracked=True)
            )
        return diffs

    def _need(self, rev: str) -> str:
        commit = self._commit(rev, required=True)
        assert commit is not None
        return commit

    def _commit(self, rev: str, required: bool = True) -> str | None:
        if not _SAFE_REV.match(rev):
            raise InvalidInputError(f"Not a revision: '{rev}'")
        out = self._run("rev-parse", "--verify", "--quiet", "--end-of-options",
                        f"{rev}^{{commit}}", check=False)  # fmt: skip
        if out.returncode != 0:
            if required:
                raise InvalidInputError(f"Unknown revision '{rev}'")
            return None
        return out.stdout.decode().strip()

    def _run(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[bytes]:
        config = ["-c", "core.quotepath=off"]
        command = [self._git, "--no-pager", "-C", str(self.root), *config, *args]
        try:
            proc = subprocess.run(
                command, capture_output=True, timeout=_TIMEOUT_SECONDS, check=False, env=_env()
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise GitError(f"git {args[0]} failed: {exc}") from exc
        if check and proc.returncode != 0:
            raise GitError(f"git {args[0]} failed: {_stderr(proc) or proc.returncode}")
        return proc


@dataclass(frozen=True, slots=True)
class _Entry:
    status: DiffStatus
    old_path: str | None
    new_path: str | None
    similarity: int | None


def _parse_name_status(raw: bytes) -> list[_Entry]:
    fields = os.fsdecode(raw).split("\0")
    entries: list[_Entry] = []
    i = 0
    while i < len(fields) and fields[i]:
        code = fields[i]
        letter = code[0]
        status = _STATUS.get(letter, DiffStatus.MODIFIED)
        if letter in "RC":
            old, new = fields[i + 1], fields[i + 2]
            entries.append(_Entry(status, old, new, int(code[1:] or 0)))
            i += 3
            continue
        path = fields[i + 1]
        if status is DiffStatus.ADDED:
            entries.append(_Entry(status, None, path, None))
        elif status is DiffStatus.DELETED:
            entries.append(_Entry(status, path, None, None))
        else:
            entries.append(_Entry(status, path, path, None))
        i += 2
    return entries


def _parse_patch(raw: bytes) -> list[tuple[list[Hunk], bool]]:
    """Hunks per file section, in output order. Body lines are skipped by count, so a
    removed line that looks like a header (``--- a/x``) cannot be misread."""
    sections: list[tuple[list[Hunk], bool]] = []
    old_left = new_left = 0
    for line in raw.split(b"\n"):
        if old_left or new_left:
            if line.startswith(b"-"):
                old_left -= 1
            elif line.startswith(b"+"):
                new_left -= 1
            continue  # "\ No newline at end of file" and the like
        if line.startswith(b"diff --git ") or line.startswith(b"diff --cc "):
            sections.append(([], False))
        elif not sections:
            continue
        elif line.startswith(b"Binary files ") or line == b"GIT binary patch":
            sections[-1] = (sections[-1][0], True)
        elif line.startswith(b"@@"):
            match = _HUNK.match(line.decode("utf-8", errors="replace"))
            if match is None:
                continue
            a, b, c, d = match.groups()
            hunk = Hunk(int(a), 1 if b is None else int(b), int(c), 1 if d is None else int(d))
            sections[-1][0].append(hunk)
            old_left, new_left = hunk.old_count, hunk.new_count
    return sections


def _env() -> dict[str, str]:
    return {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C"}


def _short(commit: str | None) -> str:
    return commit[:12] if commit else "(no commits)"


def _stderr(proc: subprocess.CompletedProcess[bytes]) -> str:
    return proc.stderr.decode(errors="replace").strip().splitlines()[-1:][0] if proc.stderr else ""
