"""What BitRoot knows about each coding agent: one adapter per agent (TECHNICAL_DEBT A5).

`bitroot setup` asks an adapter to connect the agent and to install its briefing
hook; `bitroot setup --agent print` shows every adapter's settings. Agent-specific
knowledge stays in the CLI, never in the Core (ADR 0028). Adapters change an
agent's configuration only through the agent's own command or its user settings,
only after showing what will change, and never by writing into the repository.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import typer

from bitroot.interfaces.cli.hook import (
    CLAUDE_HOOK,
    CODEX_HOOK,
    COPILOT_HOOK,
    CURSOR_HOOK,
    GEMINI_HOOK,
    HookLink,
    HookTarget,
    _read_settings,
    _write_settings,
)
from bitroot.interfaces.cli.hook import install as install_hook

SERVER_NAME = "bitroot"


@dataclass(slots=True)
class AgentLink:
    agent: str
    status: str  # connected, already_connected, updated, shown, declined, unavailable, failed
    command: list[str] = field(default_factory=list)
    detail: str = ""


CORE = "--core-tools"  # agents with a briefing hook get the small tool set (ADR 0057)


def server_args(root: Path) -> list[str]:
    return ["mcp", "-p", str(root), CORE]


def server_env() -> dict[str, str]:
    """Agents start the server without the user's shell, so pass a custom data folder."""
    home = os.environ.get("BITROOT_HOME")
    return {"BITROOT_HOME": home} if home else {}


def _run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120)


class AgentAdapter(Protocol):
    key: str  # the --agent value
    label: str  # shown to people

    def add_command(self, exe: str, root: Path) -> list[str]:
        """The agent's own command that connects BitRoot's MCP server for ``root``."""
        ...

    def connect(self, root: Path, exe: str, assume_yes: bool, interactive: bool) -> AgentLink:
        """Connect the agent (asking first unless ``assume_yes``); safe to repeat."""
        ...

    def install_hook(self, exe: str, assume_yes: bool, interactive: bool) -> HookLink | None:
        """Install the prompt-briefing hook, or None if the agent has none (yet)."""
        ...


class ClaudeCode:
    key = "claude"
    label = "Claude Code"

    def add_command(self, exe: str, root: Path) -> list[str]:
        # The server's name comes before -e: Claude Code's -e takes several values and
        # would read the name as one more (2.1.323: "Invalid environment variable
        # format: bitroot"), so setup failed whenever BITROOT_HOME was set.
        cmd = ["claude", "mcp", "add", "--scope", "local", SERVER_NAME]
        for name, value in server_env().items():
            cmd += ["-e", f"{name}={value}"]
        return [*cmd, "--", exe, *server_args(root)]

    def connect(self, root: Path, exe: str, assume_yes: bool, interactive: bool) -> AgentLink:
        add = self.add_command(exe, root)
        if shutil.which("claude") is None:
            return AgentLink(
                self.key, "unavailable", add, "Claude Code's `claude` command is not on PATH."
            )
        existing = _run(["claude", "mcp", "get", SERVER_NAME], root)
        replacing = existing.returncode == 0
        current = exe in existing.stdout and str(root) in existing.stdout
        if replacing and current and CORE in existing.stdout:
            return AgentLink(self.key, "already_connected", add)
        if not assume_yes:
            if not interactive:
                return AgentLink(self.key, "shown", add, "Run the command to connect Claude Code.")
            what = "Replace Claude Code's existing" if replacing else "Connect Claude Code to this"
            typer.echo(f"\n{what} BitRoot server for this folder by running:\n  {shlex.join(add)}")
            if not typer.confirm("Run it?", default=True):
                return AgentLink(self.key, "declined", add)
        if replacing:
            _run(["claude", "mcp", "remove", "--scope", "local", SERVER_NAME], root)
        done = _run(add, root)
        if done.returncode != 0:
            return AgentLink(self.key, "failed", add, (done.stderr or done.stdout).strip())
        return AgentLink(self.key, "updated" if replacing else "connected", add)

    def install_hook(self, exe: str, assume_yes: bool, interactive: bool) -> HookLink | None:
        return install_hook(exe, assume_yes, interactive, CLAUDE_HOOK)


def codex_config_file() -> Path:
    base = os.environ.get("CODEX_HOME")
    return (Path(base) if base else Path.home() / ".codex") / "config.toml"


class CodexCli:
    """Codex CLI (ADR 0033). Codex keeps MCP servers in its *user* configuration, one
    entry for every folder, so the server is started without ``-p`` and serves the
    project Codex runs in (its working directory)."""

    key = "codex"
    label = "Codex"

    def add_command(self, exe: str, root: Path) -> list[str]:
        cmd = ["codex", "mcp", "add", SERVER_NAME]
        for name, value in server_env().items():
            cmd += ["--env", f"{name}={value}"]
        return [*cmd, "--", exe, "mcp", CORE]

    def _existing(self) -> dict[str, object] | None:
        """BitRoot's entry in Codex's config.toml, read only (``codex`` writes it)."""
        try:
            data = tomllib.loads(codex_config_file().read_text())
        except (OSError, ValueError):
            return None
        servers = data.get("mcp_servers")
        entry = servers.get(SERVER_NAME) if isinstance(servers, dict) else None
        return entry if isinstance(entry, dict) else None

    def connect(self, root: Path, exe: str, assume_yes: bool, interactive: bool) -> AgentLink:
        add = self.add_command(exe, root)
        if shutil.which("codex") is None:
            return AgentLink(
                self.key, "unavailable", add, "Codex's `codex` command is not on PATH."
            )
        existing = self._existing()
        wanted_env = server_env()
        if (
            existing is not None
            and existing.get("command") == exe
            and existing.get("args") == ["mcp", CORE]
            and (existing.get("env") or {}) == wanted_env
        ):
            return AgentLink(self.key, "already_connected", add)
        replacing = existing is not None
        if not assume_yes:
            if not interactive:
                return AgentLink(self.key, "shown", add, "Run the command to connect Codex.")
            what = "Replace Codex's existing" if replacing else "Connect Codex to the"
            typer.echo(
                f"\n{what} BitRoot server (for every project you open in Codex) by running:\n"
                f"  {shlex.join(add)}"
            )
            if not typer.confirm("Run it?", default=True):
                return AgentLink(self.key, "declined", add)
        if replacing:
            removed = _run(["codex", "mcp", "remove", SERVER_NAME], root)
            if removed.returncode != 0:
                detail = (removed.stderr or removed.stdout).strip()
                return AgentLink(self.key, "failed", add, f"could not replace the entry: {detail}")
        done = _run(add, root)
        if done.returncode != 0:
            return AgentLink(self.key, "failed", add, (done.stderr or done.stdout).strip())
        return AgentLink(self.key, "updated" if replacing else "connected", add)

    def install_hook(self, exe: str, assume_yes: bool, interactive: bool) -> HookLink | None:
        return install_hook(exe, assume_yes, interactive, CODEX_HOOK)


# -- agents configured by a JSON file in the user's home (ADR 0038) ---------------------
#
# Cursor, Gemini CLI, GitHub Copilot, Windsurf and OpenCode keep MCP servers in a JSON
# file under the user's home, not in the repository. One entry serves every project:
# the server starts with ``--all-projects`` so that, in a client that does not start it
# in the workspace folder, the agent can pass the project to each tool.

USER_SERVER_ARGS = ["mcp", "--all-projects"]
BRIEFED_SERVER_ARGS = [*USER_SERVER_ARGS, CORE]


def _stdio_entry(exe: str) -> dict[str, Any]:
    entry: dict[str, Any] = {"type": "stdio", "command": exe, "args": BRIEFED_SERVER_ARGS}
    if server_env():
        entry["env"] = server_env()
    return entry


def _plain_entry(exe: str, args: list[str] = BRIEFED_SERVER_ARGS) -> dict[str, Any]:
    entry: dict[str, Any] = {"command": exe, "args": args}
    if server_env():
        entry["env"] = server_env()
    return entry


def _windsurf_entry(exe: str) -> dict[str, Any]:
    return _plain_entry(exe, USER_SERVER_ARGS)  # no hook: Windsurf needs every tool


def _opencode_entry(exe: str) -> dict[str, Any]:
    # No hook: OpenCode needs every tool.
    entry: dict[str, Any] = {"type": "local", "command": [exe, *USER_SERVER_ARGS]}
    if server_env():
        entry["environment"] = server_env()
    return entry


@dataclass(slots=True)
class JsonConfigAgent:
    """An agent whose MCP servers live in a JSON file in the user's home. BitRoot adds
    or updates only its own entry, keeps a backup, asks first, and never rewrites a
    file it cannot parse (JSON with comments, for example): it shows the entry instead."""

    key: str
    label: str
    config_file: Callable[[], Path]
    servers_at: tuple[str, ...]  # where the servers object sits, e.g. ("mcpServers",)
    entry: Callable[[str], dict[str, Any]]
    present: Callable[[], bool]  # is the agent installed here?
    hook: HookTarget | None = None
    verified: bool = True  # False: the file format comes from secondary sources
    old_servers_at: tuple[str, ...] = ()  # where an older BitRoot put its entry

    def _drop_old(self, data: dict[str, Any]) -> bool:
        """Remove an entry an older BitRoot wrote at ``old_servers_at``, and the object
        holding it if that is left empty."""
        if not self.old_servers_at:
            return False
        parent: Any = data
        for key in self.old_servers_at[:-1]:
            parent = parent.get(key) if isinstance(parent, dict) else None
        last = self.old_servers_at[-1]
        old = parent.get(last) if isinstance(parent, dict) else None
        if not isinstance(old, dict) or SERVER_NAME not in old:
            return False
        del old[SERVER_NAME]
        if not old:
            del parent[last]
        return True

    def add_command(self, exe: str, root: Path) -> list[str]:
        """Not a command: the entry to add, shown as JSON (for `--agent print`)."""
        import json

        nested: Any = {SERVER_NAME: self.entry(exe)}
        for key in reversed(self.servers_at):
            nested = {key: nested}
        return [f"add to {self.config_file()}:", json.dumps(nested, indent=2)]

    def _servers(self, data: dict[str, Any]) -> dict[str, Any] | None:
        node: Any = data
        for key in self.servers_at:
            node = node.setdefault(key, {}) if isinstance(node, dict) else None
        return node if isinstance(node, dict) else None

    def connect(self, root: Path, exe: str, assume_yes: bool, interactive: bool) -> AgentLink:
        path = self.config_file()
        shown = self.add_command(exe, root)
        if not self.present():
            return AgentLink(self.key, "unavailable", shown, f"{self.label} was not found.")
        try:
            data = _read_settings(path)
        except (OSError, ValueError) as exc:
            return AgentLink(
                self.key, "failed", shown, f"{path} could not be read ({exc}); add it by hand"
            )
        servers = self._servers(data)
        if servers is None:
            return AgentLink(self.key, "failed", shown, f"{path} has an unexpected layout")
        wanted = self.entry(exe)
        current = servers.get(SERVER_NAME)
        moved = self._drop_old(data)
        if moved and current is None:
            current = {}  # an older entry is replaced: say "updated", not "connected"
        if current == wanted:
            return AgentLink(self.key, "already_connected", shown)
        if not assume_yes:
            if not interactive:
                return AgentLink(self.key, "shown", shown, f"Add the entry to {path}.")
            verb = "Replace BitRoot's entry in" if current is not None else "Add BitRoot to"
            typer.echo(
                f"\n{verb} {self.label}'s user settings ({path}), for every project you open "
                f"in {self.label}?\n  A backup of the file is kept."
            )
            if not typer.confirm("Change it?", default=True):
                return AgentLink(self.key, "declined", shown)
        servers[SERVER_NAME] = wanted
        _write_settings(path, data)
        return AgentLink(self.key, "updated" if current is not None else "connected", shown)

    def install_hook(self, exe: str, assume_yes: bool, interactive: bool) -> HookLink | None:
        if self.hook is None or not self.present():
            return None
        return install_hook(exe, assume_yes, interactive, self.hook)


def _home(*parts: str) -> Callable[[], Path]:
    return lambda: Path.home().joinpath(*parts)


def _copilot_home() -> Path:
    base = os.environ.get("COPILOT_HOME")
    return Path(base) if base else Path.home() / ".copilot"


def _present(
    binary: str,
    folder: Callable[[], Path],
    *,
    also: tuple[str, ...] = (),
    apps: tuple[str, ...] = (),
) -> Callable[[], bool]:
    """Installed if a command is on PATH, its config folder exists, or (macOS) its app is
    in /Applications or ~/Applications: a fresh app install has no config folder yet."""

    def check() -> bool:
        if any(shutil.which(b) for b in (binary, *also)) or folder().is_dir():
            return True
        roots = (Path("/Applications"), Path.home() / "Applications")
        return any((root / app).is_dir() for root in roots for app in apps)

    return check


CURSOR = JsonConfigAgent(
    "cursor", "Cursor", _home(".cursor", "mcp.json"), ("mcpServers",), _stdio_entry,
    # Homebrew links the app's CLI as `cursor`; the 3.x app ships as "Grok Build.app".
    _present("cursor-agent", _home(".cursor"), also=("cursor",),
             apps=("Cursor.app", "Grok Build.app")),
    hook=CURSOR_HOOK,
)  # fmt: skip
GEMINI = JsonConfigAgent(
    "gemini", "Gemini CLI", _home(".gemini", "settings.json"), ("mcpServers",), _plain_entry,
    _present("gemini", _home(".gemini")), hook=GEMINI_HOOK,
)  # fmt: skip
COPILOT = JsonConfigAgent(
    "copilot", "GitHub Copilot", lambda: _copilot_home() / "mcp-config.json", ("mcpServers",),
    _stdio_entry, _present("copilot", _copilot_home), hook=COPILOT_HOOK,
)  # fmt: skip
WINDSURF = JsonConfigAgent(
    "windsurf", "Windsurf", _home(".codeium", "windsurf", "mcp_config.json"), ("mcpServers",),
    _windsurf_entry,
    # The 3.x app ships as "Devin.app" with a `devin-desktop` command, same config path.
    _present("windsurf", _home(".codeium", "windsurf"), also=("devin-desktop",),
             apps=("Windsurf.app", "Devin.app")),
)  # fmt: skip
OPENCODE = JsonConfigAgent(
    "opencode", "OpenCode", _home(".config", "opencode", "opencode.json"), ("mcp",),
    _opencode_entry, _present("opencode", _home(".config", "opencode")),
    old_servers_at=("mcp", "servers"),  # OpenCode's documented form is mcp.<name>
)  # fmt: skip

ADAPTERS: dict[str, AgentAdapter] = {
    a.key: a for a in (ClaudeCode(), CodexCli(), CURSOR, GEMINI, COPILOT, WINDSURF, OPENCODE)
}
