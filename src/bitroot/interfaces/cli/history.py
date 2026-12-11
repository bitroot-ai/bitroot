"""`bitroot history`: context packages produced, their ratings, and agent sessions."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from bitroot.domain.history import Rating
from bitroot.interfaces.cli.common import JsonOption, emit, format_counts, open_core, when
from bitroot.interfaces.cli.memory import ProjectOption, _author

history_app = typer.Typer(
    help="Context packages BitRoot produced, whether they helped, and agent sessions. "
    "Stored locally; set BITROOT_HISTORY=off to stop recording.",
    no_args_is_help=False,
    invoke_without_command=True,
)


@history_app.callback()
def recent(
    ctx: typer.Context,
    limit: Annotated[int, typer.Option(min=1, max=500)] = 20,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """List recent context packages (newest first)."""
    if ctx.invoked_subcommand is not None:
        return
    with open_core(as_json) as core:
        queries = core.history.queries(project, limit)

        def render() -> None:
            if not queries:
                typer.echo("No context packages recorded yet.")
            for q in queries:
                rating = q.rating.value.replace("_", " ") if q.rating else "unrated"
                items = len(q.items.code) + len(q.items.files) + len(q.items.memories)
                typer.echo(
                    f"{q.id[:12]}  {when(q.created_at)}  {q.interface.value:<3}  "
                    f"{rating:<10}  {items:>3} items  {q.duration_ms} ms  {q.task}"
                )

        emit(as_json, {"queries": queries}, render)


@history_app.command("rate")
def rate(
    query_id: Annotated[str, typer.Argument(help="Context id (or a unique prefix).")],
    rating: Annotated[Rating, typer.Argument(help="useful, partly or not_useful.")],
    note: Annotated[str | None, typer.Option(help="What was missing or irrelevant.")] = None,
    author: Annotated[str | None, typer.Option(help="Who is rating (default: you).")] = None,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """Say whether a context package helped. Rating again replaces the rating."""
    with open_core(as_json) as core:
        query = core.history.rate(project, query_id, rating, _author(author), note)
        emit(
            as_json,
            query,
            lambda: typer.echo(f"Rated {query.id[:12]} {rating.value}: {query.task}"),
        )


@history_app.command("quality")
def quality(project: ProjectOption = Path("."), as_json: JsonOption = False) -> None:
    """How context packages have fared in real use."""
    with open_core(as_json) as core:
        q = core.history.quality(project)

        def render() -> None:
            typer.echo(f"Context packages: {q.queries:,}  ({format_counts(q.by_interface)})")
            if q.median_ms is not None:
                typer.echo(f"Median time:      {q.median_ms} ms")
            typer.echo(f"Agent sessions:   {q.sessions}")
            if not q.rated:
                typer.echo("Rated:            none yet (`bitroot history rate <id> useful`)")
                return
            share = f"{q.useful_share:.0%}" if q.useful_share is not None else "-"
            typer.echo(f"Rated:            {q.rated} — {format_counts(q.ratings)}")
            typer.echo(f"Useful:           {share} of rated (opinions of the raters)")
            for task in q.not_useful_tasks:
                typer.echo(f"  not useful: {task}")

        emit(as_json, q, render)


@history_app.command("sessions")
def sessions(
    limit: Annotated[int, typer.Option(min=1, max=200)] = 20, as_json: JsonOption = False
) -> None:
    """Recent agent sessions (MCP connections), newest first."""
    with open_core(as_json) as core:
        found = core.history.sessions(limit)

        def render() -> None:
            if not found:
                typer.echo("No agent sessions recorded yet.")
            for s in found:
                client = " ".join(filter(None, [s.client_name, s.client_version])) or "unknown"
                end = when(s.ended_at) if s.ended_at else "open"
                writes = " +writes" if s.writes_allowed else ""
                typer.echo(
                    f"{s.id[:12]}  {s.interface.value}  {client}{writes}  "
                    f"{when(s.started_at)} → {end}  {s.tool_calls} calls"
                )

        emit(as_json, {"sessions": found}, render)
