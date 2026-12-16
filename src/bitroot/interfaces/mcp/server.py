"""BitRoot's MCP server: the Core's knowledge, as tools for AI coding agents.

Read-only by default. Write tools (suggesting memories, refreshing the index) are
registered only when the server is started with ``allow_writes=True``. An agent's
memory is a suggestion until a person approves it, unless the project's policy
records that kind directly (ADR 0034); either way it carries agent provenance and
stays "asserted" until a person verifies it.

Every Core call runs on one dedicated worker thread (``bitroot.interfaces.worker``),
which owns the SQLite connection.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import re
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal, TypeVar

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from bitroot import __version__
from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.errors import BitrootError, InvalidInputError
from bitroot.domain.history import Interface, Rating
from bitroot.domain.memory import (
    Memory,
    MemoryKind,
    Provenance,
    SourceType,
    SuggestionStatus,
    parse_evidence,
    rule_body,
)
from bitroot.domain.search import ResultKind
from bitroot.domain.serialization import to_jsonable
from bitroot.interfaces.savings import enabled as saving_enabled
from bitroot.interfaces.savings import symbol_names, symbol_source
from bitroot.interfaces.worker import CoreWorker as SharedWorker
from bitroot.services.memory import AnchorSpec, NewMemory
from bitroot.services.search import render_markdown
from bitroot.storage.memory import MemoryFilter

T = TypeVar("T")

INSTRUCTIONS = """\
BitRoot is a local index of this repository: symbols, how code connects, engineering
memories anchored to code, git history and change impact.
- Starting a task: unless a "BitRoot briefing" already came with the request, call
  retrieve_context with the task in plain words first. It returns the relevant code (as
  pointers), tests, dependents and the team rules that apply; follow those rules.
- After editing: analyze_change_impact lists dependents, tests and memories to re-check.
Links are "resolved" (followed from code) or "inferred" (heuristic, may be wrong); impact
lists places to check, not predicted failures; memories marked needs_review may be out
of date. Results that name files end with the team rules anchored to them: follow them.
Symbols are written PATH::Qualified.name, e.g. src/billing.py::Payments.charge.
"""

# The capture prompt (ADR 0060), only when the suggestion tool is offered.
CAPTURE = """\
If you find a non-obvious cause, constraint or workflow, suggest it with
record_engineering_memory, citing the evidence; a person reviews it first.
"""

READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)
# Rating writes only to BitRoot's own context history, and repeating it is harmless.
RATE = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)

Project = Annotated[
    str | None,
    Field(
        description="Path to the project (or any path inside it). Default: the server's project."
    ),
]
Target = Annotated[
    str,
    Field(
        description="A file, or PATH::Qualified.name for a symbol; relative to the project root."
    ),
]


class CoreWorker(SharedWorker):
    """The shared Core worker, reporting Core errors as MCP tool errors and counting
    each tool call against this server's agent session (see ``HistoryService``)."""

    def __init__(self, settings: Settings | None = None, allow_writes: bool = False) -> None:
        super().__init__(settings)
        self.allow_writes = allow_writes
        self.session_id: str | None = None
        self._started = False
        self.client: tuple[str | None, str | None] = (None, None)
        self.shown_rules: set[str] = set()  # memory ids already given to this agent
        self.refresh_root: Path | None = None  # the project refreshed before tool calls
        self._refreshed_at = float("-inf")

    async def call(self, fn: Callable[[Core], T]) -> T:
        def tracked(core: Core) -> T:
            # Session bookkeeping must never hold up or fail a tool call (Core.bookkeeping).
            name, version = self.client
            if not self._started:
                session = core.bookkeeping(
                    lambda: core.history.start_session(
                        Interface.MCP, name, version, writes_allowed=self.allow_writes
                    )
                )
                self._started = session is not None or not core.settings.record_history
                self.session_id = session.id if session else None
            if self.session_id is not None:
                core.bookkeeping(lambda: core.history.touch_session(self.session_id, name, version))
            now = time.monotonic()
            if self.refresh_root is not None and now - self._refreshed_at >= REFRESH_EVERY_S:
                core.refresh_before_reading(self.refresh_root)
                self._refreshed_at = time.monotonic()
            return fn(core)

        try:
            return await super().call(tracked)
        except BitrootError as exc:
            raise ToolError(f"{exc.code}: {exc.message}") from exc

    def end_session(self) -> None:
        if self.session_id is not None:
            self.call_sync(
                lambda core: core.bookkeeping(lambda: core.history.end_session(self.session_id))
            )


# Internal bookkeeping an agent cannot use; leaving it out saves context.
_OMIT = frozenset({"content_hash", "project_id", "scanner_version"})


def _compact(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _compact(v) for k, v in value.items() if v is not None and k not in _OMIT}
    if isinstance(value, list):
        return [_compact(v) for v in value]
    return value


def _json(value: Any) -> str:
    """Compact JSON for agents: no nulls, no internal hashes or ids of the project."""
    return json.dumps(_compact(to_jsonable(value)), ensure_ascii=False, separators=(",", ":"))


_LINE_SUFFIX = re.compile(r":\d+(-\d+)?$")
RULES_PER_RESULT = 5
REFRESH_EVERY_S = 2.0  # at most one index refresh per this many seconds of tool calls


def _mentioned_paths(value: Any, root: Path) -> set[str]:
    """Project-relative paths named anywhere in a result (``path``, ``file``,
    ``PATH::symbol``, ``path:line``, absolute paths under the root)."""
    prefix = str(root).rstrip("/") + "/"
    found: set[str] = set()

    def walk(item: Any) -> None:
        if isinstance(item, dict):
            for v in item.values():
                walk(v)
        elif isinstance(item, list):
            for v in item:
                walk(v)
        elif isinstance(item, str) and 0 < len(item) < 400 and "\n" not in item:
            text = _LINE_SUFFIX.sub("", item.split("::", 1)[0])
            if text.startswith(prefix):
                text = text[len(prefix) :]
            if "/" in text or "." in text:
                found.add(text)

    walk(to_jsonable(value))
    return found


def _rules_note(memories: list[Memory], shown: set[str]) -> str:
    """Rules anchored to the files in a result, each given to an agent once (ADR 0030):
    a rule the agent never sees cannot be followed (ADR 0027)."""
    fresh = [m for m in memories if m.id not in shown]
    if not fresh:
        return ""
    given = fresh[:RULES_PER_RESULT]
    shown.update(m.id for m in given)
    lines = ["", "", "Team rules for these files (BitRoot memory):"]
    for m in given:
        stale = (
            " [may be out of date: its code changed]"
            if m.freshness and m.freshness.needs_review
            else ""
        )
        body = rule_body(m)
        lines.append(f"- {m.kind.value}: {m.title}{stale}" + (f" — {body}" if body else ""))
    if len(fresh) > len(given):
        lines.append(f"- and {len(fresh) - len(given)} more: retrieve_memory with path=<file>")
    return "\n".join(lines)


def _parse_target(value: str) -> tuple[str, str | None]:
    path, sep, symbol = value.partition("::")
    if not path or (sep and not symbol):
        raise ToolError(f"invalid_input: expected PATH or PATH::Qualified.name, got '{value}'")
    return path, (symbol or None)


def _client_info(ctx: Context[Any, Any] | None) -> tuple[str | None, str | None]:
    """The connecting client's self-reported name and version (optional in MCP)."""
    try:
        params = ctx.session.client_params if ctx is not None else None
        info = params.client_info if params is not None else None
        name, version = (info.name, info.version) if info is not None else (None, None)
    except (AttributeError, ValueError, LookupError):
        return None, None

    def clean(value: object) -> str | None:
        return value.strip()[:200] or None if isinstance(value, str) else None

    return clean(name), clean(version)


def _client_name(ctx: Context[Any, Any] | None) -> str | None:
    return _client_info(ctx)[0]


class _Server(MCPServer[Any]):
    """Takes the agent's name from the handshake on the first tool call, whichever
    tool it is, so the session and its queries are labelled with the agent."""

    def __init__(self, worker: CoreWorker, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._worker = worker

    async def call_tool(
        self, name: str, arguments: dict[str, Any], context: Context[Any, Any] | None = None
    ) -> Any:
        if self._worker.client == (None, None):
            self._worker.client = _client_info(context)
        _reject_unknown_arguments(self._tool_manager.get_tool(name), arguments)
        return await super().call_tool(name, arguments, context)


def _reject_unknown_arguments(tool: Any, arguments: dict[str, Any]) -> None:
    """An argument the tool does not take is an error, not silently dropped: a
    misnamed one (``symbol=`` for ``spec=``) otherwise runs a different query and its
    empty result reads as "nothing found" (QA2-5). Checked against the full signature,
    so the hidden ``project`` argument is still accepted."""
    if tool is None or not arguments:
        return
    accepted = {n for n in inspect.signature(tool.fn).parameters if n != tool.context_kwarg}
    unknown = sorted(set(arguments) - accepted)
    if unknown:
        visible = sorted(tool.parameters.get("properties", {})) or sorted(accepted)
        raise ToolError(
            f"invalid_input: {tool.name} does not take {', '.join(unknown)}; "
            f"its arguments are: {', '.join(visible) or 'none'}"
        )


# Agents briefed by a hook already get what retrieve_context would return with every
# prompt, and in the evaluation Claude Code called BitRoot's tools 3 times in 144 runs
# (ADR 0050). Their servers offer only these, saving about 900 tokens of tool
# definitions on every turn (ADR 0057).
CORE_TOOLS = frozenset(
    {"retrieve_context", "retrieve_memory", "search_code", "get_relationships",
     "analyze_change_impact", "list_projects"}
)  # fmt: skip


def build_server(
    project: Path | None = None,
    allow_writes: bool = False,
    settings: Settings | None = None,
    all_projects: bool = False,
    core_tools: bool = False,
    suggest: bool = True,
) -> MCPServer[Any]:
    """An MCP server over the BitRoot Core. ``project`` is the default project for
    tools called without one (normally the directory the agent works in).

    Tool definitions are sent to the model on every turn, so they are kept small
    (ADR 0026): the ``project`` parameter and ``list_projects`` are offered only with
    ``all_projects``, and generated schema noise is removed (see ``_slim_schemas``)."""
    default = (project or Path.cwd()).expanduser().resolve()
    worker = CoreWorker(settings, allow_writes)
    worker.refresh_root = default  # tools naming another project read its index as it is

    @asynccontextmanager
    async def lifespan(_: MCPServer[Any]) -> AsyncIterator[None]:
        try:
            yield None
        finally:
            await asyncio.to_thread(worker.end_session)
            await asyncio.to_thread(worker.close)

    server: MCPServer[Any] = _Server(
        worker,
        name="bitroot",
        title="BitRoot",
        version=__version__,
        instructions=INSTRUCTIONS + (CAPTURE if suggest or allow_writes else ""),
        lifespan=lifespan,
    )

    def base(project_arg: str | None) -> Path:
        return Path(project_arg).expanduser().resolve() if project_arg else default

    def resolve(core: Core, project_arg: str | None, path: str) -> Path:
        candidate = Path(path).expanduser()
        if candidate.is_absolute():
            return candidate
        return core.projects.find_project(base(project_arg)).root_path / candidate

    def with_rules(
        core: Core, project_arg: str | None, value: Any, near: Path | None = None
    ) -> str:
        """The result as JSON, followed by rules anchored to the files it names. Rules
        are extra: if no project can be found for them, the result is returned alone."""
        try:
            root = core.projects.find_project(near or base(project_arg)).root_path
        except BitrootError:
            return _json(value)
        rules = core.memory.anchored_to_paths(root, _mentioned_paths(value, root))
        return _json(value) + _rules_note(rules, worker.shown_rules)

    def tool(annotations: ToolAnnotations) -> Callable[[Callable[..., Any]], Any]:
        def register(fn: Callable[..., Any]) -> Any:
            # Python 3.12 keeps docstring indentation (3.13 strips it): agents would
            # read the same descriptions with hundreds of extra spaces.
            return server.tool(
                description=inspect.cleandoc(fn.__doc__ or ""),
                annotations=annotations,
                structured_output=False,
            )(fn)

        return register

    # -- orientation -------------------------------------------------------------------

    if all_projects:

        @tool(READ)
        async def list_projects() -> str:
            """Projects registered with BitRoot on this machine."""
            return _json(await worker.call(lambda core: core.projects.list_projects()))

    @tool(READ)
    async def get_project_structure(
        project: Project = None,
        depth: Annotated[int, Field(ge=1, le=6, description="Directory levels.")] = 2,
    ) -> str:
        """Index status and counts, and the project's directories with file counts."""

        def run(core: Core) -> dict[str, Any]:
            root = base(project)
            return {
                "status": core.index.get_status(root),
                "directories": [
                    {"path": d, "files": n} for d, n in core.index.directories(root, depth)
                ],
            }

        return _json(await worker.call(run))

    @tool(READ)
    async def get_architecture(
        project: Project = None,
        top: Annotated[int, Field(ge=1, le=50)] = 10,
    ) -> str:
        """Most depended-on files, files with most dependencies, external packages,
        import cycles, and relationship counts."""
        return _json(await worker.call(lambda core: core.relationships.stats(base(project), top)))

    @tool(READ)
    async def get_file_outline(
        path: Annotated[str, Field(description="File path, relative to the project root.")],
        project: Project = None,
    ) -> str:
        """Symbols (with line ranges and signatures) and imports of one indexed file."""

        def run(core: Core) -> str:
            target = resolve(core, project, path)
            return with_rules(core, project, core.structure.outline(target), target)

        return await worker.call(run)

    @tool(READ)
    async def read_symbol(
        path: Annotated[str, Field(description="File path, relative to the project root.")],
        name: Annotated[str, Field(description="Function, method or class: name or Cls.method.")],
        project: Project = None,
    ) -> str:
        """Source of one function, method or class, numbered, as the file is now: read
        what you need instead of the whole file."""

        def run(core: Core) -> str:
            target = resolve(core, project, path)
            found = symbol_source(target, name)
            if not found:
                names = symbol_names(target)[:40]
                return _json({"error": f"no symbol {name!r} in {path}", "symbols": names})
            return with_rules(core, project, found, target)

        return await worker.call(run)

    @tool(READ)
    async def get_file_history(
        path: Annotated[str, Field(description="File path, relative to the project root.")],
        limit: Annotated[int, Field(ge=1, le=50)] = 10,
        together: Annotated[int, Field(ge=0, le=50)] = 10,
        project: Project = None,
    ) -> str:
        """Recent commits that touched a file, and the files most often changed with it
        (a pattern in history, not a dependency)."""

        def run(core: Core) -> str:
            target = resolve(core, project, path)
            history = core.git_history.file_history(target, limit, together)
            return with_rules(core, project, history, target)

        return await worker.call(run)

    @tool(READ)
    async def list_http_routes(
        match: Annotated[
            str | None,
            Field(description="Keep routes whose path, handler or file contains this text."),
        ] = None,
        method: Annotated[str | None, Field(description="HTTP method, e.g. GET.")] = None,
        project: Project = None,
    ) -> str:
        """HTTP endpoints declared in the code: method, path as written, handler, location.
        Found by framework convention; prefixes mounted elsewhere are not applied."""
        return await worker.call(
            lambda core: with_rules(
                core, project, core.structure.routes(base(project), method, match)
            )
        )

    # -- retrieval ----------------------------------------------------------------------

    @tool(READ)
    async def search_code(
        query: Annotated[str, Field(description="Words, identifiers or a question.")],
        kinds: Annotated[
            list[Literal["symbol", "file", "memory"]] | None,
            Field(description="Result kinds to include. Default: all."),
        ] = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 10,
        project: Project = None,
    ) -> str:
        """Ranked search over symbols, files and memories, with why each scored."""
        selected = [ResultKind(k) for k in kinds] if kinds else list(ResultKind)
        return await worker.call(
            lambda core: with_rules(
                core, project, core.search.search(base(project), query, selected, limit)
            )
        )

    @tool(READ)
    async def retrieve_context(
        task: Annotated[str, Field(description="What you are about to do, in plain words.")],
        max_code: Annotated[int, Field(ge=1, le=30)] = 8,
        max_memories: Annotated[int, Field(ge=0, le=30)] = 8,
        max_related: Annotated[int, Field(ge=0, le=30)] = 6,
        project: Project = None,
    ) -> str:
        """Briefing for a task: relevant code (path, lines, signature), tests,
        dependents, files and applicable memories, with staleness warnings. Markdown."""

        def run(core: Core) -> str:
            package = core.brief(
                base(project),
                task,
                Interface.MCP,
                worker.session_id,
                max_code=max_code,
                max_memories=max_memories,
                max_related=max_related,
            )
            # Rules in the briefing count as given: later results do not repeat them.
            worker.shown_rules.update(item.memory.id for item in package.memories)
            return render_markdown(package)

        return await worker.call(run)

    @tool(READ)
    async def retrieve_memory(
        query: Annotated[str | None, Field(description="Search memories by text.")] = None,
        path: Annotated[
            str | None, Field(description="Only memories anchored to this file or directory.")
        ] = None,
        kinds: Annotated[list[MemoryKind] | None, Field(description="Memory kinds.")] = None,
        needs_review_only: bool = False,
        limit: Annotated[int, Field(ge=1, le=100)] = 20,
        project: Project = None,
    ) -> str:
        """Engineering memories (decisions, constraints, conventions, bugs…) with
        provenance and freshness; ranked when ``query`` is given."""

        def run(core: Core) -> Any:
            root = base(project)
            if query:
                found = core.search.search(root, query, [ResultKind.MEMORY], limit=100)
                memories = [h.memory for h in found.hits if h.memory is not None]
                if kinds:
                    memories = [m for m in memories if m.kind in kinds]
                if path:
                    prefix = core.projects.find_project(root).root_path
                    anchor = resolve(core, project, path).relative_to(prefix).as_posix()
                    memories = [
                        m
                        for m in memories
                        if any(
                            a.path == anchor or a.path.startswith(anchor + "/") for a in m.anchors
                        )
                    ]
                if needs_review_only:
                    memories = [m for m in memories if m.freshness and m.freshness.needs_review]
                return memories[:limit]
            listed = core.memory.list_memories(
                root,
                MemoryFilter(kinds=kinds or ()),
                needs_review_only=needs_review_only,
                anchored_to=resolve(core, project, path) if path else None,
            )
            return listed[:limit]

        return _json(await worker.call(run))

    @tool(READ)
    async def get_relationships(
        target: Target,
        direction: Annotated[
            Literal["dependents", "dependencies", "tests"],
            Field(description="dependents use it, dependencies it uses, tests reaching it."),
        ] = "dependents",
        depth: Annotated[int, Field(ge=1, le=5)] = 1,
        resolved_only: Annotated[bool, Field(description="Ignore inferred links.")] = False,
        limit: Annotated[int, Field(ge=1, le=200)] = 30,
        project: Project = None,
    ) -> str:
        """Code connected to a file or symbol, with the chain of links and their
        certainty."""
        path, symbol = _parse_target(target)

        def run(core: Core) -> Any:
            query = {
                "dependents": core.relationships.dependents,
                "dependencies": core.relationships.dependencies,
                "tests": core.relationships.tests_for,
            }[direction]
            absolute = resolve(core, project, path)
            found = query(
                absolute,
                absolute,
                symbol,
                depth=depth,
                include_inferred=not resolved_only,
                limit=limit,
            )
            return with_rules(core, project, found, absolute)

        return await worker.call(run)

    @tool(READ)
    async def analyze_change_impact(
        spec: Annotated[
            str | None,
            Field(description="REV, A..B or A...B. Default: working tree vs HEAD."),
        ] = None,
        staged: Annotated[bool, Field(description="Analyse staged changes instead.")] = False,
        depth: Annotated[int, Field(ge=1, le=4)] = 2,
        resolved_only: bool = False,
        limit: Annotated[int, Field(ge=1, le=200)] = 20,
        project: Project = None,
    ) -> str:
        """Changed symbols of a git change, and code, tests and memories it may affect:
        candidates to check, not predicted failures."""
        report = await worker.call(
            lambda core: core.changes.analyse(
                base(project),
                spec,
                staged=staged,
                depth=depth,
                include_inferred=not resolved_only,
                limit=limit,
            )
        )
        if report.files:
            return _json(report)
        # An empty impact must not read as "nothing depends on it" (QA2-5 follow-up).
        what = spec or ("staged changes" if staged else "the working tree against HEAD")
        data = to_jsonable(report)
        data["note"] = (
            f"No changed files in {what}, so nothing was analysed. This says nothing about "
            "what depends on the code: pass spec (a commit or range) or staged=true, or use "
            "get_relationships for one file or symbol."
        )
        return _json(data)

    @tool(RATE)
    async def rate_context(
        context_id: Annotated[str, Field(description="The context id a briefing ended with.")],
        rating: Annotated[
            Literal["useful", "partly", "not_useful"],
            Field(description="Did the briefing have what the task needed?"),
        ],
        note: Annotated[
            str | None,
            Field(description="What was missing or irrelevant, briefly.", max_length=2000),
        ] = None,
        project: Project = None,
        ctx: Context[Any, Any] | None = None,
    ) -> str:
        """After a task, say whether its retrieve_context briefing helped. Stored in
        BitRoot's own history only."""
        by = _client_name(ctx) or "agent"
        result = await worker.call(
            lambda core: core.history.rate(base(project), context_id, Rating(rating), by, note)
        )
        return _json({"context_id": result.id, "rating": result.rating, "rated_by": by})

    # -- suggestions (on unless ``suggest=False``, ADR 0059) ---------------------------
    # A suggestion is not a memory: a person approves it first (ADR 0034), unless the
    # project's policy, which only people change, records that kind at once.

    if suggest or allow_writes:

        @tool(WRITE)
        async def record_engineering_memory(
            title: Annotated[str, Field(min_length=3, max_length=200)],
            body: Annotated[str, Field(min_length=1, max_length=20_000)],
            kind: MemoryKind,
            anchors: Annotated[
                list[str],
                Field(description="Code it is about: PATH or PATH::Qualified.name (indexed)."),
            ] = [],  # noqa: B006 - pydantic copies defaults
            tags: list[str] = [],  # noqa: B006
            author: Annotated[
                str | None,
                Field(description="Agent name for provenance. Default: the client's name."),
            ] = None,
            source_ref: Annotated[str | None, Field(description="Free-text origin.")] = None,
            supersedes: Annotated[
                str | None, Field(description="Id of an active memory this one replaces.")
            ] = None,
            evidence: Annotated[
                list[str],
                Field(
                    description="Why it holds: KIND:REF, KIND in commit|file|test|adr|"
                    "session|issue|url"
                ),
            ] = [],  # noqa: B006
            project: Project = None,
            ctx: Context[Any, Any] | None = None,
        ) -> str:
            """Suggest a decision, constraint, convention, bug, fix, instruction or note,
            anchored to the code it describes. By default a person approves it before it
            becomes a team memory (outcome "suggested"); some projects record some kinds at
            once (outcome "recorded"). It stays "asserted" until a person verifies it.
            Suggest only what evidence shows."""
            name = (author or "").strip() or _client_name(ctx)
            if not name:
                raise ToolError(
                    "invalid_input: no author — pass `author` (your agent name); "
                    "the client did not identify itself"
                )

            def run(core: Core) -> Any:
                specs = []
                for anchor in anchors:
                    path, symbol = _parse_target(anchor)
                    specs.append(AnchorSpec(resolve(core, project, path), symbol))
                new = NewMemory(
                    kind=kind,
                    title=title,
                    body=body,
                    provenance=Provenance(SourceType.AGENT, name, source_ref),
                    tags=tags,
                    anchors=specs,
                    evidence=[parse_evidence(e) for e in evidence],
                )
                done = core.memory_review.submit(base(project), new, supersedes=supersedes)
                result: dict[str, Any] = {"outcome": done.outcome}
                if done.memory is not None:
                    result["memory"] = done.memory
                if done.suggestion is not None:
                    result["suggestion"] = done.suggestion
                    if done.suggestion.status is SuggestionStatus.PENDING:
                        result["note"] = (
                            "Not a team memory yet: a person reviews it "
                            f"(bitroot memory approve {done.suggestion.id[:8]}). "
                            "Do not treat it as an established rule."
                        )
                return result

            return _json(await worker.call(run))

    if not allow_writes:
        return _finish(server, all_projects, core_tools)

    # -- index writes (opt-in) ------------------------------------------------------------

    @tool(WRITE)
    async def refresh_index(project: Project = None) -> str:
        """Re-scan the project and re-parse changed files so answers match the code on
        disk. Writes only to BitRoot's own database, never to the repository."""

        def run(core: Core) -> Any:
            root = base(project)
            if not root.exists():
                raise InvalidInputError(f"{root} does not exist")
            return core.index.index_project(root)

        return _json(await worker.call(run))

    return _finish(server, all_projects, core_tools)


def _finish(server: MCPServer[Any], all_projects: bool, core_tools: bool) -> MCPServer[Any]:
    """Slim the schemas and, with ``core_tools``, drop the read tools outside
    ``CORE_TOOLS`` (opt-in write tools stay)."""
    if core_tools:
        for name in [t.name for t in server._tool_manager.list_tools()]:
            if name not in CORE_TOOLS and name in READ_TOOL_NAMES and name != "read_symbol":
                server.remove_tool(name)
    if not saving_enabled():  # opt-in until measured (ADR 0080)
        server.remove_tool("read_symbol")
    _slim_schemas(server, keep_project=all_projects)
    return server


READ_TOOL_NAMES = frozenset(
    {"list_projects", "get_project_structure", "get_architecture", "get_file_outline",
     "get_file_history", "list_http_routes", "search_code", "retrieve_context",
     "retrieve_memory", "get_relationships", "analyze_change_impact", "rate_context",
     "read_symbol"}
)  # fmt: skip


def _slim(schema: Any) -> Any:
    """Drop JSON-schema noise pydantic generates: ``title`` on every property and
    ``anyOf [X, null]`` + ``default: null`` for optional values (omitting an argument
    already means "not given")."""
    if isinstance(schema, list):
        return [_slim(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    out = {k: _slim(v) for k, v in schema.items() if k != "title"}
    options = out.get("anyOf")
    if isinstance(options, list) and {"type": "null"} in options:
        rest = [o for o in options if o != {"type": "null"}]
        if len(rest) == 1:
            del out["anyOf"]
            out = {**rest[0], **out}
            if out.get("default", ...) is None:
                del out["default"]
    return out


def _slim_schemas(server: MCPServer[Any], keep_project: bool) -> None:
    """Shrink the tool schemas the server advertises. Arguments are still validated
    against the full signatures, so a hidden ``project`` argument keeps working."""
    for tool in server._tool_manager.list_tools():
        params = _slim(tool.parameters)
        if not keep_project:
            params.get("properties", {}).pop("project", None)
        tool.parameters = params


def run_stdio(
    project: Path | None = None,
    allow_writes: bool = False,
    all_projects: bool = False,
    core_tools: bool = False,
    suggest: bool = True,
) -> None:
    build_server(
        project, allow_writes, all_projects=all_projects, core_tools=core_tools, suggest=suggest
    ).run("stdio")
