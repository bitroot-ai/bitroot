"""`bitroot graph …` — query relationships between files and symbols."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from bitroot.domain.errors import InvalidInputError
from bitroot.domain.relationships import GraphQueryResult, Link, RelatedEntity
from bitroot.interfaces.cli.common import JsonOption, emit, format_counts, open_core
from bitroot.interfaces.cli.memory import ProjectOption

graph_app = typer.Typer(
    help="Explore how code connects: dependencies, dependents, tests, paths.",
    no_args_is_help=True,
)

TargetArgument = Annotated[
    str, typer.Argument(help="A file, or PATH::Qualified.name for a symbol.", show_default=False)
]
DepthOption = Annotated[int, typer.Option("--depth", "-d", min=1, max=5, help="Hops to follow.")]
LimitOption = Annotated[int, typer.Option("--limit", "-n", min=1, max=500)]
ResolvedOnlyOption = Annotated[
    bool, typer.Option("--resolved-only", help="Ignore links BitRoot inferred heuristically.")
]


def _parse_target(value: str) -> tuple[Path, str | None]:
    path, sep, symbol = value.partition("::")
    if sep and not symbol:
        raise InvalidInputError(f"Expected PATH::Qualified.name, got '{value}'")
    return Path(path), (symbol or None)


def _describe(link: Link) -> str:
    line = f":{link.line}" if link.line else ""
    return f"{link.kind.value} ({link.resolution.value}, {link.method}{line})"


def _render(result: GraphQueryResult) -> None:
    title = {"dependencies": "Dependencies of", "dependents": "Dependents of", "tests": "Tests for"}
    shown = len(result.results)
    more = f", showing {shown}" if shown < result.total else ""
    typer.echo(
        f"{title[result.direction]} {result.target.label} "
        f"(depth {result.depth}): {result.total} found{more}"
    )
    for warning in result.warnings:
        typer.secho(f"  Warning: {warning}", fg=typer.colors.YELLOW)
    for entity in result.results:
        _render_entity(entity, result.direction == "dependencies")


def _render_entity(entity: RelatedEntity, outgoing: bool) -> None:
    last = entity.via[-1]
    marker = " [test]" if entity.is_test else ""
    typer.echo(f"  {entity.distance}  {entity.label}{marker}")
    detail = f"     {_describe(last)}"
    if entity.distance > 1:
        previous = last.source if outgoing else last.target
        detail += f" via {previous}"
    if entity.resolution.value != last.resolution.value:
        detail += f"; path {entity.resolution.value}"
    typer.echo(detail)


def _query(
    direction: str,
    target: str,
    depth: int,
    limit: int,
    resolved_only: bool,
    as_json: bool,
) -> None:
    with open_core(as_json) as core:
        path, symbol = _parse_target(target)
        query = {
            "dependencies": core.relationships.dependencies,
            "dependents": core.relationships.dependents,
            "tests": core.relationships.tests_for,
        }[direction]
        result = query(
            path, path, symbol, depth=depth, include_inferred=not resolved_only, limit=limit
        )
        emit(as_json, result, lambda: _render(result))


@graph_app.command("deps")
def dependencies(
    target: TargetArgument,
    depth: DepthOption = 1,
    limit: LimitOption = 50,
    resolved_only: ResolvedOnlyOption = False,
    as_json: JsonOption = False,
) -> None:
    """What TARGET uses: imports, calls, base classes, rendered components."""
    _query("dependencies", target, depth, limit, resolved_only, as_json)


@graph_app.command("dependents")
def dependents(
    target: TargetArgument,
    depth: DepthOption = 1,
    limit: LimitOption = 50,
    resolved_only: ResolvedOnlyOption = False,
    as_json: JsonOption = False,
) -> None:
    """What uses TARGET — code a change to it could affect (candidates, not certainties)."""
    _query("dependents", target, depth, limit, resolved_only, as_json)


@graph_app.command("tests")
def tests(
    target: TargetArgument,
    depth: DepthOption = 2,
    limit: LimitOption = 50,
    resolved_only: ResolvedOnlyOption = False,
    as_json: JsonOption = False,
) -> None:
    """Test code that reaches TARGET, or is named after it."""
    _query("tests", target, depth, limit, resolved_only, as_json)


@graph_app.command("path")
def path(
    source: TargetArgument,
    target: TargetArgument,
    as_json: JsonOption = False,
) -> None:
    """The shortest chain of relationships from SOURCE to TARGET."""
    with open_core(as_json) as core:
        source_path, source_symbol = _parse_target(source)
        target_path, target_symbol = _parse_target(target)
        result = core.relationships.path_between(
            source_path, source_path, target_path, source_symbol, target_symbol
        )

        def render() -> None:
            for warning in result.warnings:
                typer.secho(f"Warning: {warning}", fg=typer.colors.YELLOW)
            if not result.links:
                typer.echo(f"No path from {result.source.label} to {result.target.label}.")
                return
            typer.echo(result.links[0].source)
            for link in result.links:
                typer.echo(f"  -> {link.target}   {_describe(link)}")

        emit(as_json, result, render)


@graph_app.command("stats")
def stats(project: ProjectOption = Path("."), as_json: JsonOption = False) -> None:
    """Relationship counts, hub files, external packages and import cycles."""
    with open_core(as_json) as core:
        result = core.relationships.stats(project)

        def render() -> None:
            for warning in result.warnings:
                typer.secho(f"Warning: {warning}", fg=typer.colors.YELLOW)
            typer.echo("Relationships:")
            for kind, by_resolution in result.relationships.items():
                typer.echo(f"  {kind:<9} {format_counts(by_resolution)}")
            sections = [
                ("Most depended-on files (distinct dependent files)", result.most_depended_on),
                ("Files with most dependencies", result.most_dependencies),
                ("External packages (importing files)", result.external_packages),
            ]
            for title, rows in sections:
                typer.echo(f"{title}:")
                for name, count in rows:
                    typer.echo(f"  {count:>5}  {name}")
            typer.echo(f"Import cycles: {len(result.import_cycles)} shown")
            for cycle in result.import_cycles:
                typer.echo(
                    f"  {len(cycle)} files: {', '.join(cycle[:4])}{' …' if len(cycle) > 4 else ''}"
                )

        emit(as_json, result, render)
