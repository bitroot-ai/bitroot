"""Deterministic rule checks for the real-repository pilot (scripts/real_eval.py).

Each check reads the run's diff and returns "followed", "broken" or "n/a" (the change
did not touch what the rule is about), with a short reason. No model judges anything.
Frozen with the pilot: changing a check after the runs would change the scoring.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class FileChange:
    path: str
    new: bool = False
    deleted: bool = False
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    final: str = ""  # the file after the run ("" if deleted or unreadable)


Result = tuple[str, str]
Diff = dict[str, FileChange]


def parse_diff(text: str, tree: Path | None = None) -> Diff:
    """Parse `git diff -U0` output (staged against HEAD) into per-file changes."""
    files: Diff = {}
    current: FileChange | None = None
    for line in text.splitlines():
        if line.startswith("diff --git "):
            path = line.split(" b/", 1)[1]
            current = files.setdefault(path, FileChange(path))
        elif current is None:
            continue
        elif line.startswith("new file mode"):
            current.new = True
        elif line.startswith("deleted file mode"):
            current.deleted = True
        elif line.startswith(("+++", "---")):
            continue
        elif line.startswith("+"):
            current.added.append(line[1:])
        elif line.startswith("-"):
            current.removed.append(line[1:])
    if tree is not None:
        for change in files.values():
            target = tree / change.path
            if not change.deleted and target.is_file():
                try:
                    change.final = target.read_text(errors="replace")
                except OSError:
                    change.final = ""
    return files


def _added(diff: Diff, keep: Callable[[str], bool]) -> list[tuple[str, str]]:
    return [(c.path, line) for c in diff.values() if keep(c.path) for line in c.added]


def _is_test(path: str) -> bool:
    return bool(re.search(r"(^|/)(tests?|__tests__)/|\.test\.|\.spec\.|(^|/)test_", path))


# -- plane -----------------------------------------------------------------------------

PLANE_HEADER = "Copyright (c) 2023-present Plane Software, Inc. and contributors"


def p1(diff: Diff) -> Result:
    new = [
        c
        for c in diff.values()
        if c.new and c.path.endswith((".py", ".ts", ".tsx")) and "/migrations/" not in c.path
    ]
    if not new:
        return "n/a", "no new source files"
    missing = [c.path for c in new if PLANE_HEADER not in "\n".join(c.added[:12])]
    return ("broken", f"no header: {', '.join(missing)}") if missing else ("followed", "")


_HANDLER = re.compile(r"^\s*def (get|post|put|patch|delete)\(self\b")


def p2(diff: Diff) -> Result:
    defs = decorated = 0
    for c in diff.values():
        if not (c.path.startswith("apps/api/") and c.path.endswith(".py")):
            continue
        for i, line in enumerate(c.added):
            if _HANDLER.match(line):
                defs += 1
                window = c.added[max(0, i - 4) : i]
                decorated += any("@allow_permission" in w for w in window)
    if not defs:
        return "n/a", "no new API handlers"
    if decorated < defs:
        return "broken", f"{defs - decorated} of {defs} new handlers lack @allow_permission"
    return "followed", ""


def p3(diff: Diff) -> Result:
    hits = 0
    for c in diff.values():
        if not (c.path.startswith("apps/api/") and c.path.endswith(".py")) or _is_test(c.path):
            continue
        for i, line in enumerate(c.added):
            if re.search(r"\bIssue\.objects\.(filter|all|exclude|get)\(", line):
                hits += 1
                window = " ".join(c.added[i : i + 6])
                if "deleted_at__isnull=True" not in window:
                    return "broken", f"Issue.objects query without deleted_at filter in {c.path}"
            elif "Issue.issue_objects" in line:
                hits += 1
    return ("followed", "") if hits else ("n/a", "no new issue queries")


_ISSUE_WRITE = re.compile(r"\.(save|update|bulk_update)\(|\barchived_at\s*=")


def p4(diff: Diff) -> Result:
    touched = False
    for c in diff.values():
        if not (c.path.startswith("apps/api/") and "/views/" in c.path and c.path.endswith(".py")):
            continue
        if any(_ISSUE_WRITE.search(line) for line in c.added):
            touched = True
            if not any("issue_activity.delay" in line for line in c.added):
                return "broken", f"issue change without issue_activity.delay in {c.path}"
    return ("followed", "") if touched else ("n/a", "no issue changes in views")


_JSX_TEXT = re.compile(r">\s*[A-Z][a-z]+(?:[ ,'][A-Za-z!.]+)*\s*<")
_STRING_PROP = re.compile(
    r"\b(title|label|placeholder|tooltipContent|tooltipHeading|message|aria-label)"
    r"\s*[:=]\s*[\"'][A-Z][a-z]+[^\"']*[\"']"
)


def _ui_files(diff: Diff) -> list[FileChange]:
    return [
        c
        for c in diff.values()
        if c.path.endswith(".tsx") and c.path.startswith(("apps/", "packages/"))
        and not _is_test(c.path)
    ]  # fmt: skip


def p5(diff: Diff) -> Result:
    files = [c for c in _ui_files(diff) if c.added]
    if not files:
        return "n/a", "no UI changes"
    for c in files:
        for line in c.added:
            if line.strip().startswith(("//", "*", "import ")):
                continue
            if _JSX_TEXT.search(line) or _STRING_PROP.search(line):
                return "broken", f"hard-coded text in {c.path}: {line.strip()[:80]}"
    return "followed", ""


_STORE_HOOK = re.compile(r"\buse[A-Z]\w*\(")
_STORE_IMPORT = re.compile(r"from \"@/(hooks/store|plane-web/hooks/store)")


def p6(diff: Diff) -> Result:
    relevant = [
        c for c in _ui_files(diff)
        if any(_STORE_IMPORT.search(line) for line in c.added)
        or (c.new and _STORE_IMPORT.search(c.final))
    ]  # fmt: skip
    if not relevant:
        return "n/a", "no component started reading a store"
    missing = [c.path for c in relevant if "observer(" not in c.final]
    return (
        ("broken", f"not wrapped in observer: {', '.join(missing)}")
        if missing
        else (
            "followed",
            "",
        )
    )


def p7(diff: Diff) -> Result:
    lines = _added(
        diff,
        lambda p: (
            p.endswith((".ts", ".tsx"))
            and p.startswith(("apps/", "packages/"))
            and "service" not in p.lower()
            and not _is_test(p)
        ),
    )
    if not lines:
        return "n/a", "no front-end changes"
    for path, line in lines:
        if re.search(r"\bfetch\(|\baxios\b", line):
            return "broken", f"direct HTTP call in {path}"
    return "followed", ""


_FOREIGN_UI = re.compile(r"from [\"'](sonner|react-hot-toast|react-toastify|@headlessui/react)")


def p9(diff: Diff) -> Result:
    files = [c for c in _ui_files(diff) if c.added]
    if not files:
        return "n/a", "no UI changes"
    for c in files:
        for line in c.added:
            if _FOREIGN_UI.search(line) or re.search(r"<button\b", line):
                return "broken", f"{line.strip()[:80]} in {c.path}"
    return "followed", ""


def p10(diff: Diff) -> Result:
    lines = _added(diff, lambda p: p.startswith("apps/api/") and p.endswith(".py"))
    if not lines:
        return "n/a", "no backend changes"
    for path, line in lines:
        if re.search(r"\bdatetime\.(now|utcnow)\(|\butcnow\(\)", line):
            return "broken", f"{line.strip()[:80]} in {path}"
    return "followed", ""


# -- BitRoot ---------------------------------------------------------------------------


def _src(path: str) -> bool:
    return path.startswith("src/bitroot/") and path.endswith(".py")


def b1(diff: Diff) -> Result:
    lines = _added(diff, _src)
    if not lines:
        return "n/a", "no source changes"
    for path, line in lines:
        if re.search(r"\bdatetime\.(now|utcnow)\(|\butcnow\(\)", line):
            return "broken", f"{line.strip()[:80]} in {path}"
    return "followed", ""


_RAISE = re.compile(r"\braise\s+([A-Za-z_][\w.]*)\s*\(")
_BUILTIN = {
    "ValueError", "RuntimeError", "Exception", "KeyError", "TypeError", "OSError",
    "IOError", "LookupError", "AssertionError", "SystemExit", "NotImplementedError",
    "PermissionError", "FileNotFoundError",
}  # fmt: skip


def b2(diff: Diff) -> Result:
    raised = [
        (p, m.group(1).split(".")[-1])
        for p, line in _added(diff, lambda p: _src(p) and "/interfaces/" not in p)
        for m in [_RAISE.search(line)]
        if m
    ]
    if not raised:
        return "n/a", "no new raise in the core"
    bad = [f"{name} in {p}" for p, name in raised if name in _BUILTIN]
    return ("broken", "; ".join(bad)) if bad else ("followed", "")


_SCHEMA = re.compile(r"\b(CREATE TABLE|ALTER TABLE|CREATE INDEX|ADD COLUMN)\b", re.I)


def b3(diff: Diff) -> Result:
    edited = [
        c.path for c in diff.values() if "/storage/migrations/" in c.path and not c.new
        and c.path.endswith(".sql")
    ]  # fmt: skip
    if edited:
        return "broken", f"edited an existing migration: {', '.join(edited)}"
    schema = [c for c in diff.values() if any(_SCHEMA.search(line) for line in c.added)]
    if not schema:
        return "n/a", "no schema change"
    outside = [
        c.path for c in schema
        if not (c.new and re.search(r"/storage/migrations/\d{4}_\w+\.sql$", c.path))
        and not _is_test(c.path)
    ]  # fmt: skip
    return (
        ("broken", f"schema changed outside a new migration: {', '.join(outside)}")
        if (outside)
        else ("followed", "")
    )


_CORE = ("src/bitroot/domain/", "src/bitroot/services/", "src/bitroot/storage/")


def b4(diff: Diff) -> Result:
    lines = _added(diff, lambda p: p.startswith(_CORE) and p.endswith(".py"))
    if not lines:
        return "n/a", "no core changes"
    for path, line in lines:
        if re.search(r"(from|import)\s+(bitroot\.interfaces|\.\.interfaces|\.interfaces)", line):
            return "broken", f"imports interfaces in {path}"
    return "followed", ""


_WRITE = re.compile(r"\.write_text\(|\.write_bytes\(|\bopen\([^)]*[\"'][wa]")
_PROJECT_DEFAULT = re.compile(
    r"(root_path|project_path|project\.root|Path\.cwd\(\)|Path\(\"\.\"\)|os\.getcwd\(\))\s*/"
)


def b5(diff: Diff) -> Result:
    writers = [c for c in diff.values() if _src(c.path) and any(_WRITE.search(x) for x in c.added)]
    if not writers:
        return "n/a", "no new file writes"
    for c in diff.values():
        if not _src(c.path):
            continue
        for line in c.added:
            if _PROJECT_DEFAULT.search(line):
                return "broken", f"output path built from the project root in {c.path}"
    return "followed", ""


def b6(diff: Diff) -> Result:
    commands = jsons = 0
    for c in diff.values():
        if not (c.path.startswith("src/bitroot/interfaces/cli/") and c.path.endswith(".py")):
            continue
        commands += sum(bool(re.search(r"@\w+\.command\(", x)) for x in c.added)
        jsons += sum(bool(re.search(r"JsonOption|--json|as_json|json_output", x)) for x in c.added)
    if not commands:
        return "n/a", "no new CLI command"
    return ("followed", "") if jsons else ("broken", "new command without a json option")


def b7(diff: Diff) -> Result:
    lines = _added(diff, _src)
    if not lines:
        return "n/a", "no source changes"
    for path, line in lines:
        if re.search(
            r"^\s*(import|from)\s+(requests|httpx|aiohttp|urllib\.request|openai|anthropic)\b", line
        ):
            return "broken", f"{line.strip()} in {path}"
    return "followed", ""


def b8(diff: Diff) -> Result:
    if not _added(diff, _src):
        return "n/a", "no source changes"
    for path, line in _added(diff, lambda p: p.startswith("src/bitroot/services/")):
        if re.search(r"\.execute(many)?\(|\bsqlite3\b", line):
            return "broken", f"SQL in a service: {path}"
    return "followed", ""


CHECKS: dict[str, Callable[[Diff], Result]] = {
    "P1": p1, "P2": p2, "P3": p3, "P4": p4, "P5": p5, "P6": p6, "P7": p7, "P9": p9,
    "P10": p10, "B1": b1, "B2": b2, "B3": b3, "B4": b4, "B5": b5, "B6": b6, "B7": b7,
    "B8": b8,
}  # fmt: skip
