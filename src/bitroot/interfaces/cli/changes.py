"""`bitroot changes` — what a change touched and what it may affect."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from bitroot.domain.changes import ChangedFile, ChangeType, ImpactItem, ImpactReport
from bitroot.interfaces.cli.common import JsonOption, emit, open_core
from bitroot.interfaces.cli.memory import ProjectOption

SYMBOLS_SHOWN = 12
_STATUS_MARK = {
    "added": "A",
    "modified": "M",
    "deleted": "D",
    "renamed": "R",
    "copied": "C",
    "type_changed": "T",
}
_CHANGE_MARK = {ChangeType.ADDED: "+", ChangeType.MODIFIED: "~", ChangeType.DELETED: "-"}


def changes(
    spec: Annotated[
        str | None,
        typer.Argument(
            help="A commit (REV), a range (A..B or A...B). Default: working tree vs HEAD.",
            show_default=False,
        ),
    ] = None,
    staged: Annotated[bool, typer.Option("--staged", help="Staged changes vs HEAD.")] = False,
    depth: Annotated[
        int, typer.Option("--depth", "-d", min=1, max=4, help="Hops to follow from a change.")
    ] = 2,
    limit: Annotated[
        int, typer.Option("--limit", "-n", min=1, max=500, help="Items per section.")
    ] = 25,
    resolved_only: Annotated[
        bool, typer.Option("--resolved-only", help="Ignore links BitRoot inferred heuristically.")
    ] = False,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """Changed symbols, their known dependents, potentially affected code, related tests
    and memories to review. Candidates to check — not predictions that anything breaks."""
    with open_core(as_json) as core:
        report = core.changes.analyse(
            project,
            spec,
            staged=staged,
            depth=depth,
            include_inferred=not resolved_only,
            limit=limit,
        )
        emit(as_json, report, lambda: _render(report))


def _render(report: ImpactReport) -> None:
    subject = f' "{report.subject}"' if report.subject else ""
    typer.echo(f"Changes in {report.project_name}: {report.spec} ({report.old} → {report.new})")
    if subject:
        typer.echo(f" {subject.strip()}")
    totals = report.totals
    typer.echo(f"{totals['files']} file(s), {totals['symbols']} symbol(s) changed")
    for warning in report.warnings:
        typer.secho(f"Warning: {warning}", fg=typer.colors.YELLOW)
    if not report.files:
        typer.echo("No changes.")
        return

    typer.echo("\nChanged:")
    for file in report.files:
        _render_file(file)

    sections = [
        ("Known dependents", "one resolved link from a change", report.known, "known_dependents"),
        (
            "Potentially affected",
            "further away, through an inferred link, or a name match only",
            report.potential,
            "potentially_affected",
        ),
        ("Related tests", "test code that reaches a change", report.tests, "tests"),
    ]
    for title, meaning, items, key in sections:
        shown = f", showing {len(items)}" if len(items) < totals[key] else ""
        typer.echo(f"\n{title} ({totals[key]}{shown}) — {meaning}:")
        if not items:
            typer.echo("  none found in the index")
        for item in items:
            _render_item(item)

    typer.echo(f"\nMemories to review ({len(report.memories)}):")
    for entry in report.memories:
        typer.echo(f"  {entry.memory.id[:8]}  {entry.memory.title}")
        typer.echo(f"     {entry.reason}")
    typer.echo(
        "\nThese are places to check, not predicted failures. Inferred links and name "
        "matches may be wrong."
    )


def _render_file(file: ChangedFile) -> None:
    mark = _STATUS_MARK.get(file.status, "?")
    name = (
        f"{file.old_path} → {file.path}"
        if file.old_path and file.status != "deleted"
        else file.path
    )
    typer.echo(f"  {mark} {name} (+{file.lines_added} -{file.lines_removed})")
    if not file.analysed:
        typer.echo(f"      not analysed: {file.note}")
        return
    if file.note:
        typer.echo(f"      note: {file.note}")
    for symbol in file.symbols[:SYMBOLS_SHOWN]:
        detail = " (signature changed)" if symbol.signature_changed else ""
        typer.echo(
            f"      {_CHANGE_MARK[symbol.change]} {symbol.qualified_name} "
            f"[{symbol.kind.value}]{detail}"
        )
    if len(file.symbols) > SYMBOLS_SHOWN:
        typer.echo(f"      … {len(file.symbols) - SYMBOLS_SHOWN} more")
    if file.module_lines:
        lines = ", ".join(str(n) for n in file.module_lines[:8])
        more = " …" if len(file.module_lines) > 8 else ""
        typer.echo(f"      module-level lines {lines}{more}")
    if file.import_lines:
        lines = ", ".join(str(n) for n in file.import_lines[:8])
        more = " …" if len(file.import_lines) > 8 else ""
        typer.echo(f"      import lines {lines}{more} (importers are not affected)")


def _render_item(item: ImpactItem) -> None:
    marker = " [inferred]" if item.resolution.value == "inferred" else ""
    if item.changed_in_diff:
        marker += " [changed in this diff]"
    typer.echo(f"  {item.label}{marker}")
    typer.echo(f"     {item.reason}")
