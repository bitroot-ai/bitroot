"""Squeeze noisy command output before an agent reads it (ADR 0081).

Deterministic: keep the head, the tail and every line that looks like a problem, with a
little context; drop colour codes, progress redraws and repeats. The full output is
saved, and the shortened copy says where. Opt-in with ``BITROOT_SQUEEZE=on``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from bitroot.config import Settings

MAX_LINES = 60
MAX_CHARS = 6000
HEAD = 10
TAIL = 40
CONTEXT = 2
KEEP_FILES = 50
TRACEBACK_MAX = 60

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")
PROBLEM = re.compile(
    r"error|fail|exception|traceback|assert|warning|panic|fatal|cannot|not found|"
    r"undefined|denied|refused|timed? ?out|expected|ERR!|\bE\s{2,}|[\u2717\u2716\u00d7]|"
    r"[\w./-]+\.\w+:\d+",
    re.IGNORECASE,
)
NOISY = re.compile(
    r"^(pytest|py\.test|tox|nox|jest|vitest|mocha|tsc|eslint|ruff|mypy|pyright|black|"
    r"flake8|pylint|cargo|go|make|gradle|gradlew|mvn|dotnet|swift|bundle|rspec|rake|"
    r"composer|phpunit|pip|pip3|poetry|docker|playwright|cypress|next|vite|webpack)$"
)
RUNNERS = {"npm", "pnpm", "yarn", "bun", "npx", "uv", "uvx", "python", "python3"}
FILTERED = re.compile(r"\|\s*(head|tail|grep|rg|wc|less|more|jq|sed|awk|cut|sort)\b|>\s*\S|&\s*$")


def enabled() -> bool:
    return os.environ.get("BITROOT_SQUEEZE", "").lower() in ("on", "1", "true")


# -- which commands to wrap ----------------------------------------------------------


def _first_tool(command: str) -> list[str]:
    try:
        words = shlex.split(command.split("&&")[-1].split(";")[-1].split("|")[0])
    except ValueError:
        return []
    while words and ("=" in words[0] and not words[0].startswith("-")):
        words = words[1:]  # NAME=value prefixes
    return words


def should_wrap(command: str) -> bool:
    """A test, build, install, lint or type-check run whose output is not already
    filtered by the agent."""
    text = command.strip()
    if not text or "bitroot squeeze" in text or "<<" in text or "\n" in text:
        return False
    if FILTERED.search(text):
        return False
    words = _first_tool(text)
    if not words:
        return False
    tool = Path(words[0]).name
    if NOISY.match(tool):
        return True
    if tool in RUNNERS and len(words) > 1:
        rest = [w for w in words[1:] if not w.startswith("-")]
        sub = rest[0] if rest else ""
        if tool in ("python", "python3", "uv", "uvx"):
            return "pytest" in words or "unittest" in words or sub in ("sync", "pip")
        if tool == "npx":
            return bool(sub) and bool(NOISY.match(sub))
        return sub in ("test", "install", "ci", "build", "lint", "run", "typecheck", "check")
    return False


def wrap(command: str, exe: str) -> str:
    return f"{shlex.quote(exe)} squeeze -- bash -c {shlex.quote(command)}"


# -- shortening ------------------------------------------------------------------------


@dataclass
class Squeezed:
    text: str
    shown: int
    total: int
    trimmed: bool


def clean(raw: str) -> list[str]:
    """Lines without colour codes or progress redraws (keep what a terminal shows last)."""
    text = ANSI.sub("", raw).replace("\r\n", "\n")
    return [line.rsplit("\r", 1)[-1].rstrip() for line in text.split("\n")]


def _collapse(lines: list[str]) -> list[str]:
    out: list[str] = []
    count = 1
    for i, line in enumerate(lines):
        if i + 1 < len(lines) and lines[i + 1] == line and line:
            count += 1
            continue
        out.append(f"{line}  (repeated {count} times)" if count > 1 else line)
        count = 1
    return out


def squeeze_text(raw: str) -> Squeezed:
    lines = clean(raw)
    while lines and not lines[-1]:
        lines.pop()
    total = len(lines)
    if total <= MAX_LINES and len(raw) <= MAX_CHARS:
        return Squeezed("\n".join(lines), total, total, False)
    keep = set(range(min(HEAD, total))) | set(range(max(total - TAIL, 0), total))
    in_trace = 0
    for i, line in enumerate(lines):
        if line.startswith("Traceback (most recent call last)"):
            in_trace = TRACEBACK_MAX
        if in_trace:
            keep.add(i)
            in_trace = 0 if (not line.strip() and i and lines[i - 1].strip()) else in_trace - 1
            continue
        if PROBLEM.search(line):
            keep.update(range(max(i - CONTEXT, 0), min(i + CONTEXT + 1, total)))
    out: list[str] = []
    shown = 0
    i = 0
    while i < total:
        if i in keep:
            j = i
            while j < total and j in keep:
                j += 1
            block = _collapse(lines[i:j])
            out.extend(block)
            shown += j - i
            i = j
        else:
            j = i
            while j < total and j not in keep:
                j += 1
            out.append(f"… {j - i} line{'s' if j - i != 1 else ''} trimmed by BitRoot …")
            i = j
    if shown >= total:
        return Squeezed("\n".join(lines), total, total, False)
    return Squeezed("\n".join(out), shown, total, True)


# -- running ---------------------------------------------------------------------------


def _outputs(settings: Settings) -> Path:
    return settings.home / "outputs"


def save_full(raw: str, settings: Settings) -> Path:
    folder = _outputs(settings)
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()[:16]
    target = folder / f"{time.strftime('%Y%m%d-%H%M%S')}-{digest}.log"
    target.write_text(raw, encoding="utf-8")
    for old in sorted(folder.glob("*.log"))[:-KEEP_FILES]:
        old.unlink(missing_ok=True)
    return target


def _record(settings: Settings, result: Squeezed, raw_chars: int, out_chars: int) -> None:
    stats = _outputs(settings) / "stats.jsonl"
    stats.parent.mkdir(parents=True, exist_ok=True)
    row = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "lines": result.total,
           "shown": result.shown, "chars": raw_chars, "out_chars": out_chars}  # fmt: skip
    with stats.open("a") as f:
        f.write(json.dumps(row) + "\n")


def run(argv: list[str], settings: Settings) -> tuple[int, str]:
    """Run ``argv``; returns its exit code and the (possibly shortened) output."""
    done = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    raw = done.stdout.decode("utf-8", errors="replace")
    result = squeeze_text(raw)
    if not result.trimmed:
        return done.returncode, raw
    path = save_full(raw, settings)
    text = (
        f"{result.text}\n[BitRoot shortened this output: {result.shown} of {result.total} "
        f"lines shown. Full output: {path}]"
    )
    _record(settings, result, len(raw), len(text))
    return done.returncode, text


def stats(settings: Settings) -> dict[str, int]:
    path = _outputs(settings) / "stats.jsonl"
    rows = []
    if path.exists():
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return {
        "runs_shortened": len(rows),
        "chars_before": sum(r["chars"] for r in rows),
        "chars_after": sum(r["out_chars"] for r in rows),
    }
