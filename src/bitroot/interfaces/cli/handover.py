"""`bitroot handover`: show or clear the notes sessions left for the next one (ADR 0093)."""

from __future__ import annotations

from pathlib import Path

import typer

from bitroot.config import Settings
from bitroot.interfaces import handover
from bitroot.interfaces.cli.common import JsonOption, emit, open_core
from bitroot.interfaces.cli.memory import ProjectOption

handover_app = typer.Typer(
    help="Notes a session left for the next one on this branch: what it decided, tried "
    "and left open (BITROOT_HANDOVER=on). Kept apart from team memory; 5 per branch, "
    "14 days.",
    no_args_is_help=True,
)


def _root(project: Path, as_json: bool) -> Path:
    with open_core(as_json) as core:
        return core.projects.find_project(project).root_path


@handover_app.command("list")
def list_command(project: ProjectOption = Path("."), as_json: JsonOption = False) -> None:
    """Show this branch's handovers, newest first."""
    root = _root(project, as_json)
    entries = handover.load(Settings.from_env(), root)

    def render() -> None:
        if not entries:
            typer.echo("No handovers on this branch.")
        for entry in entries:
            typer.echo(handover.render(entry))
            typer.echo("")

    emit(as_json, {"handovers": entries}, render)


@handover_app.command("clear")
def clear_command(project: ProjectOption = Path("."), as_json: JsonOption = False) -> None:
    """Remove this branch's handovers."""
    removed = handover.clear(Settings.from_env(), _root(project, as_json))
    emit(as_json, {"removed": removed}, lambda: typer.echo(f"Removed {removed} handover(s)."))
