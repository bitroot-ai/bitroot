"""`bitroot` command-line interface.

Every command supports ``--json`` so scripts and AI agents get the same
structured data the future HTTP API and MCP tools will return.
"""

from __future__ import annotations

import json
import os
import platform
import sys
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer

from bitroot import FEEDBACK_URL, __version__
from bitroot.domain.errors import BitrootError
from bitroot.domain.history import Interface
from bitroot.domain.models import FileChanges, IndexRunStatus, ParseStats
from bitroot.domain.search import ResultKind
from bitroot.interfaces.cli.changes import changes
from bitroot.interfaces.cli.common import (
    JsonOption,
    PathArgument,
    emit,
    format_counts,
    open_core,
    when,
)
from bitroot.interfaces.cli.graph import graph_app
from bitroot.interfaces.cli.handover import handover_app
from bitroot.interfaces.cli.history import history_app
from bitroot.interfaces.cli.hook import hook
from bitroot.interfaces.cli.memory import ProjectOption, memory_app
from bitroot.interfaces.cli.setup import claude, setup
from bitroot.services.search import render_markdown

app = typer.Typer(
    name="bitroot",
    help=(
        "BitRoot — Engineering Intelligence for humans and AI agents.\n\n"
        "Start here: `bitroot setup` in your repository. Something wrong? `bitroot doctor`."
    ),
    no_args_is_help=True,
    add_completion=False,
)
app.command("setup")(setup)
app.command("hook")(hook)
app.command("claude", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})(
    claude
)
app.add_typer(memory_app, name="memory")
app.add_typer(graph_app, name="graph")
app.add_typer(history_app, name="history")
app.add_typer(handover_app, name="handover")
app.command("changes")(changes)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"bitroot {__version__}")
        raise typer.Exit()


@app.callback()
def _root(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_version_callback, is_eager=True, help="Show version."),
    ] = False,
) -> None:
    """BitRoot — Engineering Intelligence for humans and AI agents."""


@app.command()
def init(
    path: PathArgument = Path("."),
    name: Annotated[str | None, typer.Option(help="Project name (default: folder name).")] = None,
    as_json: JsonOption = False,
) -> None:
    """Register a repository as a BitRoot project. Safe to run repeatedly."""
    with open_core(as_json) as core:
        result = core.projects.init_project(path, name=name)

        def render() -> None:
            verb = "Initialized" if result.created else "Already initialized"
            typer.echo(f"{verb} project '{result.project.name}' at {result.project.root_path}")
            typer.echo(f"Data stored in {core.settings.home}")

        emit(as_json, result, render)


@app.command()
def index(
    path: PathArgument = Path("."),
    full: Annotated[
        bool, typer.Option("--full", help="Re-read every file, not only changed ones.")
    ] = False,
    as_json: JsonOption = False,
) -> None:
    """Scan and parse the project containing PATH, updating its stored index."""
    with open_core(as_json) as core:
        run = core.index.index_project(path, full=full)

        def render() -> None:
            c = run.changes or FileChanges()
            elapsed = (run.finished_at - run.started_at).total_seconds() if run.finished_at else 0
            noun = "file" if c.total == 1 else "files"
            typer.echo(f"Indexed {c.total:,} {noun} via {run.source} in {elapsed:.2f}s")
            typer.echo(
                f"  {c.added:,} added, {c.modified:,} modified, "
                f"{c.deleted:,} deleted, {c.unchanged:,} unchanged"
            )
            if run.skipped:
                typer.echo(f"  Skipped: {format_counts(run.skipped)}")
            ps = run.parsing or ParseStats()
            parsed = ps.parsed + ps.partial + ps.failed
            line = f"  Parsed {parsed:,} changed {'file' if parsed == 1 else 'files'}"
            problems = {
                k: v for k, v in (("with syntax errors", ps.partial), ("failed", ps.failed)) if v
            }
            if problems:
                line += " (" + ", ".join(f"{v:,} {k}" for k, v in problems.items()) + ")"
            typer.echo(line)

        emit(as_json, run, render)


@app.command()
def status(path: PathArgument = Path("."), as_json: JsonOption = False) -> None:
    """Show the BitRoot project containing PATH and the state of its index."""
    with open_core(as_json) as core:
        result = core.index.get_status(path)

        def render() -> None:
            p = result.project
            typer.echo(f"Project:    {p.name}")
            typer.echo(f"Root:       {p.root_path}")
            typer.echo(f"ID:         {p.id}")
            typer.echo(f"Created:    {when(p.created_at)}")
            typer.echo(f"Index:      {result.index_state.value.replace('_', ' ')}")
            if result.last_successful_run:
                done = result.last_successful_run
                typer.echo(f"Indexed at: {when(done.started_at)}")
                if done.revision:
                    typer.echo(f"Revision:   {done.revision[:12]} (plus any uncommitted changes)")
                typer.echo(f"Files:      {result.file_count:,}")
                if result.roles:
                    typer.echo(f"Roles:      {format_counts(result.roles)}")
                if result.languages:
                    typer.echo(f"Languages:  {format_counts(result.languages, limit=8)}")
                typer.echo(
                    f"Structure:  {result.symbol_count:,} symbols, {result.import_count:,} imports"
                )
                if result.relationships:
                    typer.echo(f"Links:      {format_counts(result.relationships)}")
                if result.parse_issues:
                    hint = (
                        " (stale: changed since last index)"
                        if "stale" in result.parse_issues
                        else ""
                    )
                    typer.secho(
                        f"Parse issues: {format_counts(result.parse_issues)}{hint}",
                        fg=typer.colors.YELLOW,
                    )
            if result.memories:
                review = result.memories.get("needs_review", 0)
                waiting = result.memories.get("suggested", 0)
                counts = {
                    k: v
                    for k, v in result.memories.items()
                    if k not in ("needs_review", "suggested")
                }
                line = f"Memories:   {format_counts(counts) or 'none'}"
                typer.echo(line)
                if review:
                    typer.secho(
                        f"            {review:,} need review (`bitroot memory list --review`)",
                        fg=typer.colors.YELLOW,
                    )
                if waiting:
                    typer.secho(
                        f"            {waiting:,} suggested by agents, waiting for you "
                        "(`bitroot memory suggestions`)",
                        fg=typer.colors.YELLOW,
                    )
            last = result.last_run
            if last and last.status is not IndexRunStatus.SUCCEEDED:
                detail = f": {last.error}" if last.error else ""
                typer.secho(
                    f"Last run:   {last.status.value} at {when(last.started_at)}{detail}",
                    fg=typer.colors.YELLOW,
                )

        emit(as_json, result, render)


@app.command()
def outline(
    file: Annotated[Path, typer.Argument(help="An indexed source file.")],
    as_json: JsonOption = False,
) -> None:
    """Show the symbols and imports BitRoot extracted from FILE."""
    with open_core(as_json) as core:
        result = core.structure.outline(file)

        def render() -> None:
            status = result.parse_status.value if result.parse_status else "not parsed"
            typer.echo(f"{result.path}  [{result.language or 'unknown'}, {status}]")
            if result.parse_status is None:
                typer.echo("  No parser for this language yet.")
            if result.is_stale:
                typer.secho(
                    "  Stale: file changed since it was parsed. Run `bitroot index`.",
                    fg=typer.colors.YELLOW,
                )
            depth = {s.qualified_name: s.qualified_name.count(".") for s in result.symbols}
            for sym in result.symbols:
                indent = "  " * (depth[sym.qualified_name] + 1)
                lines = f"L{sym.start_line}-{sym.end_line}"
                typer.echo(f"{indent}{sym.kind.value:<9} {sym.signature}  {lines}")
                if sym.doc:
                    typer.echo(f"{indent}          {sym.doc}")
            if result.imports:
                typer.echo("  imports:")
                for ref in result.imports:
                    what = ref.module if ref.name is None else f"{ref.module} : {ref.name}"
                    alias = f" as {ref.alias}" if ref.alias else ""
                    typer.echo(f"    L{ref.line}  {what}{alias}")

        emit(as_json, result, render)


@app.command("log")
def file_log(
    file: Annotated[Path, typer.Argument(help="A file in a registered project.")],
    limit: Annotated[int, typer.Option("--limit", "-n", min=1, max=100)] = 10,
    together: Annotated[
        int, typer.Option("--together", min=0, max=100, help="Co-changed files to show.")
    ] = 10,
    as_json: JsonOption = False,
) -> None:
    """Recent commits that touched FILE and the files usually changed with it."""
    with open_core(as_json) as core:
        result = core.git_history.file_history(file, limit, together)

        def render() -> None:
            typer.echo(f"{result.path}: {result.commits} commit(s) in the stored history")
            for c in result.recent:
                day = c.committed_at.date().isoformat()
                typer.echo(f"  {c.sha[:10]}  {day}  {c.subject}  ({c.files_changed} files)")
            if result.co_changed:
                typer.echo("Usually changed together with:")
                for co in result.co_changed:
                    typer.echo(f"  {co.together:>3}x  {co.share:>4.0%}  {co.path}")
            for note in result.notes:
                typer.secho(f"Note: {note}", fg=typer.colors.YELLOW)

        emit(as_json, result, render)


@app.command()
def routes(
    match: Annotated[
        str | None, typer.Argument(help="Keep routes whose path, handler or file contains this.")
    ] = None,
    method: Annotated[str | None, typer.Option("--method", "-m", help="e.g. GET, POST.")] = None,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """List HTTP endpoints declared in the code (FastAPI, Flask, Django, Express, Next.js)."""
    with open_core(as_json) as core:
        found = core.structure.routes(project, method=method, match=match)

        def render() -> None:
            if not found:
                typer.echo("No HTTP routes found in the indexed code.")
                return
            for r in found:
                handler = f"  -> {r.handler}" if r.handler else ""
                stale = "  [file changed; re-index]" if r.is_stale else ""
                typer.echo(f"{r.method:<7} {r.route}{handler}  {r.path}:{r.line}{stale}")
            frameworks = sorted({r.framework for r in found})
            typer.echo(
                f"{len(found)} route(s), recognised by convention ({', '.join(frameworks)}). "
                "Paths are as written; prefixes mounted elsewhere are not applied."
            )

        emit(as_json, found, render)


@app.command()
def search(
    query: Annotated[str, typer.Argument(help="Words, identifiers or a question.")],
    kind: Annotated[
        list[ResultKind] | None, typer.Option("--kind", "-k", help="Repeatable. Default: all.")
    ] = None,
    limit: Annotated[int, typer.Option("--limit", "-n", min=1, max=100)] = 10,
    explain: Annotated[
        bool, typer.Option("--explain", help="Show matched words and ranking factors.")
    ] = False,
    project: ProjectOption = Path("."),
    as_json: JsonOption = False,
) -> None:
    """Search the project's code structure and engineering memory."""
    with open_core(as_json) as core:
        results = core.search.search(project, query, kinds=kind or list(ResultKind), limit=limit)

        def render() -> None:
            if not results.hits:
                typer.echo(f"No results for {query!r} (searched: {', '.join(results.terms)}).")
            for hit in results.hits:
                if hit.kind is ResultKind.SYMBOL:
                    where = f"{hit.path}:{hit.start_line}"
                    typer.echo(f"{hit.symbol_kind:<9} {hit.title}  {where}")
                    typer.echo(f"{'':10}{hit.signature}")
                elif hit.kind is ResultKind.FILE:
                    typer.echo(f"{'file':<9} {hit.path}")
                else:
                    m = hit.memory
                    assert m is not None
                    review = "  [needs review]" if m.freshness and m.freshness.needs_review else ""
                    typer.echo(
                        f"{'memory':<9} {m.title}  ({m.kind.value}, {m.confidence.value}, "
                        f"{m.id[:8]}){review}"
                    )
                if explain:
                    factors = ", ".join(hit.adjustments) or "none"
                    typer.echo(
                        f"{'':10}score {hit.score:.3f}; matched {', '.join(hit.matched)}; "
                        f"factors: {factors}"
                    )

        emit(as_json, results, render)


@app.command()
def context(
    task: Annotated[str, typer.Argument(help="What you (or an agent) are about to work on.")],
    output: Annotated[
        str, typer.Option("--format", help="markdown (for agents/humans) or json.")
    ] = "markdown",
    max_code: Annotated[int, typer.Option(min=0, max=50)] = 8,
    max_files: Annotated[int, typer.Option(min=0, max=50)] = 5,
    max_memories: Annotated[int, typer.Option(min=0, max=50)] = 8,
    max_related: Annotated[int, typer.Option(min=0, max=50)] = 6,
    project: ProjectOption = Path("."),
) -> None:
    """Build a context package for a task: relevant memories, symbols and files."""
    if output not in ("markdown", "json"):
        raise typer.BadParameter("--format must be 'markdown' or 'json'")
    as_json = output == "json"
    with open_core(as_json) as core:
        package = core.brief(
            project,
            task,
            Interface.CLI,
            max_code=max_code,
            max_files=max_files,
            max_memories=max_memories,
            max_related=max_related,
        )
        emit(as_json, package, lambda: typer.echo(render_markdown(package), nl=False))


@app.command("mcp")
def mcp_server(
    project: Annotated[
        Path | None,
        typer.Option(
            "--project",
            "-p",
            help="Project to serve (default: the directory the agent starts the server "
            "in, so one configuration can serve every project).",
        ),
    ] = None,
    allow_writes: Annotated[
        bool,
        typer.Option(
            "--allow-writes",
            help="Also offer refresh_index, which re-indexes the project.",
        ),
    ] = False,
    all_projects: Annotated[
        bool,
        typer.Option(
            "--all-projects",
            help="Let tools query other registered projects (adds a `project` argument "
            "to every tool, which costs agent context on every turn).",
        ),
    ] = False,
    core_tools: Annotated[
        bool,
        typer.Option(
            "--core-tools",
            help="Offer only retrieve_context, retrieve_memory, search_code, "
            "get_relationships and analyze_change_impact: for agents the briefing "
            "hook already briefs (ADR 0057).",
        ),
    ] = False,
    suggest: Annotated[
        bool,
        typer.Option(
            "--suggest/--no-suggest",
            help="Offer record_engineering_memory, so agents can suggest memories for a "
            "person to approve (ADR 0059). --no-suggest serves read tools only.",
        ),
    ] = True,
) -> None:
    """Serve this project's knowledge to AI agents over MCP (stdio).

    Read tools, plus record_engineering_memory (suggestions a person approves) unless
    --no-suggest; --allow-writes adds refresh_index. Configure your agent to launch
    `bitroot mcp -p <project>`, or `bitroot mcp` to serve whichever project the agent
    starts it in; stdout is reserved for the protocol.
    """
    try:
        from bitroot.interfaces.mcp.server import run_stdio
    except ImportError:
        typer.secho(
            "The MCP server needs the optional `mcp` dependency: "
            "uv sync --extra mcp (or pip install 'bitroot[mcp]').",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1) from None
    run_stdio(project, allow_writes, all_projects, core_tools, suggest)


@app.command("watch")
def watch(
    paths: Annotated[
        list[Path] | None,
        typer.Argument(help="Paths inside the projects to watch (default: the current one)."),
    ] = None,
    all_projects: Annotated[
        bool, typer.Option("--all", help="Watch every registered project.")
    ] = False,
    interval: Annotated[float, typer.Option(min=0.5, help="Seconds between checks.")] = 2.0,
) -> None:
    """Keep indexes current while you work: re-index whenever files change.

    Only changed files are read and parsed; nothing is written when nothing changed.
    Stop with Ctrl-C.
    """
    import threading

    from bitroot.config import Settings
    from bitroot.continuous import BackgroundIndexer, ProjectActivity
    from bitroot.core import Core

    with open_core(False) as core:
        if all_projects:
            chosen = {p.id: p.name for p in core.projects.list_projects()}
        else:
            found = [core.projects.find_project(p) for p in (paths or [Path(".")])]
            chosen = {p.id: p.name for p in found}
    if not chosen:
        typer.secho("No projects to watch. Run `bitroot init` first.", err=True)
        raise typer.Exit(code=1)

    def report(event: ProjectActivity) -> None:
        name = chosen.get(event.project_id, event.project_id)
        stamp = datetime.now().strftime("%H:%M:%S")
        if event.last_error:
            typer.secho(f"{stamp}  {name}: {event.last_error}", fg=typer.colors.RED, err=True)
        elif event.last_run is not None:
            c, parsed = event.last_run.changes, event.last_run.parsing
            if c is None:
                return
            count = f" · {parsed.parsed} parsed" if parsed is not None else ""
            typer.echo(
                f"{stamp}  {name}: {c.added} added, {c.modified} changed, {c.deleted} removed"
                + count
            )

    settings = Settings.from_env()
    indexer = BackgroundIndexer(
        lambda: Core.open(settings),
        watch=True,
        interval=interval,
        projects=set(chosen),
        listener=report,
    )
    typer.echo(f"Watching {', '.join(chosen.values())} (every {interval:g} s). Ctrl-C to stop.")
    indexer.start()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        typer.echo("Stopping…")
    finally:
        indexer.stop()


@app.command("savings")
def savings_cmd(
    project: Annotated[
        Path | None, typer.Option("--project", "-p", help="Only this project.")
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
) -> None:
    """How much smaller BitRoot's first briefings were than all your rules (ADR 0083).
    Estimates of context size, not measured whole-session savings."""
    import statistics

    from bitroot.config import Settings
    from bitroot.interfaces.briefing import briefing_sizes

    sizes = briefing_sizes(Settings.from_env())
    if project is not None:
        root = str(project.expanduser().resolve())
        sizes = [s for s in sizes if s.project == root or s.project.startswith(root + "/")]
    sizes = [s for s in sizes if s.rules]

    def med(values: list[int]) -> float:
        return statistics.median(values) if values else 0

    kept = sum(max(s.rules_tokens - s.briefing_tokens, 0) for s in sizes)
    summary = {
        "first_briefings": len(sizes),
        "projects": len({s.project for s in sizes}),
        "since": min((s.at for s in sizes), default=None),
        "rules_briefed_median": med([s.briefed for s in sizes]),
        "rules_median": med([s.rules for s in sizes]),
        "briefing_tokens_median": med([s.briefing_tokens for s in sizes]),
        "rules_tokens_median": med([s.rules_tokens for s in sizes]),
        "tokens_kept_out": kept,
        "estimate": "4 characters a token; first prompt of each session; context size only",
    }
    if as_json:
        typer.echo(json.dumps(summary, indent=2))
        return
    if not sizes:
        typer.echo(
            "No briefings recorded yet. They are counted from 0.1.0b16 on, once a project "
            "with rules gets its first prompt in a session."
        )
        return
    typer.echo("BitRoot briefing sizes (estimates: 4 characters a token, context size only)")
    typer.echo(
        f"  First briefings:     {len(sizes)} in {summary['projects']} project(s), "
        f"since {str(summary['since'])[:10]}"
    )
    typer.echo(
        f"  Rules briefed:       median {summary['rules_briefed_median']:g} of "
        f"{summary['rules_median']:g}"
    )
    typer.echo(
        f"  Briefing size:       median ~{summary['briefing_tokens_median']:,.0f} tokens, "
        f"against ~{summary['rules_tokens_median']:,.0f} for all the rules"
    )
    typer.echo(f"  Kept out of context: ~{kept:,} tokens on first prompts")
    typer.echo(
        "Agents resend context every turn, so the real effect differs; measured "
        "whole-session results: https://bitroot-delta.vercel.app/benchmarks"
    )


@app.command("squeeze", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def squeeze_cmd(
    ctx: typer.Context,
    show_stats: Annotated[
        bool, typer.Option("--stats", help="Total what BitRoot has shortened so far.")
    ] = False,
) -> None:
    """Run a command and print a shortened copy of long output (ADR 0081). The full
    output is saved; the exit code is the command's."""
    from bitroot.config import Settings
    from bitroot.interfaces import squeeze

    settings = Settings.from_env()
    if show_stats:
        typer.echo(json.dumps(squeeze.stats(settings), indent=2))
        return
    argv = [a for a in ctx.args if a != "--"] if ctx.args[:1] == ["--"] else list(ctx.args)
    if not argv:
        raise typer.BadParameter("give a command after --, e.g. bitroot squeeze -- pytest")
    code, text = squeeze.run(argv, settings)
    sys.stdout.write(text if text.endswith("\n") or not text else text + "\n")
    raise typer.Exit(code=code)


@app.command("feedback")
def feedback(
    open_browser: Annotated[
        bool, typer.Option("--open", help="Open the feedback page in your browser.")
    ] = False,
) -> None:
    """Where to report a problem or an idea. BitRoot sends nothing by itself."""
    typer.echo(f"Report a problem or an idea: {FEEDBACK_URL}/issues/new/choose")
    typer.echo("Please include these lines:")
    typer.echo(f"  bitroot {__version__}")
    typer.echo(f"  Python {platform.python_version()} on {platform.system()} {platform.machine()}")
    typer.echo("Run `bitroot doctor` and paste its output if something looks broken.")
    typer.echo("Used it for a while? `bitroot report --open` prepares a tester report.")
    if open_browser:
        webbrowser.open(f"{FEEDBACK_URL}/issues/new/choose")


@app.command("report")
def tester_report(
    path: PathArgument = Path("."),
    open_browser: Annotated[
        bool,
        typer.Option("--open", help="Open the tester-report form with this report filled in."),
    ] = False,
) -> None:
    """A tester report of how BitRoot went in this project (counts only; nothing is sent).

    Shows version, repository size and languages, days used, briefings and their
    speed, connected agents, rules by source, agent suggestions, ratings, doctor's
    result and hook errors. No paths, names, prompts, code or rule text. `--open`
    opens the public form with it filled in; you read it and choose whether to submit.
    """
    from bitroot.interfaces.cli import report as tester

    with open_core(False) as core:
        result = tester.build(core, path, core.settings)
    typer.echo("BitRoot tester report (counts only: no paths, names, prompts, code or rules)\n")
    typer.echo(tester.render(result))
    url = tester.issue_url(result)
    typer.echo(
        "\nNothing has been sent. To share it, with your notes and screenshots:\n"
        f"  {url if open_browser else 'bitroot report --open'}"
    )
    if open_browser:
        webbrowser.open(url)


@app.command("serve")
def serve(
    host: Annotated[
        str, typer.Option(help="Loopback address to listen on (no other address is allowed).")
    ] = "127.0.0.1",
    port: Annotated[int, typer.Option(min=1, max=65535)] = 8765,
    show_token: Annotated[
        bool, typer.Option("--show-token", help="Print the API token and exit.")
    ] = False,
    open_browser: Annotated[
        bool, typer.Option("--open", help="Open the BitRoot UI in your browser.")
    ] = False,
    watch: Annotated[
        bool,
        typer.Option("--watch", help="Keep every project's index current as files change."),
    ] = False,
    interval: Annotated[
        float, typer.Option(min=0.5, help="Seconds between checks when watching.")
    ] = 2.0,
) -> None:
    """Serve the local HTTP API (v1) for apps and scripts on this machine.

    Every request except /v1/health needs `Authorization: Bearer <token>`; the token
    is kept in $BITROOT_HOME/api-token (created on first run, readable only by you).
    """
    try:
        import uvicorn

        from bitroot.interfaces.api.app import build_app
        from bitroot.interfaces.api.security import is_loopback, load_or_create_token, token_path
    except ImportError:
        typer.secho(
            "The API needs the optional `api` dependencies: "
            "uv sync --extra api (or pip install 'bitroot[api]').",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1) from None
    from bitroot.config import Settings

    if not is_loopback(host):
        typer.secho(
            f"Refusing to listen on {host}: the API is for this machine only.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=2)
    settings = Settings.from_env()
    try:
        token = load_or_create_token(settings.home)
    except BitrootError as exc:
        typer.secho(f"Error: {exc.message}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    if show_token:
        typer.echo(token)
        return
    shown = f"[{host}]" if ":" in host else host
    ui = f"http://{shown}:{port}/#token={token}"
    typer.echo(f"BitRoot API on http://{shown}:{port}/v1  (token: {token_path(settings.home)})")
    typer.echo(f"BitRoot UI: {ui}")
    if watch:
        typer.echo(f"Watching every registered project (checks every {interval:g} s).")
    if open_browser:
        import threading
        import webbrowser

        threading.Timer(0.8, webbrowser.open, args=(ui,)).start()
    uvicorn.run(
        build_app(settings, token, watch=watch, interval=interval),
        host=host,
        port=port,
        log_level="warning",
        server_header=False,
        proxy_headers=False,
    )


@app.command("projects")
def list_projects(as_json: JsonOption = False) -> None:
    """List all registered projects."""
    with open_core(as_json) as core:
        projects = core.projects.list_projects()

        def render() -> None:
            if not projects:
                typer.echo("No projects registered. Run `bitroot init` in a repository.")
            for p in projects:
                typer.echo(f"{p.name}\t{p.root_path}")

        emit(as_json, {"projects": projects}, render)


@app.command("doctor")
def doctor(
    path: PathArgument = Path("."),
    repair: Annotated[
        bool,
        typer.Option("--repair", help="Re-index and rebuild derived data. Never touches memories."),
    ] = False,
    as_json: JsonOption = False,
) -> None:
    """Check the index of the project containing PATH for consistency.

    Verifies the database's integrity, recovers index runs interrupted by a crash, and
    checks that code structure, search words, search documents and relationships
    match the indexed files. Exits 1 if a problem remains.
    """
    from bitroot.services.doctor import Health

    with open_core(as_json) as core:
        report = core.doctor.check(path, repair=repair)
        waiting = core.memory_review.pending_count(report.project)
        colour = {
            Health.OK: typer.colors.GREEN,
            Health.WARNING: typer.colors.YELLOW,
            Health.PROBLEM: typer.colors.RED,
        }

        def render() -> None:
            typer.echo(f"{report.project.name}  {report.project.root_path}")
            for action in report.repaired:
                typer.echo(f"  repaired  {action}")
            for f in report.findings:
                typer.secho(f"  {f.health.value:<8}  {f.check}: {f.detail}", fg=colour[f.health])
            if waiting:
                from bitroot.interfaces.cli.memory import waiting_line

                typer.secho(f"  note      {waiting_line(waiting)}", fg=typer.colors.YELLOW)
            hints = sorted({f.repair for f in report.findings if f.repair})
            if hints and not repair:
                typer.echo(f"Run `bitroot doctor --repair` to {', '.join(hints)}.")

        emit(
            as_json,
            {
                "project": report.project,
                "health": report.health,
                "findings": report.findings,
                "repaired": report.repaired,
            },
            render,
        )
    if report.health is Health.PROBLEM:
        raise typer.Exit(code=1)


@app.command("acceptance")
def acceptance(
    paths: Annotated[list[Path], typer.Argument(help="Repositories to test (only read).")],
    home: Annotated[
        Path | None,
        typer.Option(help="Keep the test's data here (default: a temporary folder)."),
    ] = None,
    as_json: JsonOption = False,
) -> None:
    """Run the blueprint's acceptance test against real repositories.

    Registers, indexes, checks the index against git and the bytes on disk, checks
    relationships against the source text, records and retrieves a memory across a
    restart, measures retrieval against the repository's own commit history, and checks
    that an edit flags anchored knowledge. Uses its own data folder, never your
    BitRoot data, and never writes into the repositories.
    """
    import dataclasses
    import json
    import tempfile

    from bitroot.acceptance import render_text as render_report
    from bitroot.acceptance import run_acceptance
    from bitroot.domain.serialization import to_jsonable

    reports = []
    for path in paths:
        if home is not None:
            target = home / path.resolve().name
            reports.append(run_acceptance(path, target))
        else:
            with tempfile.TemporaryDirectory(prefix="bitroot-acceptance-") as tmp:
                reports.append(run_acceptance(path, Path(tmp)))
        if not as_json:
            for line in render_report(reports[-1]):
                typer.echo(line)
    if as_json:
        data = [{**dataclasses.asdict(r), "passed": r.passed} for r in reports]
        typer.echo(json.dumps(to_jsonable(data), indent=2))
    if not all(r.passed for r in reports):
        raise typer.Exit(code=1)


def _one_line_summaries(group: typer.Typer) -> None:
    """Give each command a one-line summary in the help list: the first sentence of its
    docstring, with the docstring's own line breaks removed."""
    for info in group.registered_commands:
        doc = (info.help or (info.callback.__doc__ if info.callback else "") or "").strip()
        if doc and not info.short_help:
            first = " ".join(doc.split("\n\n")[0].split())
            info.short_help = first.split(". ")[0].rstrip(".") + "."
    for sub in group.registered_groups:
        if sub.typer_instance is not None:
            _one_line_summaries(sub.typer_instance)


_one_line_summaries(app)


def main() -> None:
    try:
        app()
    except (KeyboardInterrupt, SystemExit):
        raise
    except Exception as exc:  # an unexpected bug: a short message, not a traceback
        if os.environ.get("BITROOT_DEBUG"):
            raise
        typer.echo(
            f"Error: BitRoot hit an unexpected problem ({type(exc).__name__}: {exc}).\n"
            "This is a bug. Run `bitroot feedback` to report it; "
            "set BITROOT_DEBUG=1 to see the full traceback.",
            err=True,
        )
        raise SystemExit(1) from None
