"""`bitroot setup`: one command from a repository to an agent that can use it (ADR 0028).

Agent-specific knowledge (how Claude Code, Cursor or Codex register an MCP server)
lives in the CLI, never in the Core: one adapter per agent in ``agents.py``. BitRoot
changes an agent's configuration only through that agent's own command, only after
showing the exact command, and never by writing into the repository.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from bitroot.core import Core
from bitroot.domain.errors import BitrootError
from bitroot.interfaces.cli.agents import (
    ADAPTERS,
    SERVER_NAME,
    AgentLink,
    server_args,
    server_env,
)
from bitroot.interfaces.cli.common import JsonOption, PathArgument, emit, open_core
from bitroot.interfaces.cli.hook import HookLink


class Agent(StrEnum):
    claude = "claude"  # connect Claude Code (asks first)
    codex = "codex"  # connect Codex (asks first)
    cursor = "cursor"  # the others: edit the agent's user MCP settings (asks first)
    gemini = "gemini"
    copilot = "copilot"
    windsurf = "windsurf"
    opencode = "opencode"
    print = "print"  # show the configuration for every supported agent
    none = "none"  # set up the project only


@dataclass(slots=True)
class SetupReport:
    project: str
    root: str
    data_home: str
    created: bool
    files: int
    memories_added: int
    memories_updated: int
    memories_retracted: int
    import_files: list[str]
    mcp_ready: bool
    agent: AgentLink | None = None
    hook: HookLink | None = None
    next_steps: list[str] = field(default_factory=list)


def bitroot_executable() -> str:
    """The `bitroot` that is running now, so agents launch the same installation."""
    beside = Path(sys.executable).parent / "bitroot"
    if beside.exists():
        return str(beside)
    found = shutil.which("bitroot")
    return found or str(Path(sys.argv[0]).resolve())


def snippets(exe: str, root: Path) -> dict[str, str]:
    """Configuration for every agent, for `--agent print`."""
    entry: dict[str, object] = {"command": exe, "args": server_args(root)}
    if server_env():
        entry["env"] = server_env()
    as_json = json.dumps({"mcpServers": {SERVER_NAME: entry}}, indent=2)
    shown = {a.label: shown_command(a.add_command(exe, root)) for a in ADAPTERS.values()}
    return {**shown, "Cline, Zed and other MCP clients (this folder only)": as_json}


def shown_command(command: list[str]) -> str:
    """A command to run, or (for agents set up by a JSON file) the entry to add."""
    if command and command[0].startswith("add to "):
        return "\n".join(command)
    return shlex.join(command)


def _interactive() -> bool:
    return sys.stdin.isatty()


def mcp_available() -> bool:
    try:
        import mcp  # noqa: F401
    except ImportError:
        return False
    return True


def _project_root(core: Core, path: Path) -> Path:
    """Run from anywhere inside a project: its registered root, else the git root."""
    try:
        return Path(core.projects.find_project(path).root_path)
    except BitrootError:
        pass
    try:
        top = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
        )
    except OSError:  # no git: use the folder as given
        return path
    return Path(top.stdout.strip()) if top.returncode == 0 and top.stdout.strip() else path


def prepare(
    core: Core,
    path: Path,
    agent: Agent,
    yes: bool,
    skip_import: bool,
    interactive: bool,
    with_hook: bool = True,
) -> SetupReport:
    """Register, index, import written rules and connect the agent; safe to repeat."""
    init = core.projects.init_project(_project_root(core, path))
    root = Path(init.project.root_path)
    run = core.index.index_project(root)
    report = None if skip_import else core.memory_import.run(root)
    ready = mcp_available()
    link: AgentLink | None = None
    if not ready:
        link = AgentLink(
            agent.value, "unavailable", [], "The MCP dependency is missing; see next steps."
        )
    elif agent is Agent.print:
        link = AgentLink("print", "shown")
    adapter = ADAPTERS.get(agent.value)
    if ready and adapter is not None:
        link = adapter.connect(root, bitroot_executable(), yes, interactive)
    hook: HookLink | None = None
    if adapter is not None and with_hook:
        hook = adapter.install_hook(bitroot_executable(), yes, interactive)
    return SetupReport(
        project=init.project.name,
        root=str(root),
        data_home=str(core.settings.home),
        created=init.created,
        files=(run.changes.total if run.changes else 0),
        memories_added=len(report.added) if report else 0,
        memories_updated=len(report.updated) if report else 0,
        memories_retracted=len(report.retracted) if report else 0,
        import_files=report.files if report else [],
        mcp_ready=ready,
        agent=link,
        hook=hook,
        next_steps=_next_steps(ready, link),
    )


def setup(
    path: PathArgument = Path("."),
    agent: Annotated[
        Agent,
        typer.Option(
            help="The agent to connect (asks first): claude, codex, cursor, gemini, copilot, "
            "windsurf or opencode. print: show the settings for every agent and other MCP "
            "clients. none: project only."
        ),
    ] = Agent.claude,
    yes: Annotated[
        bool, typer.Option("--yes", "-y", help="Connect the agent without asking.")
    ] = False,
    skip_import: Annotated[
        bool,
        typer.Option(
            "--skip-import",
            help="Do not import rules from CLAUDE.md, AGENTS.md and ADRs.",
        ),
    ] = False,
    no_hook: Annotated[
        bool,
        typer.Option(
            "--no-hook",
            help="Do not add the briefing hook to the agent (see `bitroot hook --help`).",
        ),
    ] = False,
    as_json: JsonOption = False,
) -> None:
    """Set up a repository in one step: register, index, import its written rules and
    connect your coding agent. Safe to run again; it only updates what changed.

    BitRoot reads the repository and never writes into it."""
    with open_core(as_json) as core:
        if not as_json:
            typer.echo("Registering and indexing… (a large repo can take a minute)")
        result = prepare(
            core, path, agent, yes, skip_import, not as_json and _interactive(), not no_hook
        )
        exe, root = bitroot_executable(), Path(result.root)

        def render() -> None:
            verb = "Registered" if result.created else "Updated"
            typer.echo(f"✓ {verb} '{result.project}' ({result.root})")
            noun = "file" if result.files == 1 else "files"
            typer.echo(f"✓ Indexed {result.files:,} {noun}; data in {result.data_home}")
            if skip_import:
                typer.echo("· Skipped importing written rules")
            elif result.import_files:
                typer.echo(
                    f"✓ Imported rules from {_some(result.import_files)}: "
                    f"{result.memories_added} new, {result.memories_updated} updated, "
                    f"{result.memories_retracted} retracted"
                )
            else:
                typer.echo("· No CLAUDE.md, AGENTS.md or ADRs to import")
            _render_agent(result.agent, exe, root)
            _render_hook(result.hook)
            for step in result.next_steps:
                typer.echo(f"→ {step}")

        emit(as_json, result, render)


def _next_steps(ready: bool, link: AgentLink | None) -> list[str]:
    if not ready:
        return [
            "Reinstall BitRoot with its installer (it includes the MCP dependency), "
            "then run `bitroot setup` again"
        ]
    if link is None:
        return [
            "Connect an agent any time with `bitroot setup --agent NAME` (claude, codex, "
            "cursor, gemini, copilot, windsurf, opencode) or `--agent print`",
            *AFTER_SETUP,
        ]
    if link.status not in ("connected", "updated", "already_connected"):
        return list(AFTER_SETUP)
    if link.agent == "codex":
        start = "Start Codex in this folder (or restart it); /mcp lists bitroot"
    elif link.agent == "gemini":
        # Gemini CLI starts no MCP server in a folder the user has not trusted (0.72).
        start = (
            "Start Gemini CLI in this folder and choose to trust it when asked: "
            "Gemini starts no MCP servers in untrusted folders. `/mcp` lists bitroot"
        )
    elif link.agent != "claude":
        name = ADAPTERS[link.agent].label if link.agent in ADAPTERS else link.agent
        start = f"Restart {name}; bitroot appears among its MCP servers"
    else:
        start = "Start Claude Code here with `bitroot claude` (or restart it); /mcp lists bitroot"
    return [start, *AFTER_SETUP]


# What to do once an agent is connected: see and change the rules, and tell us.
AFTER_SETUP = [
    "See the rules your agent will be briefed with: `bitroot memory list`",
    'Record a team rule: bitroot memory add constraint "..." --body "why"',
    "Review and edit rules in your browser: `bitroot serve --open`",
    "Problems or ideas: `bitroot feedback` (nothing is sent automatically)",
]


def _render_agent(link: AgentLink | None, exe: str, root: Path) -> None:
    if link is None:
        return
    adapter = ADAPTERS.get(link.agent)
    name = adapter.label if adapter else link.agent
    scope = f"every project you open in {name}" if link.agent != "claude" else "this folder only"
    messages = {
        "connected": f"✓ Connected {name} ({scope})",
        "updated": f"✓ Updated {name}'s bitroot server ({scope})",
        "already_connected": f"✓ {name} is already connected",
        "declined": f"· {name} not connected. To connect later, run:",
        "shown": f"· To connect {name}, run:",
        "failed": f"✗ Connecting {name} failed:",
    }
    if link.status == "unavailable":
        typer.echo(f"· {link.detail}")
        if link.command:
            typer.echo(f"  When it is installed:\n{_indent(shown_command(link.command))}")
        return
    if link.agent == "print":
        typer.echo("\nAgent settings (each launches the read-only BitRoot server for this folder):")
        for name, text in snippets(exe, root).items():
            typer.echo(f"\n{name}:\n{_indent(text)}")
        typer.echo("")
        return
    typer.echo(messages[link.status])
    if link.status in ("declined", "shown", "failed") and link.command:
        typer.echo(_indent(shown_command(link.command)))
    if link.status == "failed":
        typer.echo(_indent(link.detail))


def _render_hook(hook: HookLink | None) -> None:
    if hook is None:
        return
    adapter = ADAPTERS.get(hook.agent)
    name = adapter.label if adapter else hook.agent
    install = f"bitroot hook install --agent {hook.agent}"
    messages = {
        "installed": f"✓ Added the briefing hook to {name}'s user settings",
        "updated": f"✓ Updated the briefing hook in {name}'s user settings",
        "already_installed": f"✓ The briefing hook is installed in {name}",
        "declined": f"· Briefing hook not added. To add it later: {install}",
        "shown": f"· To brief {name} automatically: {install}",
        "failed": f"✗ Adding the briefing hook failed: {hook.detail}",
    }
    typer.echo(messages.get(hook.status, hook.status))
    if hook.note:
        typer.echo(f"  {hook.note}")


def _indent(text: str) -> str:
    return "\n".join("  " + line for line in text.splitlines())


def _launch(cmd: list[str], cwd: Path) -> None:
    """Replace this process with the agent, so it owns the terminal (tests patch this)."""
    os.chdir(cwd)
    os.execvp(cmd[0], cmd)


def claude(
    ctx: typer.Context,
    project: Annotated[
        Path,
        typer.Option("--project", help="Project folder (default: the current directory)."),
    ] = Path("."),
    yes: Annotated[
        bool, typer.Option("--yes", "-y", help="Connect Claude Code without asking.")
    ] = False,
    skip_import: Annotated[
        bool,
        typer.Option(
            "--skip-import", help="Do not import rules from CLAUDE.md, AGENTS.md and ADRs."
        ),
    ] = False,
    no_hook: Annotated[
        bool,
        typer.Option(
            "--no-hook",
            help="Do not add the briefing hook to Claude Code (see `bitroot hook --help`).",
        ),
    ] = False,
) -> None:
    """Start Claude Code with BitRoot connected.

    Sets the project up first (as `bitroot setup`; quick when nothing changed, and it
    asks before connecting the first time), then starts `claude` in the project.
    Other arguments go to claude: `bitroot claude --continue`, or after `--` when
    they clash with these options."""
    if shutil.which("claude") is None:
        typer.secho(
            "Claude Code's `claude` command was not found. Install Claude Code, then run "
            "`bitroot claude` again.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)
    with open_core(False) as core:
        result = prepare(core, project, Agent.claude, yes, skip_import, _interactive(), not no_hook)
    link = result.agent
    rules = result.memories_added + result.memories_updated
    summary = f"bitroot: '{result.project}' ready ({result.files:,} files"
    summary += f", {rules} rule(s) imported)" if rules else ")"
    if link is not None and link.status in ("connected", "updated", "already_connected"):
        typer.echo(f"{summary} · Claude Code connected")
    else:
        typer.echo(summary)
        _render_agent(link, bitroot_executable(), Path(result.root))
        typer.echo("Starting Claude Code without BitRoot.")
    if result.hook is not None and result.hook.status not in ("already_installed",):
        _render_hook(result.hook)
    _launch(["claude", *ctx.args], Path(result.root))


def _some(names: Sequence[str], shown: int = 3) -> str:
    """The first few names and a count of the rest: a repo with many ADRs would print
    one line hundreds of characters long."""
    if len(names) <= shown + 1:
        return ", ".join(names)
    return f"{', '.join(names[:shown])} and {len(names) - shown} more"
