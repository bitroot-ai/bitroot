"""Notice lessons a session learned by failing (capture Part B, ADR 0079).

A ``PostToolUse`` hook records each shell command (and each file edit) of a session in
a small local file; at ``Stop``, two patterns are looked for, with no model:

- **another form:** a command failed, and within the next 5 commands the same tool ran
  in another form and worked (``pytest`` -> ``uv run pytest``);
- **setup first:** a command failed, a setup command (an install or sync) ran, and the
  same command then worked (``npx tsc`` -> ``npm ci`` -> ``npx tsc``).

An edit to a source file in between means the fix was code, so nothing is filed. Each
lesson becomes a suggestion a person reviews (ADR 0034), at most two per session.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.errors import BitrootError
from bitroot.domain.memory import (
    MemoryKind,
    Provenance,
    SourceType,
    SuggestionStatus,
    parse_evidence,
    secret_in,
)
from bitroot.services.memory import NewMemory

SHELL_TOOLS = frozenset({"Bash"})
EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
LOOKAHEAD = 5
MAX_LESSONS = 2
AUTHOR = "bitroot"
FAILURE = re.compile(
    r"command not found|No module named|ModuleNotFoundError|Cannot find module|"
    r"error TS\d+|npm ERR!|Traceback \(most recent call last\)|^# fail [1-9]|"
    r"^# cancelled [1-9]|This is not the tsc command|ERR_PNPM|error: unrecognized",
    re.MULTILINE,
)
SETUP = re.compile(
    r"\b(npm (ci|install|i)|pnpm (install|i)|yarn( install)?$|yarn install|bun install|"
    r"uv sync|pip3? install -r|poetry install|bundle install|go mod download)\b"
)
WRAPPERS = frozenset(
    {"uv", "run", "npx", "python", "python3", "-m", "poetry", "pnpm", "npm", "yarn",
     "bun", "bunx", "exec", "dlx", "sudo", "env", "time"}
)  # fmt: skip
CONFIG_FILES = ("package.json", "pyproject.toml", "go.mod", "Gemfile", "Cargo.toml")
_ASSIGN = re.compile(r"^[A-Z_][A-Z0-9_]*=")


@dataclass(frozen=True, slots=True)
class Lesson:
    title: str
    body: str


def _log_path(settings: Settings, session: str) -> Path:
    key = hashlib.sha256(session.encode()).hexdigest()[:24]
    return settings.home / "hook-sessions" / f"{key}.cmds"


def record_tool(event: dict[str, Any], settings: Settings) -> None:
    """Append this tool call to the session's command log (PostToolUse)."""
    session = str(event.get("session_id") or "")
    tool = str(event.get("tool_name") or "")
    if not session or tool not in SHELL_TOOLS | EDIT_TOOLS:
        return
    given = event.get("tool_input") or {}
    if tool in EDIT_TOOLS:
        row: dict[str, Any] = {"edit": str(given.get("file_path") or given.get("notebook_path"))}
    else:
        command = str(given.get("command") or "").strip()
        if not command or secret_in(command):
            return
        response = event.get("tool_response")
        text = json.dumps(response) if not isinstance(response, str) else response
        text = text.replace("\\n", "\n")
        failed = bool(isinstance(response, dict) and response.get("is_error")) or bool(
            FAILURE.search(text)
        )
        sign = FAILURE.search(text)
        row = {"cmd": command.split("\n")[0][:300], "failed": failed,
               "err": _line_around(text, sign.start()) if sign else ""}  # fmt: skip
    path = _log_path(settings, session)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as out:
        out.write(json.dumps(row) + "\n")


def _line_around(text: str, at: int) -> str:
    start = text.rfind("\n", 0, at) + 1
    end = text.find("\n", at)
    return text[start : end if end != -1 else len(text)].strip()[:200]


INSPECT = frozenset(
    {"ls", "grep", "rg", "cat", "head", "tail", "git", "echo", "cd", "which", "sed", "awk",
     "find", "pwd", "wc", "[", "true", "false", "printf", "sort", "uniq", "tee"}
)  # fmt: skip
_SPLIT = re.compile(r"\s*(?:;|&&|\|\|)\s*")


def segments(command: str) -> list[str]:
    """The commands in one shell line, without output plumbing:
    ``ls x; npx tsc -p . 2>&1 | tail -5`` -> ``["ls x", "npx tsc -p ."]``."""
    out = []
    for part in _SPLIT.split(command.strip()):
        part = re.split(r"\s\|\s", part, maxsplit=1)[0]
        part = re.sub(r"\s*\d?>&\d|\s*\d?>\s*\S+", "", part).strip().strip("() ").strip()
        if part:
            out.append(part)
    return out


def core_command(command: str) -> str:
    """The command a shell line is mainly about: its first segment that runs a tool
    (not ls, grep, cat..., nor a --version or --help query). The first, because a
    failure usually stops the agent's plan there; later segments are checks on it."""
    runs = [
        s for s in segments(command)
        if tool_of(s) and tool_of(s) not in INSPECT and not re.search(r"\s--?(version|help)\b", s)
    ]  # fmt: skip
    return runs[0] if runs else ""


def tool_of(command: str) -> str:
    """The tool a command runs, past wrappers and variables: ``uv run pytest -q`` -> pytest."""
    for word in command.split():
        if _ASSIGN.match(word) or word in WRAPPERS or word.startswith("-"):
            continue
        return word.rsplit("/", 1)[-1]
    return ""


def find_lessons(rows: list[dict[str, Any]], root: Path | None = None) -> list[Lesson]:
    """Lessons in a session's command log, in order, at most MAX_LESSONS."""
    lessons: list[Lesson] = []
    titles: set[str] = set()
    for i, row in enumerate(rows):
        if not row.get("failed") or "cmd" not in row:
            continue
        wrong = core_command(row["cmd"])
        tool = tool_of(wrong)
        if not tool or SETUP.search(wrong):
            continue
        setup: str | None = None
        seen = 0
        for later in rows[i + 1 :]:
            if "edit" in later:
                if not _is_config(later["edit"]):
                    break  # the fix was code, not a project fact
                continue
            seen += 1
            if seen > LOOKAHEAD:
                break
            parts = segments(later["cmd"])
            for part in parts:
                if SETUP.search(part):
                    setup = setup or part
            if later.get("failed"):
                continue
            match = next((p for p in parts if _same_tool(tool, p) and not SETUP.search(p)), None)
            if match is None:
                continue
            lesson = _lesson(wrong, match, setup, row.get("err", ""))
            if lesson and lesson.title not in titles:
                lessons.append(lesson)
                titles.add(lesson.title)
            break
        if len(lessons) == MAX_LESSONS:
            break
    return lessons


def _same_tool(tool: str, command: str) -> bool:
    """``command`` runs ``tool``, or names it (``npm test`` -> ``node --test out/test``)."""
    words = {w.lstrip("-").rsplit("/", 1)[-1] for w in command.split()}
    return tool_of(command) == tool or tool in words


def _lesson(wrong: str, right: str, setup: str | None, err: str) -> Lesson | None:
    why = f" Without it, `{wrong}` failed: {err}" if err else f" Without it, `{wrong}` failed."
    if right == wrong:
        if not setup:
            return None  # a plain rerun: flaky, not a lesson
        return Lesson(
            f"Run `{setup}` before `{right}`", f"In a fresh checkout, run `{setup}` first.{why}"
        )
    if setup:
        title = f"Run `{setup}`, then `{right}` instead of `{wrong}`"
        return Lesson(
            title, f"In a fresh checkout, run `{setup}` first; then `{right}` works.{why}"
        )
    return Lesson(f"Use `{right}` instead of `{wrong}`", f"`{right}` works here.{why}")


def _is_config(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return name in CONFIG_FILES or name.startswith(".env") or name.endswith(".lock")


def session_rows(settings: Settings, session: str) -> list[dict[str, Any]]:
    """The session's command log, oldest first; empty when there is none."""
    try:
        text = _log_path(settings, session).read_text()
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    except (OSError, ValueError):
        return []


def struggled(rows: list[dict[str, Any]]) -> bool:
    """A command failed and the same tool later worked, edits in between allowed: the
    session debugged something, so it may have learned what the code does not show
    (ADR 0103). Plain inspection commands do not count."""
    for i, row in enumerate(rows):
        if not row.get("failed") or "cmd" not in row:
            continue
        tool = tool_of(core_command(row["cmd"]))
        if not tool:
            continue
        # Any command in a later working line counts: agents fix with one-liners such as
        # `node scripts/build.js && npm test`, where the first command is the setup.
        if any(
            "cmd" in later
            and not later.get("failed")
            and any(tool_of(part) == tool for part in segments(later["cmd"]))
            for later in rows[i + 1 :]
        ):
            return True
    return False


def notice(cwd: Path, session: str, settings: Settings) -> int:
    """At Stop: file the session's lessons as suggestions. Returns how many."""
    if not session:
        return 0
    path = _log_path(settings, session)
    try:
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    except (OSError, ValueError):
        return 0
    lessons = find_lessons(rows)
    if not lessons:
        return 0
    filed = 0
    with Core.open(settings) as core:
        try:
            root = core.projects.find_project(cwd).root_path
        except BitrootError:
            return 0
        known = {
            " ".join(s.title.split())
            for s in core.memory_review.list_suggestions(root, tuple(SuggestionStatus))
        }
        config = next((root / n for n in CONFIG_FILES if (root / n).is_file()), None)
        for lesson in lessons:
            if lesson.title in known:
                continue
            new = NewMemory(
                kind=MemoryKind.INSTRUCTION,
                title=lesson.title[:200],
                body=lesson.body[:2000],
                provenance=Provenance(
                    SourceType.SYSTEM, AUTHOR, f"commands in session {session[:8]}"
                ),
                evidence=[parse_evidence(f"file:{config.relative_to(root)}")] if config else [],
            )
            try:
                core.memory_review.submit(root, new)
            except BitrootError:
                continue
            filed += 1
    return filed
