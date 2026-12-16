"""`bitroot memory …` — record and review engineering memory."""

from __future__ import annotations

import getpass
import json
import os
import sys
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from bitroot.domain.errors import InvalidInputError
from bitroot.domain.memory import (
    HIGH_SEVERITY_TAG,
    Confidence,
    Memory,
    MemoryKind,
    MemoryStatus,
    MemorySuggestion,
    OverlapKind,
    Provenance,
    RecordingMode,
    SourceType,
    SuggestionStatus,
    parse_evidence,
)
from bitroot.domain.scope import scope_tags
from bitroot.interfaces.cli.common import JsonOption, emit, open_core, when
from bitroot.services.memory import AnchorSpec, NewMemory
from bitroot.services.review_comments import fetch_review_comments
from bitroot.storage.memory import MemoryFilter


class Severity(StrEnum):
    normal = "normal"
    high = "high"  # stored as the tag severity:high (ADR 0043)


AUTHOR_ENV_VAR = "BITROOT_AUTHOR"

memory_app = typer.Typer(
    help="Record and review engineering memory: decisions, constraints, bugs, fixes…",
    no_args_is_help=True,
)

ProjectOption = Annotated[
    Path, typer.Option("--project", "-p", help="Path inside the project (default: cwd).")
]
AuthorOption = Annotated[
    str | None,
    typer.Option(help=f"Who is recording this (default: ${AUTHOR_ENV_VAR} or your username)."),
]
SourceOption = Annotated[SourceType, typer.Option("--source", help="Who the knowledge comes from.")]
IdArgument = Annotated[str, typer.Argument(help="Memory id or unique prefix (4+ chars).")]


def _author(explicit: str | None) -> str:
    return explicit or os.environ.get(AUTHOR_ENV_VAR) or getpass.getuser()


def _anchor_specs(files: list[Path], symbols: list[str], root: Path) -> list[AnchorSpec]:
    specs = [AnchorSpec(path=_anchor_path(f, root)) for f in files]
    for value in symbols:
        path, sep, name = value.rpartition("::")
        if not sep or not path or not name:
            raise InvalidInputError(f"--symbol must look like PATH::Qualified.name, got '{value}'")
        specs.append(AnchorSpec(path=_anchor_path(Path(path), root), symbol=name))
    return specs


def _anchor_path(path: Path, root: Path) -> Path:
    """A relative anchor is taken from the current directory, or else from the project
    root (as the MCP tools take it), so `-p ROOT -f src/x.py` works from anywhere."""
    path = path.expanduser()
    if path.is_absolute() or path.exists() or not (root / path).exists():
        return path
    return root / path


def _review_marker(memory: Memory) -> str:
    return "  [needs review]" if memory.freshness and memory.freshness.needs_review else ""


def _print_line(memory: Memory) -> None:
    status = "" if memory.status is MemoryStatus.ACTIVE else f" ({memory.status.value})"
    typer.echo(
        f"{memory.id[:8]}  {memory.kind.value:<11} {memory.confidence.value:<8}  "
        f"{memory.title}{status}{_review_marker(memory)}"
    )
    extras = [f"#{t}" for t in memory.tags] + [a.label for a in memory.anchors]
    if extras:
        typer.echo(f"{'':10}{'  '.join(extras)}")


def _print_full(memory: Memory) -> None:
    p = memory.provenance
    typer.echo(f"{memory.title}")
    typer.echo(f"  id:          {memory.id}")
    typer.echo(f"  kind:        {memory.kind.value}")
    typer.echo(f"  status:      {memory.status.value}")
    if memory.superseded_by:
        typer.echo(f"  replaced by: {memory.superseded_by}")
    typer.echo(f"  confidence:  {memory.confidence.value}")
    ref = f" ({p.source_ref})" if p.source_ref else ""
    typer.echo(f"  source:      {p.source_type.value}: {p.author}{ref}")
    typer.echo(f"  created:     {when(memory.created_at)}")
    verified = when(memory.last_verified_at) if memory.last_verified_at else "never"
    typer.echo(f"  verified:    {verified}")
    if memory.tags:
        typer.echo(f"  tags:        {', '.join(memory.tags)}")
    for anchor in memory.anchors:
        typer.echo(f"  anchor:      {anchor.label}")
    for e in memory.evidence:
        typer.echo(f"  evidence:    {e.kind.value}: {e.ref}")
    if memory.freshness is not None:
        if memory.freshness.needs_review:
            typer.secho("  needs review:", fg=typer.colors.YELLOW)
            for f in memory.freshness.findings:
                where = f"{f.anchor}: " if f.anchor else ""
                typer.secho(f"    - {where}{f.detail}", fg=typer.colors.YELLOW)
        else:
            typer.echo("  freshness:   fresh")
    if memory.body:
        typer.echo("")
        for line in memory.body.splitlines():
            typer.echo(f"  {line}")


@memory_app.command("add")
def add(
    kind: Annotated[MemoryKind, typer.Argument(help="What kind of knowledge this is.")],
    title: Annotated[str, typer.Argument(help="One-line summary.")],
    body: Annotated[
        str, typer.Option("--body", "-b", help="Details and rationale. Use '-' to read stdin.")
    ] = "",
    tag: Annotated[list[str] | None, typer.Option("--tag", "-t", help="Repeatable.")] = None,
    severity: Annotated[
        Severity,
        typer.Option(help="high: a break does real harm; briefings never drop it for room."),
    ] = Severity.normal,
    scope: Annotated[
        list[str] | None,
        typer.Option(
            help="What changes it applies to: every, or a kind (database, dependencies, api, "
            "text, ui, mobile, containers, ci, infrastructure, docs). Repeatable. "
            "Default: read from the title."
        ),
    ] = None,
    file: Annotated[
        list[Path] | None, typer.Option("--file", "-f", help="Anchor to a file. Repeatable.")
    ] = None,
    symbol: Annotated[
        list[str] | None,
        typer.Option("--symbol", "-s", help="Anchor to PATH::Qualified.name. Repeatable."),
    ] = None,
    source: SourceOption = SourceType.HUMAN,
    author: AuthorOption = None,
    ref: Annotated[str | None, typer.Option(help="Commit, PR, issue or URL.")] = None,
    evidence: Annotated[
        list[str] | None,
        typer.Option(
            "--evidence",
            "-e",
            help="Why it holds, as KIND:REF (commit, file, test, adr, session, issue, url), "
            "e.g. commit:3f2a9c1 or test:tests/test_a.py::test_b. Repeatable.",
        ),
    ] = None,
    confidence: Annotated[
        Confidence | None,
        typer.Option(help="Override the default (human: verified, agent: asserted)."),
    ] = None,
    supersedes: Annotated[
        str | None, typer.Option(help="Id of an active memory this one replaces.")
    ] = None,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """Record a new memory, optionally anchored to the code it describes."""
    with open_core(as_json) as core:
        text = sys.stdin.read() if body == "-" else body
        try:
            scoped = scope_tags(scope or [])
        except ValueError as exc:
            raise InvalidInputError(str(exc)) from exc
        memory = core.memory.add(
            project,
            NewMemory(
                kind=kind,
                title=title,
                body=text,
                provenance=Provenance(source, _author(author), ref),
                confidence=confidence,
                tags=[
                    *(tag or []),
                    *([HIGH_SEVERITY_TAG] if severity is Severity.high else []),
                    *scoped,
                ],
                anchors=_anchor_specs(
                    file or [], symbol or [], core.projects.find_project(project).root_path
                ),
                evidence=[parse_evidence(e) for e in evidence or []],
            ),
            supersedes=supersedes,
        )
        overlaps = core.memory.overlaps(project, memory.id)

        def render() -> None:
            typer.echo(f"Recorded {memory.kind.value} {memory.id[:8]}: {memory.title}")
            if supersedes:
                typer.echo(f"  supersedes {supersedes}")
            for o in overlaps:
                other = o.first if o.second == memory.id else o.second
                if o.kind is OverlapKind.IDENTICAL:
                    typer.secho(
                        f"  identical to {other[:8]}, recorded earlier: keep one with "
                        f"`bitroot memory retract {memory.id[:8]} --reason duplicate`",
                        fg=typer.colors.YELLOW,
                    )
                    continue
                typer.secho(
                    f"  compare with {other[:8]}: {o.detail} "
                    f"(use --supersedes {other[:8]} if this replaces it)",
                    fg=typer.colors.YELLOW,
                )

        emit(as_json, memory, render)


@memory_app.command("overlaps")
def overlaps_command(project: ProjectOption = Path("."), as_json: JsonOption = False) -> None:
    """List active memories that may conflict or repeat each other.

    Flags guidance (decisions, constraints, conventions, instructions) anchored to the
    same code, and near-identical titles. BitRoot cannot tell whether they actually
    disagree; read both, then supersede or retract one if needed.
    """
    with open_core(as_json) as core:
        found = core.memory.overlaps(project)
        titles = {m.id: m.title for m in core.memory.list_memories(project)}

        def render() -> None:
            if not found:
                typer.echo("No overlapping memories.")
            for o in found:
                typer.echo(f"{o.kind.value.replace('_', ' ')}: {o.detail}")
                typer.echo(f"  {o.first[:8]}  {titles.get(o.first, '?')}")
                typer.echo(f"  {o.second[:8]}  {titles.get(o.second, '?')}")

        emit(as_json, {"overlaps": found}, render)


def waiting_line(count: int) -> str:
    """The review nudge (ADR 0061): suggestions only reach agents once a person approves."""
    return f"{count:,} suggested by agents, waiting for your review (`bitroot memory suggestions`)"


@memory_app.command("list")
def list_command(
    kind: Annotated[list[MemoryKind] | None, typer.Option("--kind", "-k")] = None,
    tag: Annotated[list[str] | None, typer.Option("--tag", "-t")] = None,
    path: Annotated[
        Path | None, typer.Option("--path", help="Only memories anchored at/under this path.")
    ] = None,
    status: Annotated[
        list[MemoryStatus] | None, typer.Option("--status", help="Default: active.")
    ] = None,
    all_statuses: Annotated[bool, typer.Option("--all", help="Include every status.")] = False,
    review: Annotated[
        bool, typer.Option("--review", help="Only memories that need review.")
    ] = False,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """List memories, newest first."""
    statuses = list(MemoryStatus) if all_statuses else (status or [MemoryStatus.ACTIVE])
    filters = MemoryFilter(statuses=statuses, kinds=kind or [], tags=[t.lower() for t in tag or []])
    with open_core(as_json) as core:
        memories = core.memory.list_memories(
            project, filters, needs_review_only=review, anchored_to=path
        )

        waiting = core.memory_review.pending_count(core.projects.find_project(project))

        def render() -> None:
            if not memories:
                typer.echo("No memories match. Record one with `bitroot memory add`.")
            for m in memories:
                _print_line(m)
            if waiting:
                typer.secho(waiting_line(waiting), fg=typer.colors.YELLOW)

        emit(as_json, {"memories": memories}, render)


@memory_app.command("show")
def show(
    memory_id: IdArgument, project: ProjectOption = Path("."), as_json: JsonOption = False
) -> None:
    """Show a memory in full, with its freshness and history."""
    with open_core(as_json) as core:
        detail = core.memory.get(project, memory_id)

        def render() -> None:
            _print_full(detail.memory)
            typer.echo("")
            typer.echo("  history:")
            for e in detail.events:
                note = f" — {e.detail}" if e.detail else ""
                typer.echo(f"    {when(e.at)}  {e.action.value} by {e.actor}{note}")

        emit(as_json, detail, render)


@memory_app.command("verify")
def verify(
    memory_id: IdArgument,
    note: Annotated[str | None, typer.Option(help="What was checked.")] = None,
    source: SourceOption = SourceType.HUMAN,
    author: AuthorOption = None,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """Confirm a memory still holds; re-baselines its anchors to the current code."""
    with open_core(as_json) as core:
        memory = core.memory.verify(project, memory_id, _author(author), by=source, note=note)
        emit(
            as_json,
            memory,
            lambda: typer.echo(f"Verified {memory.id[:8]} ({memory.confidence.value})"),
        )


@memory_app.command("retract")
def retract(
    memory_id: IdArgument,
    reason: Annotated[str, typer.Option(help="Why it is wrong or no longer relevant.")],
    author: AuthorOption = None,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """Withdraw a memory. It is kept, with its history, but no longer active."""
    with open_core(as_json) as core:
        memory = core.memory.retract(project, memory_id, _author(author), reason)
        emit(as_json, memory, lambda: typer.echo(f"Retracted {memory.id[:8]}: {memory.title}"))


@memory_app.command("import")
def import_files(
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show what would change without recording it.")
    ] = False,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """Import AGENTS.md/CLAUDE.md-style instructions and ADRs already in the repository.

    Files are only read. Imported memories are labelled 'asserted' and point back at
    their file and section; re-running updates or retracts them to match the files."""
    with open_core(as_json) as core:
        report = core.memory_import.run(project, dry_run=dry_run)

        def render() -> None:
            verb = "Would import" if report.dry_run else "Imported"
            if not report.files:
                typer.echo("No instruction files or ADRs found.")
            else:
                typer.echo(f"Read {len(report.files)} file(s): {', '.join(report.files)}")
            typer.echo(
                f"{verb}: {len(report.added)} new, {len(report.updated)} updated, "
                f"{len(report.retracted)} retracted, {report.unchanged} unchanged"
            )
            for title in report.added:
                typer.echo(f"  + {title}")
            for title in report.updated:
                typer.echo(f"  ~ {title}")
            for title in report.retracted:
                typer.echo(f"  - {title}")
            for line in report.skipped:
                typer.echo(f"  skipped {line}")

        emit(as_json, report, render)


@memory_app.command("export")
def export_command(
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Write to this file (default: standard output)."),
    ] = None,
    include_inactive: Annotated[
        bool, typer.Option("--all", help="Also export superseded and retracted memories.")
    ] = False,
    force: Annotated[
        bool, typer.Option("--force", help="Overwrite --output if it exists.")
    ] = False,
    project: ProjectOption = Path("."),
) -> None:
    """Export the project's memories as JSON, with who recorded each one and how.

    Keep it as a backup, or load it on another machine or a teammate's with
    `bitroot memory load`. The export can contain anything your team wrote down:
    treat it like the source code."""
    with open_core(False) as core:
        if output is not None and output.exists() and not force:
            raise InvalidInputError(f"{output} exists; use --force to overwrite it")
        document = core.memory_transfer.export(project, include_inactive)
    text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    if output is None:
        sys.stdout.write(text)
        return
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # owner only
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    typer.echo(f"Exported {len(document['memories'])} memories to {output}", err=True)


@memory_app.command("load")
def load_command(
    file: Annotated[Path, typer.Argument(help="A file written by `bitroot memory export`.")],
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show what would be added without recording it.")
    ] = False,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """Add the memories in an export that this project does not have yet.

    Who recorded each memory is kept; trust is never raised (an agent's memory is not
    loaded as verified). Anchors to files this checkout does not have are dropped."""
    with open_core(as_json) as core:
        try:
            document = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise InvalidInputError(f"Cannot read {file}: {exc}") from exc
        report = core.memory_transfer.load(project, document, dry_run)

        def render() -> None:
            verb = "Would add" if report.dry_run else "Added"
            typer.echo(
                f"{verb} {len(report.added)} memories; {report.already_present} already present"
            )
            for title in report.added:
                typer.echo(f"  + {title}")
            for line in report.dropped_anchors:
                typer.echo(f"  dropped anchor {line}")
            for line in report.skipped:
                typer.echo(f"  skipped {line}")

        emit(as_json, report, render)


# -- suggestions from agents (ADR 0034) ----------------------------------------------------

SuggestionArgument = Annotated[str, typer.Argument(help="Suggestion id or unique prefix.")]


def _print_suggestion(s: MemorySuggestion, full: bool = False) -> None:
    p = s.provenance
    status = "" if s.status is SuggestionStatus.PENDING else f" ({s.status.value})"
    typer.echo(f"{s.id[:8]}  {s.kind.value:<11} by {p.author:<14} {s.title}{status}")
    extras = [f"#{t}" for t in s.tags] + [a.label for a in s.anchors]
    if s.supersedes:
        extras.append(f"replaces {s.supersedes[:8]}")
    if extras:
        typer.echo(f"{'':10}{'  '.join(extras)}")
    if full:
        if s.body:
            typer.echo(_indent_body(s.body))
        typer.echo(
            f"{'':10}suggested {when(s.suggested_at)}"
            + (f" ({p.source_ref})" if p.source_ref else "")
        )
        if s.decided_at:
            note = f": {s.decision_note}" if s.decision_note else ""
            typer.echo(f"{'':10}{s.status.value} by {s.decided_by} {when(s.decided_at)}{note}")


def _indent_body(text: str) -> str:
    return "\n".join(f"{'':10}{line}" for line in text.splitlines())


@memory_app.command("observe")
def observe(
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show what would be suggested; change nothing.")
    ] = False,
    reviews: Annotated[
        bool,
        typer.Option(
            "--reviews",
            help="Also read inline review comments on recent merged pull requests "
            "(needs the GitHub CLI, signed in) and suggest the ones that read like "
            "guidance (ADR 0098).",
        ),
    ] = False,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """Suggest what BitRoot can see for itself: check commands in build files, recent
    fix commits and, with --reviews, reviewers' comments. Each waits for your review;
    nothing is trusted automatically."""
    with open_core(as_json) as core:
        comments = None
        if reviews:
            root = core.projects.find_project(project).root_path
            comments = fetch_review_comments(root)
        report = core.memory_observe.observe(project, dry_run=dry_run, reviews=comments)

        def render() -> None:
            verb = "Would suggest" if dry_run else "Suggested"
            typer.echo(f"{verb} {len(report.suggested)}; {report.already} already known.")
            for title in report.suggested:
                typer.echo(f"  + {title}")
            for line in report.skipped:
                typer.secho(f"  skipped {line}", fg=typer.colors.YELLOW)
            if report.suggested and not dry_run:
                typer.echo("Review them with `bitroot memory suggestions`.")

        emit(as_json, report, render)


@memory_app.command("suggestions")
def suggestions_command(
    include_decided: Annotated[
        bool, typer.Option("--all", help="Also show approved and rejected suggestions.")
    ] = False,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """Memories agents suggested, waiting for a person (oldest first)."""
    statuses = tuple(SuggestionStatus) if include_decided else (SuggestionStatus.PENDING,)
    with open_core(as_json) as core:
        found = core.memory_review.list_suggestions(project, statuses)

        def render() -> None:
            if not found:
                typer.echo("No suggestions waiting." if not include_decided else "No suggestions.")
                return
            for s in found:
                _print_suggestion(s, full=True)
            if not include_decided:
                typer.echo(
                    "\nApprove: bitroot memory approve ID [--verify]   "
                    "Reject: bitroot memory reject ID --reason TEXT"
                )

        emit(as_json, found, render)


@memory_app.command("approve")
def approve_command(
    suggestion_id: SuggestionArgument,
    verify: Annotated[
        bool, typer.Option("--verify", help="Also verify it: you vouch that it is true.")
    ] = False,
    note: Annotated[str | None, typer.Option(help="Why, or what you checked.")] = None,
    author: AuthorOption = None,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """Make an agent's suggestion a team memory. It stays labelled as the agent's and
    `asserted` unless you also --verify it."""
    with open_core(as_json) as core:
        result = core.memory_review.approve(project, suggestion_id, _author(author), verify, note)
        memory = result.memory
        emit(
            as_json,
            result,
            lambda: typer.echo(
                f"Approved: memory {memory.id[:8]} ({memory.confidence.value}): {memory.title}"
            ),
        )


@memory_app.command("reject")
def reject_command(
    suggestion_id: SuggestionArgument,
    reason: Annotated[str, typer.Option(help="Why it should not become a memory.")],
    author: AuthorOption = None,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """Turn down an agent's suggestion. It is kept, with the reason, for the record."""
    with open_core(as_json) as core:
        s = core.memory_review.reject(project, suggestion_id, _author(author), reason)
        emit(as_json, s, lambda: typer.echo(f"Rejected {s.id[:8]}: {s.title}"))


@memory_app.command("policy")
def policy_command(
    mode: Annotated[
        RecordingMode | None,
        typer.Argument(
            help="review: a person approves each agent memory (default). record: agents' "
            "memories are recorded at once (still labelled as theirs and asserted)."
        ),
    ] = None,
    kinds: Annotated[
        list[MemoryKind] | None,
        typer.Option("--kind", help="Only for this kind (repeatable). Default: all kinds."),
    ] = None,
    author: AuthorOption = None,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """Show or set how memories from agents are handled in this project."""
    with open_core(as_json) as core:
        if mode is None:
            policy = core.memory_review.policy(project)
        else:
            policy = core.memory_review.set_policy(project, mode, _author(author), kinds or [])

        def render() -> None:
            typer.echo(f"Agent memories: {policy.default.value} (default)")
            for kind, kind_mode in sorted(policy.kinds.items()):
                typer.echo(f"  {kind.value:<11} {kind_mode.value}")

        emit(as_json, {"default": policy.default, "kinds": policy.kinds}, render)
