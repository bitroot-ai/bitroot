"""Session handover: the next session knows what the last one decided, tried and left
open (ADR 0093). Opt-in with ``BITROOT_HANDOVER=on`` until measured (HANDOVER_PLAN.md).

- While a session works, ``record_tool`` (PostToolUse) notes the files it reads and
  edits and the commands that fail, with no model call.
- At Stop, ``ask`` asks the agent once, without tools, for up to 6 HANDOVER lines;
  on the stop that follows, ``save_reply`` parses them and stores the handover with the
  recorded part, per project and git branch, apart from team memory.
- The next session's first briefing gets ``briefing_section``: the latest handover on
  the branch (under 7 days old), labelled as unverified notes.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
from collections import Counter
from pathlib import Path
from typing import Any

from bitroot.config import Settings
from bitroot.domain.memory import secret_in
from bitroot.interfaces.notice import FAILURE

READ_TOOLS = frozenset({"Read"})
EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
SHELL_TOOLS = frozenset({"Bash"})
MIN_CALLS = 10
MAX_LINES = 6
MAX_FILES = 8
KEEP = 5
MAX_AGE_DAYS = 14
BRIEF_AGE_DAYS = 7
MAX_CHARS = 800
KINDS = ("open", "tried", "decided", "note")
SECTION = "From the last session on this branch (unverified notes, {age}):"

ASK = (
    "Before you finish, reply without using tools with a handover for the next session "
    "on this work: up to 6 lines, each exactly\n"
    "HANDOVER: kind — text — file\n"
    "kind is decided (a choice and why), tried (an approach that failed, and why), open "
    "(unfinished work or a known problem) or note. file is the most relevant file, or -. "
    "Only what the code and git history do not already show. If nothing, reply "
    "HANDOVER: none."
)
_SEP = re.compile(r"\s+[\u2014\u2013-]{1,2}\s+")  # em dash, en dash or hyphen
LINE = re.compile(r"^\s*[-*]?\s*HANDOVER:\s*(.+)$", re.IGNORECASE | re.MULTILINE)


def enabled() -> bool:
    return os.environ.get("BITROOT_HANDOVER", "").lower() in ("on", "1", "true")


# -- the session log -------------------------------------------------------------------


def _key(session: str) -> str:
    return hashlib.sha256(session.encode()).hexdigest()[:24]


def _log(settings: Settings, session: str) -> Path:
    return settings.home / "hook-sessions" / f"{_key(session)}.handover"


def _asked(settings: Settings, session: str) -> Path:
    return settings.home / "hook-sessions" / f"{_key(session)}.handover-asked"


def record_tool(event: dict[str, Any], settings: Settings) -> None:
    """PostToolUse: note a read, an edit or a failed command."""
    session = str(event.get("session_id") or "")
    tool = str(event.get("tool_name") or "")
    if not enabled() or not session:
        return
    given = event.get("tool_input") or {}
    row: dict[str, Any] = {"tool": tool}
    if tool in READ_TOOLS | EDIT_TOOLS:
        row["path"] = str(given.get("file_path") or given.get("notebook_path") or "")
    elif tool in SHELL_TOOLS:
        command = str(given.get("command") or "").strip().split("\n")[0][:200]
        response = event.get("tool_response")
        text = response if isinstance(response, str) else json.dumps(response)
        failed = bool(isinstance(response, dict) and response.get("is_error")) or bool(
            FAILURE.search(text.replace("\\n", "\n"))
        )
        if failed and command and not secret_in(command):
            row["failed"] = command
    path = _log(settings, session)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as out:
        out.write(json.dumps(row) + "\n")


def _rows(settings: Settings, session: str) -> list[dict[str, Any]]:
    try:
        lines = _log(settings, session).read_text().splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


# -- asking and saving at Stop ------------------------------------------------------------


def _project_root(cwd: Path, settings: Settings) -> Path | None:
    from bitroot.core import Core
    from bitroot.domain.errors import BitrootError

    with Core.open(settings) as core:
        try:
            return core.projects.find_project(cwd).root_path
        except BitrootError:
            return None


def ask(event: dict[str, Any], settings: Settings) -> str | None:
    """Stop (first): the handover question, once per working session; else None."""
    session = str(event.get("session_id") or "")
    if not enabled() or not session or event.get("stop_hook_active"):
        return None
    marker = _asked(settings, session)
    if marker.exists():
        return None
    rows = _rows(settings, session)
    worked = any(r.get("tool") in EDIT_TOOLS for r in rows) or len(rows) >= MIN_CALLS
    if not worked or _project_root(_cwd(event), settings) is None:
        return None
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("asked")
    return ASK


def parse(text: str) -> list[dict[str, str]]:
    """The well-formed HANDOVER lines of a reply, at most 6."""
    out: list[dict[str, str]] = []
    for match in LINE.finditer(text or ""):
        parts = [p.strip() for p in _SEP.split(match.group(1), maxsplit=2)]
        kind = parts[0].lower()
        if kind == "none" or kind not in KINDS or len(parts) < 2 or len(parts[1]) < 3:
            continue
        if secret_in(parts[1]):
            continue
        file = parts[2] if len(parts) > 2 and parts[2] not in ("-", "") else ""
        out.append({"kind": kind, "text": parts[1][:300], "file": file[:200]})
        if len(out) >= MAX_LINES:
            break
    return out


def save_reply(event: dict[str, Any], settings: Settings) -> bool:
    """Stop (after the question): store the handover; True when one was stored."""
    session = str(event.get("session_id") or "")
    if not enabled() or not session or not event.get("stop_hook_active"):
        return False
    if not _asked(settings, session).exists():
        return False
    root = _project_root(_cwd(event), settings)
    if root is None:
        return False
    rows = _rows(settings, session)
    lines = parse(str(event.get("last_assistant_message") or ""))
    files = _files(rows, root)
    failed = list(dict.fromkeys(r["failed"] for r in rows if r.get("failed")))[:3]
    if not lines and not files:
        return False
    branch, commit = _git(root)
    entry = {"at": time.time(), "session": _key(session), "branch": branch, "commit": commit,
             "lines": lines, "files": files, "failed": failed}  # fmt: skip
    _store(settings, root, branch, entry)
    _log(settings, session).unlink(missing_ok=True)
    return True


def _files(rows: list[dict[str, Any]], root: Path) -> list[dict[str, Any]]:
    use: Counter[str] = Counter()
    edited: set[str] = set()
    for r in rows:
        raw = r.get("path")
        if not raw:
            continue
        try:
            rel = Path(raw).resolve().relative_to(root.resolve()).as_posix()
        except (ValueError, OSError):
            continue
        use[rel] += 1
        if r.get("tool") in EDIT_TOOLS:
            edited.add(rel)
    ranked = sorted(use, key=lambda p: (p not in edited, -use[p], p))[:MAX_FILES]
    return [{"path": p, "edited": p in edited} for p in ranked]


def _git(root: Path) -> tuple[str, str]:
    def run(*args: str) -> str:
        try:
            done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                                  timeout=10)  # fmt: skip
        except (OSError, subprocess.SubprocessError):
            return ""
        return done.stdout.strip() if done.returncode == 0 else ""

    return run("rev-parse", "--abbrev-ref", "HEAD") or "HEAD", run("rev-parse", "--short", "HEAD")


def _cwd(event: dict[str, Any]) -> Path:
    return Path(str(event.get("cwd") or os.getcwd()))


# -- the store: per project and branch, perishable -----------------------------------------


def _store_file(settings: Settings, root: Path, branch: str) -> Path:
    project = hashlib.sha256(str(root.resolve()).encode()).hexdigest()[:16]
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", branch)[:80] or "HEAD"
    return settings.home / "handovers" / project / f"{safe}.jsonl"


def load(settings: Settings, root: Path, branch: str | None = None) -> list[dict[str, Any]]:
    """Handovers for this project and branch (the current one by default), newest first,
    without those past their age limit."""
    branch = branch or _git(root)[0]
    try:
        lines = _store_file(settings, root, branch).read_text().splitlines()
    except OSError:
        return []
    cutoff = time.time() - MAX_AGE_DAYS * 86400
    out = []
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("at", 0) >= cutoff:
            out.append(entry)
    return sorted(out, key=lambda e: -float(e.get("at", 0)))


def _store(settings: Settings, root: Path, branch: str, entry: dict[str, Any]) -> None:
    kept = [entry, *load(settings, root, branch)][:KEEP]
    path = _store_file(settings, root, branch)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in reversed(kept)))


def clear(settings: Settings, root: Path, branch: str | None = None) -> int:
    """Remove this branch's handovers; how many were removed."""
    found = len(load(settings, root, branch))
    _store_file(settings, root, branch or _git(root)[0]).unlink(missing_ok=True)
    return found


# -- briefing the next session ----------------------------------------------------------------


def _age(seconds: float) -> str:
    hours = seconds / 3600
    if hours < 1:
        return "under an hour ago"
    if hours < 48:
        return f"{int(hours)} h ago"
    return f"{int(hours / 24)} days ago"


def render(entry: dict[str, Any], now: float | None = None) -> str:
    age = _age((now or time.time()) - float(entry.get("at", 0)))
    lines = [SECTION.format(age=age)]
    order = {k: i for i, k in enumerate(KINDS)}
    for item in sorted(entry.get("lines", []), key=lambda i: order.get(i["kind"], 9)):
        where = f" ({item['file']})" if item.get("file") else ""
        lines.append(f"- {item['kind']}: {item['text']}{where}")
    for command in entry.get("failed", []):
        lines.append(f"- failed command: `{command}`")
    files = entry.get("files", [])
    if files:
        named = [f["path"] + (" (edited)" if f.get("edited") else "") for f in files]
        lines.append("- files it worked in: " + ", ".join(named))
    text = ""
    for line in lines:
        if len(text) + len(line) + 1 > MAX_CHARS:
            break
        text += ("\n" if text else "") + line
    return text


def briefing_section(root: Path, settings: Settings, now: float | None = None) -> str | None:
    """The section for a new session's first briefing, or None."""
    if not enabled():
        return None
    entries = load(settings, root)
    if not entries:
        return None
    latest = entries[0]
    if (now or time.time()) - float(latest.get("at", 0)) > BRIEF_AGE_DAYS * 86400:
        return None
    return render(latest, now)
