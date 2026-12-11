"""Spend fewer tokens reading (ADR 0080): read one symbol, and do not re-read a file
that has not changed in this session. Opt-in with ``BITROOT_SAVE=on`` until measured."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from bitroot.config import Settings
from bitroot.parser import get_parser
from bitroot.scanner.languages import detect_language

MAX_MATCHES = 3
READ_TOOL = "Read"


def enabled() -> bool:
    return os.environ.get("BITROOT_SAVE", "").lower() in ("on", "1", "true")


def symbol_source(path: Path, name: str) -> list[dict[str, Any]]:
    """The source of the symbols called ``name`` (bare or qualified) in ``path`` as it
    is on disk now, numbered, at most MAX_MATCHES. Empty when none match."""
    parser = get_parser(detect_language(path.name))
    if parser is None:
        raise ValueError(f"{path.name}: no parser for this kind of file")
    data = path.read_bytes()
    parsed = parser.parse(path.name, data)
    wanted = name.strip()
    found = [s for s in parsed.symbols if wanted in (s.qualified_name, s.name)]
    lines = data.decode("utf-8", errors="replace").splitlines()
    out = []
    for symbol in found[:MAX_MATCHES]:
        body = lines[symbol.start_line - 1 : symbol.end_line]
        numbered = "\n".join(f"{symbol.start_line + i:>5}  {text}" for i, text in enumerate(body))
        out.append(
            {"symbol": symbol.qualified_name, "kind": symbol.kind.value,
             "lines": f"{symbol.start_line}-{symbol.end_line}", "source": numbered}
        )  # fmt: skip
    return out


def symbol_names(path: Path) -> list[str]:
    """Qualified names in ``path``, to suggest when a name does not match."""
    parser = get_parser(detect_language(path.name))
    if parser is None:
        return []
    return [s.qualified_name for s in parser.parse(path.name, path.read_bytes()).symbols]


# -- the repeat-read guard (Claude Code: PreToolUse / PostToolUse on Read) --------------


def _reads_file(settings: Settings, session: str) -> Path:
    key = hashlib.sha256(session.encode()).hexdigest()[:24]
    return settings.home / "hook-sessions" / f"{key}.reads"


def _stamp(path: Path, given: dict[str, Any]) -> str | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return f"{st.st_size}:{st.st_mtime_ns}:{given.get('offset')}:{given.get('limit')}"


def _load(settings: Settings, session: str) -> dict[str, Any]:
    try:
        return dict(json.loads(_reads_file(settings, session).read_text()))
    except (OSError, ValueError):
        return {}


def _save(settings: Settings, session: str, state: dict[str, Any]) -> None:
    target = _reads_file(settings, session)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(state))


def note_read(event: dict[str, Any], settings: Settings) -> None:
    """PostToolUse: remember that this range of this file was read, as it was."""
    session = str(event.get("session_id") or "")
    given = event.get("tool_input") or {}
    if not enabled() or not session or event.get("tool_name") != READ_TOOL:
        return
    path = Path(str(given.get("file_path") or ""))
    stamp = _stamp(path, given)
    if stamp is None:
        return
    state = _load(settings, session)
    state[str(path)] = {"stamp": stamp, "refused": False}
    _save(settings, session, state)


def check_read(event: dict[str, Any], settings: Settings) -> str | None:
    """PreToolUse: the reason to refuse a repeat read of an unchanged file, once; None
    lets the read through."""
    session = str(event.get("session_id") or "")
    given = event.get("tool_input") or {}
    if not enabled() or not session or event.get("tool_name") != READ_TOOL:
        return None
    path = Path(str(given.get("file_path") or ""))
    state = _load(settings, session)
    seen = state.get(str(path))
    if not seen or seen.get("stamp") != _stamp(path, given) or seen.get("refused"):
        return None  # first read, changed since, or the agent insisted
    seen["refused"] = True
    _save(settings, session, state)
    return (
        f"You already read {path.name} earlier in this session and it has not changed "
        "since. Use what you read. For one function, use BitRoot's read_symbol. If that "
        "read is no longer in your context, request it again and it will go through."
    )
