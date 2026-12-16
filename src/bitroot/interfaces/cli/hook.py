"""`bitroot hook`: the prompt-hook adapter for coding agents (ADR 0030, 0033, 0038).

Claude Code and Codex run it on every prompt (``UserPromptSubmit``), Gemini CLI before
every turn (``BeforeAgent``), the Copilot CLI on every prompt (``userPromptSubmitted``)
and Cursor on every prompt (``beforeSubmitPrompt``), each with the event as JSON on
stdin; what it prints is added to the agent's context (ADR 0056). What the briefing
contains is agent-neutral (``interfaces/briefing.py``); this module knows the hook
event and output format and how to install the hook in each agent's user settings.

The hook never blocks the user: outside a registered project, with ``BITROOT_HOOK=off``,
or on any error it prints nothing and exits 0 (errors go to ``hook.log``).
"""

from __future__ import annotations

import json
import os
import shlex
import sys
import tempfile
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any

import typer

from bitroot.config import Settings
from bitroot.interfaces import handover, reminders
from bitroot.interfaces.briefing import log_error, prompt_briefing
from bitroot.interfaces.capture import capture_prompt, listen, logs_commands, record_reply
from bitroot.interfaces.capture import mode as capture_mode
from bitroot.interfaces.notice import notice, record_tool
from bitroot.interfaces.reminders import edit_reminder
from bitroot.interfaces.savings import check_read, note_read


class Action(StrEnum):
    run = "run"
    install = "install"
    uninstall = "uninstall"


def hook(
    action: Annotated[
        Action,
        typer.Argument(
            help="run: what Claude Code calls (reads the prompt event on stdin). "
            "install / uninstall: add or remove the hook in the agent's user settings."
        ),
    ] = Action.run,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Install without asking.")] = False,
    agent: Annotated[
        str, typer.Option(help="For install / uninstall: claude (Claude Code) or codex.")
    ] = "claude",
    tools: Annotated[
        bool,
        typer.Option(
            "--tools",
            help="Claude Code only: also add hooks on Read, Bash and edits (ADRs 0079, 0080).",
        ),
    ] = False,
) -> None:
    """Brief a coding agent on each new task in a BitRoot project (a prompt hook).

    Claude Code and Codex call it the same way (a UserPromptSubmit hook).

    `bitroot setup` installs it. It does nothing outside BitRoot projects, and
    BITROOT_HOOK=off turns it off without uninstalling."""
    if action is Action.install and tools:
        from bitroot.interfaces.cli.setup import bitroot_executable

        typer.echo(install_tool_hooks(bitroot_executable()))
        return
    if action is Action.install:
        from bitroot.interfaces.cli.setup import bitroot_executable

        target = _target(agent)
        link = install(bitroot_executable(), yes, sys.stdin.isatty(), target)
        typer.echo(f"{link.status}: {link.detail}" if link.detail else link.status)
        if link.note:
            typer.echo(link.note)
        raise typer.Exit(code=1 if link.status == "failed" else 0)
    if action is Action.uninstall:
        typer.echo(uninstall(_target(agent)))
        return
    settings = Settings.from_env()
    event: dict[str, Any] = {}
    try:
        event = json.loads(sys.stdin.read() or "{}")
        if _event_name(event) == PRE_TOOL_EVENT:
            rewritten = _squeezed_command(event)  # ADR 0081, opt-in until measured
            if rewritten:
                typer.echo(json.dumps({"hookSpecificOutput": {
                    "hookEventName": PRE_TOOL_EVENT,
                    "updatedInput": {**event["tool_input"], "command": rewritten}}}))  # fmt: skip
                return
            reminder = edit_reminder(event, settings)  # ADR 0092, opt-in until measured
            if reminder:
                typer.echo(json.dumps({"hookSpecificOutput": {
                    "hookEventName": PRE_TOOL_EVENT, "additionalContext": reminder}}))  # fmt: skip
                return
            reason = check_read(event, settings)  # repeat-read guard (ADR 0080)
            if reason:
                typer.echo(json.dumps({"hookSpecificOutput": {
                    "hookEventName": PRE_TOOL_EVENT, "permissionDecision": "deny",
                    "permissionDecisionReason": reason}}))  # fmt: skip
            return
        if _event_name(event) == POST_TOOL_EVENT:
            handover.record_tool(event, settings)  # ADR 0093, opt-in until measured
            note_read(event, settings)
            if logs_commands():
                record_tool(event, settings)  # capture Part B (ADR 0079), opt-in until measured
            return
        if _event_name(event) == STOP_EVENT:
            if event.get("stop_hook_active"):
                handover.save_reply(event, settings)
            else:
                question = handover.ask(event, settings)
                if question:
                    typer.echo(json.dumps({"decision": "block", "reason": question}))
                    return
            if capture_mode() == "notice" and not event.get("stop_hook_active"):
                notice(_folder(event), str(event.get("session_id") or ""), settings)
            reason = capture_for(event, settings)
            if reason:
                typer.echo(json.dumps({"decision": "block", "reason": reason}))
            return
        if _event_name(event) == EVENT and reminders.enabled():
            reminders.new_prompt(event, settings)
        notes: list[str] = []
        # Claude Code shows a hook's systemMessage to the user, not to the model (ADR 0082).
        claude = _event_name(event) == EVENT and "session_id" in event
        text = briefing_for(event, settings, notes if claude else None)
    except Exception:  # the hook must never get in the user's way
        log_error(settings, traceback.format_exc())
        text = None
        event = {}
        notes = []
    if text:
        out = hook_output(event, text)
        if notes:
            out["systemMessage"] = notes[0]
        typer.echo(json.dumps(out))


def _target(agent: str) -> HookTarget:
    if agent not in HOOK_TARGETS:
        raise typer.BadParameter(f"choose one of: {', '.join(HOOK_TARGETS)}", param_hint="--agent")
    return HOOK_TARGETS[agent]


def briefing_for(
    event: dict[str, Any], settings: Settings, notes: list[str] | None = None
) -> str | None:
    """The briefing for one prompt event (any supported agent's field names). In listen
    mode the prompt's standing rules are filed as suggestions first (ADR 0076)."""
    prompt = str(event.get("prompt") or event.get("initialPrompt") or "")
    session = str(event.get("session_id") or event.get("sessionId") or "")
    try:
        listen(prompt, _folder(event), session, settings)
    except Exception:  # capture must never cost the agent its briefing
        log_error(settings, traceback.format_exc())
    return prompt_briefing(prompt, _folder(event), session, settings, notes)


def _event_name(event: dict[str, Any]) -> str:
    return str(event.get("hook_event_name") or event.get("hookEventName") or "")


def capture_for(event: dict[str, Any], settings: Settings) -> str | None:
    """The capture question for a Stop event (Claude Code), or None (ADR 0068). On the
    stop that follows the question, the reply's lessons are filed (ADR 0075)."""
    if event.get("stop_hook_active"):
        record_reply(
            str(event.get("last_assistant_message") or ""),
            _folder(event),
            str(event.get("session_id") or ""),
            settings,
        )
        return None
    path = event.get("transcript_path")
    return capture_prompt(
        Path(str(path)) if path else None,
        _folder(event),
        str(event.get("session_id") or ""),
        bool(event.get("stop_hook_active")),
        settings,
    )


def _folder(event: dict[str, Any]) -> Path:
    """The project folder: ``cwd``, or Cursor's first ``workspace_roots`` entry."""
    roots = event.get("workspace_roots")
    if not event.get("cwd") and isinstance(roots, list) and roots:
        return Path(str(roots[0]))
    return Path(str(event.get("cwd") or os.getcwd()))


def hook_output(event: dict[str, Any], text: str) -> dict[str, Any]:
    """The briefing in the output format of the agent that sent ``event``."""
    name = str(event.get("hook_event_name") or event.get("hookEventName") or "")
    if name == "BeforeAgent":  # Gemini CLI
        return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": text}}
    if name == "beforeSubmitPrompt":  # Cursor
        return {"continue": True, "additional_context": text}
    # GitHub Copilot CLI: its events carry no name, but a camel-case sessionId and a
    # timestamp (userPromptSubmitted), or initialPrompt (sessionStart, before 0.1.0b8).
    copilot = not name and "sessionId" in event and "timestamp" in event
    if copilot or name.lower() == "sessionstart" or "initialPrompt" in event:
        return {"additionalContext": text}
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}


# -- installing into an agent's user settings ------------------------------------------
#
# The hook lives in the agent's *user* settings, so nothing is written into any
# repository; it does nothing in folders that are not BitRoot projects. Every agent
# keeps hooks under {"hooks": {EVENT: [...]}}; the entries differ: Claude Code and
# Codex group them ({"hooks": [{"type": "command", ...}]}), Gemini CLI groups them
# with a matcher and a timeout in milliseconds, Copilot lists them flat.

EVENT = "UserPromptSubmit"
STOP_EVENT = "Stop"  # Claude Code: the agent is about to finish (capture, ADR 0068)
POST_TOOL_EVENT = "PostToolUse"  # Claude Code: a tool call finished (capture, ADR 0079)
PRE_TOOL_EVENT = "PreToolUse"  # Claude Code: a tool call is about to run (ADR 0080)
TIMEOUT_S = 30  # seconds


def _grouped(command: str) -> dict[str, Any]:
    return {"hooks": [{"type": "command", "command": command, "timeout": TIMEOUT_S}]}


@dataclass(frozen=True, slots=True)
class HookTarget:
    key: str
    label: str
    settings_file: Callable[[], Path]
    note: str = ""  # shown after installing
    event: str = EVENT
    entry: Callable[[str], dict[str, Any]] = _grouped  # the hook entry for a command
    defaults: tuple[tuple[str, Any], ...] = ()  # top-level keys the file needs
    replaces: tuple[str, ...] = ()  # events an older BitRoot used; our entries there go
    also: tuple[str, ...] = ()  # further events that run the same command


def claude_settings_file() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(base) if base else Path.home() / ".claude") / "settings.json"


def codex_hooks_file() -> Path:
    base = os.environ.get("CODEX_HOME")
    return (Path(base) if base else Path.home() / ".codex") / "hooks.json"


CLAUDE_HOOK = HookTarget("claude", "Claude Code", claude_settings_file, also=(STOP_EVENT,))
CODEX_HOOK = HookTarget(
    "codex",
    "Codex",
    codex_hooks_file,
    "Codex runs new hooks only once you trust them: open Codex, run /hooks, check the "
    "bitroot entry shows [x] and leave with esc (enter toggles it off).",
)


def gemini_settings_file() -> Path:
    return Path.home() / ".gemini" / "settings.json"


def copilot_hooks_file() -> Path:
    base = os.environ.get("COPILOT_HOME")
    return (Path(base) if base else Path.home() / ".copilot") / "hooks" / "bitroot.json"


GEMINI_HOOK = HookTarget(
    "gemini",
    "Gemini CLI",
    gemini_settings_file,
    event="BeforeAgent",
    entry=lambda command: {
        "matcher": "*",
        "hooks": [
            {"name": "bitroot", "type": "command", "command": command, "timeout": TIMEOUT_S * 1000}
        ],
    },
)
COPILOT_HOOK = HookTarget(
    "copilot",
    "GitHub Copilot",
    copilot_hooks_file,
    event="userPromptSubmitted",
    entry=lambda command: {"type": "command", "command": command, "timeoutSec": TIMEOUT_S},
    defaults=(("version", 1),),
    replaces=("sessionStart",),
)


def cursor_hooks_file() -> Path:
    return Path.home() / ".cursor" / "hooks.json"


CURSOR_HOOK = HookTarget(
    "cursor",
    "Cursor",
    cursor_hooks_file,
    event="beforeSubmitPrompt",
    entry=lambda command: {"command": command, "timeout": TIMEOUT_S},
    defaults=(("version", 1),),
)
HOOK_TARGETS = {t.key: t for t in (CLAUDE_HOOK, CODEX_HOOK, GEMINI_HOOK, COPILOT_HOOK, CURSOR_HOOK)}


def _ours_in(entries: list[Any]) -> list[Any]:
    """BitRoot's hooks among ``entries`` (grouped or flat)."""
    found = []
    for entry in entries:
        if isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
            found += [h for h in entry["hooks"] if _is_ours(h)]
        elif _is_ours(entry):
            found.append(entry)
    return found


def _without_ours(entries: list[Any]) -> list[Any]:
    kept = []
    for entry in entries:
        if isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
            left = [h for h in entry["hooks"] if not _is_ours(h)]
            if not left:
                continue
            entry = {**entry, "hooks": left}
        elif _is_ours(entry):
            continue
        kept.append(entry)
    return kept


@dataclass(slots=True)
class HookLink:
    status: str  # installed, updated, already_installed, shown, declined, failed
    settings_file: str
    command: str = ""
    detail: str = ""
    agent: str = "claude"
    note: str = ""  # what the user still has to do (Codex: review the hook in /hooks)


def hook_command(exe: str) -> str:
    home = os.environ.get("BITROOT_HOME")
    prefix = f"BITROOT_HOME={shlex.quote(home)} " if home else ""
    return f"{prefix}{shlex.quote(exe)} hook"


def _is_ours(entry: Any) -> bool:
    command = entry.get("command", "") if isinstance(entry, dict) else ""
    return isinstance(command, str) and "bitroot" in command and command.endswith(" hook")


def _read_settings(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text() or "{}")
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    return data


def _write_settings(path: Path, data: dict[str, Any]) -> None:
    """Write atomically, keeping the previous file as settings.json.bitroot-backup."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        backup = path.with_name(path.name + ".bitroot-backup")
        backup.write_bytes(path.read_bytes())
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, suffix=".tmp") as tmp:
        json.dump(data, tmp, indent=2)
        tmp.write("\n")
    os.replace(tmp.name, path)


def install(
    exe: str, assume_yes: bool, interactive: bool, target: HookTarget = CLAUDE_HOOK
) -> HookLink:
    """Add (or update) the hook in ``target``'s user settings, asking first unless
    ``assume_yes``; keeps a backup and never rewrites a file it cannot parse."""
    link = _install(exe, assume_yes, interactive, target)
    link.agent = target.key
    if link.status in ("installed", "updated"):
        link.note = target.note
    return link


def _install(exe: str, assume_yes: bool, interactive: bool, target: HookTarget) -> HookLink:
    path = target.settings_file()
    command = hook_command(exe)
    try:
        data = _read_settings(path)
    except (OSError, ValueError) as exc:
        return HookLink(
            "failed", str(path), command, f"{path} could not be read ({exc}); not changed"
        )
    event = target.event
    groups = data.get("hooks", {}).get(event, []) if isinstance(data.get("hooks"), dict) else []
    ours = _ours_in(groups if isinstance(groups, list) else [])
    raw = data.get("hooks")
    hooks_now: dict[str, Any] = raw if isinstance(raw, dict) else {}
    stale = [e for e in target.replaces if _ours_in(_list(hooks_now.get(e)))]
    missing = [e for e in target.also if not _ours_in(_list(hooks_now.get(e)))]
    if ours and not stale and not missing and all(h.get("command") == command for h in ours):
        return HookLink("already_installed", str(path), command)
    if not assume_yes:
        if not interactive:
            return HookLink(
                "shown",
                str(path),
                command,
                f"run `bitroot hook install --agent {target.key}` to add it",
            )
        verb = "Update" if ours or stale else "Add"
        typer.echo(
            f"\n{verb} BitRoot's briefing hook in {target.label}'s user settings ({path})?\n"
            "  It briefs the agent on each new task in BitRoot projects (relevant code and\n"
            "  team rules) and does nothing elsewhere. A backup of the file is kept."
        )
        if not typer.confirm("Add it?", default=True):
            return HookLink("declined", str(path), command)
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        return HookLink(
            "failed", str(path), command, "its 'hooks' entry is not an object; not changed"
        )
    existing = hooks.get(event, [])
    kept = _without_ours(existing if isinstance(existing, list) else [])
    kept.append(target.entry(command))
    hooks[event] = kept
    for extra in target.also:
        others = _without_ours(_list(hooks.get(extra)))
        hooks[extra] = [*others, target.entry(command)]
    _drop_ours(hooks, target.replaces)
    for key, value in target.defaults:
        data.setdefault(key, value)
    _write_settings(path, data)
    return HookLink("updated" if ours or stale else "installed", str(path), command)


# Opt-in hooks on tool calls (ADRs 0079, 0080): each costs about 0.2 s per matching call,
# so they are added only with `bitroot hook install --tools`, and only for these tools.
TOOL_MATCHERS = {
    PRE_TOOL_EVENT: "Read|Bash|Edit|Write|MultiEdit",  # edits: reminders (ADR 0092)
    POST_TOOL_EVENT: "Read|Bash|Edit|Write|MultiEdit",
}


def _squeezed_command(event: dict[str, Any]) -> str | None:
    """With BITROOT_SQUEEZE=on, a noisy Bash command rewritten to run through
    ``bitroot squeeze`` (ADR 0081); None leaves the command as it is."""
    from bitroot.interfaces import squeeze

    given = event.get("tool_input") or {}
    command = given.get("command") if event.get("tool_name") == "Bash" else None
    if not squeeze.enabled() or not isinstance(command, str) or not squeeze.should_wrap(command):
        return None
    from bitroot.interfaces.cli.setup import bitroot_executable

    return squeeze.wrap(command, bitroot_executable())


def install_tool_hooks(exe: str) -> str:
    """Add the PreToolUse / PostToolUse entries to Claude Code's user settings."""
    path = claude_settings_file()
    try:
        data = _read_settings(path)
    except (OSError, ValueError) as exc:
        return f"{path} could not be read ({exc}); not changed"
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        return f"{path}: its 'hooks' entry is not an object; not changed"
    command = hook_command(exe)
    for event, matcher in TOOL_MATCHERS.items():
        kept = _without_ours(_list(hooks.get(event)))
        hooks[event] = [*kept, {"matcher": matcher, **_grouped(command)}]
    _write_settings(path, data)
    return (
        f"Added BitRoot's tool hooks to {path}. Turn on what they do with "
        "BITROOT_SAVE=on (fewer repeat reads), BITROOT_CAPTURE=notice (lessons from "
        "failed commands) or BITROOT_HANDOVER=on (notes for the next session)."
    )


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _drop_ours(hooks: dict[str, Any], events: tuple[str, ...]) -> bool:
    """Remove our entries from ``events``, deleting an event left empty."""
    changed = False
    for event in events:
        entries = _list(hooks.get(event))
        if not _ours_in(entries):
            continue
        changed = True
        kept = _without_ours(entries)
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    return changed


def uninstall(target: HookTarget = CLAUDE_HOOK) -> str:
    path = target.settings_file()
    try:
        data = _read_settings(path)
    except (OSError, ValueError) as exc:
        return f"{path} could not be read ({exc}); not changed"
    hooks = data.get("hooks")
    if not isinstance(hooks, dict) or not _drop_ours(
        hooks, (target.event, *target.also, *target.replaces, *TOOL_MATCHERS)
    ):
        return "The BitRoot hook is not installed."
    _write_settings(path, data)
    return f"Removed the BitRoot hook from {path} (backup: {path.name}.bitroot-backup)."
