"""BitRoot's local HTTP API, version 1.

A thin boundary over the Core's services, as the architecture asks: no intelligence
lives here. Responses use the same JSON shapes as the CLI's ``--json``. Errors are
``{"error": {"code": ..., "message": ...}}`` with the Core's stable codes.

Projects are addressed by id (``GET /v1/projects`` lists them); file paths in requests
are relative to the project root. See ``security`` for who may call it.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from bitroot import __version__
from bitroot.config import Settings
from bitroot.continuous import BackgroundIndexer
from bitroot.core import Core
from bitroot.domain.errors import BitrootError, InvalidInputError
from bitroot.domain.history import Interface, Rating
from bitroot.domain.memory import (
    Confidence,
    MemoryKind,
    MemoryStatus,
    Provenance,
    RecordingMode,
    SourceType,
    SuggestionStatus,
)
from bitroot.domain.models import Project
from bitroot.domain.search import ResultKind
from bitroot.domain.serialization import to_jsonable
from bitroot.interfaces.api.security import host_allowed, token_matches
from bitroot.interfaces.worker import CoreWorker
from bitroot.services.memory import AnchorSpec, NewMemory
from bitroot.services.search import render_markdown
from bitroot.storage.memory import MemoryFilter

T = TypeVar("T")

API_VERSION = "v1"
UI_DIR = Path(__file__).parent / "ui"
UI_FILES = {"app.js": "text/javascript", "app.css": "text/css", "logo.svg": "image/svg+xml"}

# The UI is same-origin static files: no inline code, nothing loaded from elsewhere.
UI_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
    "form-action 'none'"
)

STATUS_FOR_CODE = {
    "project_not_found": 404,
    "memory_not_found": 404,
    "file_not_indexed": 404,
    "query_not_found": 404,
    "invalid_input": 400,
    "invalid_path": 400,
    "invalid_state": 409,
    "project_conflict": 409,
    "git_error": 422,
    "schema_version_unsupported": 500,
    "storage_error": 500,
}


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


def _json(value: Any, status: int = 200) -> Response:
    body = json.dumps(to_jsonable(value), ensure_ascii=False)
    return Response(body, status_code=status, media_type="application/json")


def _parse_target(value: str) -> tuple[str, str | None]:
    path, sep, symbol = value.partition("::")
    if not path or (sep and not symbol):
        raise InvalidInputError(f"expected PATH or PATH::Qualified.name, got '{value}'")
    return path, (symbol or None)


# -- request bodies ----------------------------------------------------------------------


class ProjectIn(BaseModel):
    path: str = Field(description="Absolute path of the repository root to register.")
    name: str | None = Field(default=None, max_length=200)


class ContextIn(BaseModel):
    task: str = Field(min_length=1, max_length=2_000)
    max_code: int = Field(default=8, ge=1, le=30)
    max_files: int = Field(default=5, ge=0, le=30)
    max_memories: int = Field(default=8, ge=0, le=30)
    max_related: int = Field(default=6, ge=0, le=30)


class MemoryIn(BaseModel):
    kind: MemoryKind
    title: str = Field(min_length=3, max_length=200)
    body: str = Field(default="", max_length=20_000)
    source_type: SourceType = Field(description="human, agent or system.")
    author: str = Field(min_length=1, max_length=200)
    source_ref: str | None = Field(default=None, max_length=500)
    confidence: Confidence | None = None
    tags: list[str] = Field(default_factory=list, max_length=20)
    anchors: list[str] = Field(
        default_factory=list, max_length=50, description="PATH or PATH::Qualified.name"
    )
    supersedes: str | None = None


class RatingIn(BaseModel):
    rating: Rating = Field(description="useful, partly or not_useful.")
    by: str = Field(min_length=1, max_length=200, description="Who is rating: person or agent.")
    note: str | None = Field(default=None, max_length=2000)


class VerifyIn(BaseModel):
    actor: str = Field(min_length=1, max_length=200)
    by: SourceType = SourceType.HUMAN
    note: str | None = Field(default=None, max_length=2_000)


class ApproveIn(BaseModel):
    actor: str = Field(min_length=1, max_length=200, description="The person approving.")
    verify: bool = Field(default=False, description="Also verify it (the person vouches).")
    note: str | None = Field(default=None, max_length=2_000)


class PolicyIn(BaseModel):
    mode: RecordingMode
    actor: str = Field(min_length=1, max_length=200)
    kinds: list[MemoryKind] = Field(default_factory=list, max_length=7)


class RetractIn(BaseModel):
    actor: str = Field(min_length=1, max_length=200)
    reason: str = Field(min_length=1, max_length=2_000)


class ImportIn(BaseModel):
    dry_run: bool = True  # preview unless the caller asks to record


class ChangesIn(BaseModel):
    spec: str | None = Field(default=None, description="REV, A..B or A...B; default HEAD.")
    staged: bool = False
    depth: int = Field(default=2, ge=1, le=4)
    resolved_only: bool = False
    limit: int = Field(default=50, ge=1, le=200)


# -- application -------------------------------------------------------------------------


def build_app(
    settings: Settings, token: str, watch: bool = False, interval: float = 2.0
) -> FastAPI:
    """``watch`` keeps every registered project's index current in the background."""
    worker = CoreWorker(settings)
    indexer = BackgroundIndexer(lambda: Core.open(settings), watch=watch, interval=interval)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        indexer.start()
        try:
            yield
        finally:
            await asyncio.to_thread(indexer.stop)
            worker.close()

    app = FastAPI(
        title="BitRoot",
        version=__version__,
        summary="Local Engineering Intelligence Core API",
        lifespan=lifespan,
        docs_url=None,  # the interactive docs page loads scripts from a CDN
        redoc_url=None,
        openapi_url=f"/{API_VERSION}/openapi.json",
    )

    @app.middleware("http")
    async def check_host(request: Request, call_next: Callable[[Request], Any]) -> Any:
        if not host_allowed(request.headers.get("host")):
            return _error(421, "host_not_allowed", "Requests must be addressed to localhost")
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'")
        return response

    @app.exception_handler(BitrootError)
    async def core_error(_: Request, exc: BitrootError) -> JSONResponse:
        return _error(STATUS_FOR_CODE.get(exc.code, 400), exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def bad_request(_: Request, exc: RequestValidationError) -> JSONResponse:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'][1:]) or 'request'}: {e['msg']}"
            for e in exc.errors()
        )
        return _error(400, "invalid_input", problems)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {401: "unauthorized", 404: "not_found", 405: "method_not_allowed"}
        return _error(exc.status_code, code.get(exc.status_code, "http_error"), str(exc.detail))

    async def authorised(request: Request) -> None:
        if not token_matches(token, request.headers.get("authorization")):
            raise StarletteHTTPException(401, "Missing or wrong bearer token")

    async def run(fn: Callable[[Core], T]) -> T:
        return await worker.call(fn)

    @app.get(f"/{API_VERSION}/health", tags=["health"])
    async def health() -> dict[str, str]:
        """Liveness only; needs no token and reveals nothing about projects."""
        return {"status": "ok", "version": __version__, "api": API_VERSION}

    # -- browser UI (static, holds no data; it calls /v1 with the token) ---------------

    def ui_file(name: str, media_type: str) -> FileResponse:
        return FileResponse(
            UI_DIR / name, media_type=media_type, headers={"Content-Security-Policy": UI_CSP}
        )

    @app.get("/", include_in_schema=False)
    async def ui_index() -> FileResponse:
        return ui_file("index.html", "text/html; charset=utf-8")

    @app.get("/ui/{name}", include_in_schema=False)
    async def ui_asset(name: str) -> FileResponse:
        if name not in UI_FILES:
            raise StarletteHTTPException(404, "Not Found")
        return ui_file(name, UI_FILES[name])

    v1 = APIRouter(prefix=f"/{API_VERSION}", dependencies=[Depends(authorised)])

    def project(core: Core, project_id: str) -> Project:
        return core.projects.get_project(project_id)

    def under(core: Core, project_id: str, path: str) -> Path:
        root = project(core, project_id).root_path
        candidate = Path(path)
        if candidate.is_absolute():
            raise InvalidInputError("paths must be relative to the project root")
        resolved = (root / candidate).resolve()
        if resolved != root and root not in resolved.parents:
            raise InvalidInputError(f"{path} is outside the project")
        return resolved

    @v1.get("/about", tags=["health"])
    async def about() -> dict[str, Any]:
        """What the UI needs to show agent setup: version and how to launch BitRoot."""
        launched = Path(sys.argv[0])
        executable = (
            str(launched.resolve())
            if launched.name == "bitroot" and launched.exists()
            else shutil.which("bitroot")
        )
        return {
            "version": __version__,
            "api": API_VERSION,
            "executable": executable,
            "home": str(settings.home),
        }

    # -- projects & indexing ---------------------------------------------------------

    @v1.get("/projects", tags=["projects"])
    async def list_projects() -> Response:
        return _json(await run(lambda core: core.projects.list_projects()))

    @v1.post("/projects", tags=["projects"], status_code=201)
    async def create_project(body: ProjectIn) -> Response:
        if not Path(body.path).is_absolute():
            raise InvalidInputError("path must be absolute")
        result = await run(lambda core: core.projects.init_project(Path(body.path), body.name))
        return _json(result, 201 if result.created else 200)

    @v1.get("/projects/{project_id}", tags=["projects"])
    async def project_status(project_id: str) -> Response:
        return _json(
            await run(lambda core: core.index.get_status(project(core, project_id).root_path))
        )

    @v1.post("/projects/{project_id}/index", tags=["indexing"])
    async def index_project(
        project_id: str,
        wait: Annotated[
            bool, Query(description="Wait for the run and return it (default: return at once).")
        ] = False,
    ) -> Response:
        """Index in the background; reads keep working meanwhile. Poll ``/v1/activity``,
        or pass ``wait=true`` to get the finished run."""
        await run(lambda core: project(core, project_id))  # 404 for unknown ids
        queued = indexer.request(project_id)
        if not wait:
            return _json(queued, 202)
        done = await asyncio.to_thread(indexer.wait, project_id)
        if done.last_error:
            code, _, message = done.last_error.partition(": ")
            status = STATUS_FOR_CODE.get(code, 500)
            return _error(status, code if code in STATUS_FOR_CODE else "index_failed", message)
        return _json(done.last_run)

    @v1.get("/projects/{project_id}/doctor", tags=["indexing"])
    async def doctor(project_id: str) -> Response:
        """Consistency checks of the project's index (read-mostly: interrupted runs are
        marked as such). Repair is a CLI action: `bitroot doctor --repair`."""

        def go(core: Core) -> Any:
            report = core.doctor.check(project(core, project_id).root_path)
            return {"health": report.health, "findings": report.findings}

        return _json(await run(go))

    @v1.get("/projects/{project_id}/context-queries", tags=["context"])
    async def context_queries(
        project_id: str, limit: Annotated[int, Query(ge=1, le=500)] = 20
    ) -> Response:
        """Recent context packages: task, interface, timing, what they returned (as
        references) and their rating."""
        return _json(
            await run(lambda core: core.history.queries(project(core, project_id).root_path, limit))
        )

    @v1.post("/projects/{project_id}/context-queries/{query_id}/rating", tags=["context"])
    async def rate_context(project_id: str, query_id: str, body: RatingIn) -> Response:
        """Say whether a context package helped. Rating again replaces the rating."""
        return _json(
            await run(
                lambda core: core.history.rate(
                    project(core, project_id).root_path, query_id, body.rating, body.by, body.note
                )
            )
        )

    @v1.get("/projects/{project_id}/context-quality", tags=["context"])
    async def context_quality(project_id: str) -> Response:
        """How context packages have fared: counts, ratings, timing."""
        return _json(
            await run(lambda core: core.history.quality(project(core, project_id).root_path))
        )

    @v1.get("/sessions", tags=["context"])
    async def sessions(limit: Annotated[int, Query(ge=1, le=200)] = 20) -> Response:
        """Recent agent sessions (MCP connections), newest first."""
        return _json(await run(lambda core: core.history.sessions(limit)))

    @v1.get("/activity", tags=["indexing"])
    async def activity() -> Response:
        """What the background indexer is doing, per project."""
        return _json(
            {
                "watching": indexer.watching,
                "interval": indexer.interval,
                "projects": indexer.activity(),
            }
        )

    @v1.get("/projects/{project_id}/structure", tags=["codebase"])
    async def structure(project_id: str, depth: Annotated[int, Query(ge=1, le=6)] = 2) -> Response:
        def go(core: Core) -> Any:
            root = project(core, project_id).root_path
            return [{"path": d, "files": n} for d, n in core.index.directories(root, depth)]

        return _json(await run(go))

    @v1.get("/projects/{project_id}/architecture", tags=["relationships"])
    async def architecture(
        project_id: str, top: Annotated[int, Query(ge=1, le=50)] = 10
    ) -> Response:
        return _json(
            await run(
                lambda core: core.relationships.stats(project(core, project_id).root_path, top)
            )
        )

    # -- codebase --------------------------------------------------------------------

    @v1.get("/projects/{project_id}/files/outline", tags=["codebase"])
    async def outline(project_id: str, path: str) -> Response:
        return _json(await run(lambda core: core.structure.outline(under(core, project_id, path))))

    @v1.get("/projects/{project_id}/files/history", tags=["codebase"])
    async def file_history(
        project_id: str,
        path: str,
        limit: Annotated[int, Query(ge=1, le=100)] = 10,
        together: Annotated[int, Query(ge=0, le=100)] = 10,
    ) -> Response:
        """Recent commits that touched a file and the files usually changed with it."""
        return _json(
            await run(
                lambda core: core.git_history.file_history(
                    under(core, project_id, path), limit, together
                )
            )
        )

    @v1.get("/projects/{project_id}/routes", tags=["codebase"])
    async def routes(
        project_id: str,
        match: Annotated[str | None, Query(max_length=300)] = None,
        method: Annotated[str | None, Query(max_length=10)] = None,
    ) -> Response:
        """HTTP endpoints declared in the code, recognised by convention (ADR 0018)."""
        return _json(
            await run(
                lambda core: core.structure.routes(
                    project(core, project_id).root_path, method, match
                )
            )
        )

    @v1.get("/projects/{project_id}/code/search", tags=["codebase"])
    async def search(
        project_id: str,
        q: Annotated[str, Query(min_length=1, max_length=500)],
        kind: Annotated[list[ResultKind] | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=50)] = 10,
    ) -> Response:
        kinds = kind or list(ResultKind)
        return _json(
            await run(
                lambda core: core.search.search(
                    project(core, project_id).root_path, q, kinds, limit
                )
            )
        )

    @v1.post("/projects/{project_id}/context", tags=["context"])
    async def context(
        project_id: str,
        body: ContextIn,
        format: Annotated[Literal["json", "markdown"], Query()] = "json",
        record: Annotated[
            bool, Query(description="Log it in the context history (to rate it later).")
        ] = True,
    ) -> Response:
        package = await run(
            lambda core: core.brief(
                project(core, project_id).root_path,
                body.task,
                Interface.API,
                record=record,
                max_code=body.max_code,
                max_files=body.max_files,
                max_memories=body.max_memories,
                max_related=body.max_related,
            )
        )
        if format == "markdown":
            return PlainTextResponse(render_markdown(package), media_type="text/markdown")
        return _json(package)

    # -- relationships ---------------------------------------------------------------

    @v1.get("/projects/{project_id}/relationships", tags=["relationships"])
    async def relationships(
        project_id: str,
        target: Annotated[str, Query(description="PATH or PATH::Qualified.name")],
        direction: Literal["dependents", "dependencies", "tests"] = "dependents",
        depth: Annotated[int, Query(ge=1, le=5)] = 1,
        resolved_only: bool = False,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ) -> Response:
        path, symbol = _parse_target(target)

        def go(core: Core) -> Any:
            query = {
                "dependents": core.relationships.dependents,
                "dependencies": core.relationships.dependencies,
                "tests": core.relationships.tests_for,
            }[direction]
            root = project(core, project_id).root_path
            return query(
                root,
                under(core, project_id, path),
                symbol,
                depth=depth,
                include_inferred=not resolved_only,
                limit=limit,
            )

        return _json(await run(go))

    @v1.get("/projects/{project_id}/relationships/path", tags=["relationships"])
    async def relationship_path(
        project_id: str,
        source: Annotated[str, Query(alias="from")],
        target: Annotated[str, Query(alias="to")],
    ) -> Response:
        source_path, source_symbol = _parse_target(source)
        target_path, target_symbol = _parse_target(target)
        return _json(
            await run(
                lambda core: core.relationships.path_between(
                    project(core, project_id).root_path,
                    under(core, project_id, source_path),
                    under(core, project_id, target_path),
                    source_symbol,
                    target_symbol,
                )
            )
        )

    # -- memory ----------------------------------------------------------------------

    @v1.get("/projects/{project_id}/memory", tags=["memory"])
    async def list_memory(
        project_id: str,
        kind: Annotated[list[MemoryKind] | None, Query()] = None,
        status: Annotated[list[MemoryStatus] | None, Query()] = None,
        tag: Annotated[list[str] | None, Query()] = None,
        path: str | None = None,
        needs_review: bool = False,
        q: Annotated[str | None, Query(max_length=500)] = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
    ) -> Response:
        def go(core: Core) -> Any:
            root = project(core, project_id).root_path
            if q:
                found = core.search.search(root, q, [ResultKind.MEMORY], limit=limit)
                return [h.memory for h in found.hits if h.memory is not None]
            filters = MemoryFilter(
                statuses=status or (MemoryStatus.ACTIVE,), kinds=kind or (), tags=tag or ()
            )
            return core.memory.list_memories(
                root,
                filters,
                needs_review_only=needs_review,
                anchored_to=under(core, project_id, path) if path else None,
            )[:limit]

        return _json(await run(go))

    @v1.post("/projects/{project_id}/memory", tags=["memory"], status_code=201)
    async def add_memory(project_id: str, body: MemoryIn) -> Response:
        """A person's memory is recorded (201, the memory). An agent's goes through the
        project's policy (ADR 0034): 202 with ``{"outcome": "suggested", "suggestion"}``
        when a person must approve it, 201 with ``{"outcome": "recorded", "memory"}``
        when the policy records that kind directly. Confidence is never above what the
        source may claim."""

        def go(core: Core) -> Any:
            specs = []
            for anchor in body.anchors:
                path, symbol = _parse_target(anchor)
                specs.append(AnchorSpec(under(core, project_id, path), symbol))
            new = NewMemory(
                kind=body.kind,
                title=body.title,
                body=body.body,
                provenance=Provenance(body.source_type, body.author.strip(), body.source_ref),
                confidence=body.confidence,
                tags=body.tags,
                anchors=specs,
            )
            root = project(core, project_id).root_path
            if body.source_type is SourceType.HUMAN:
                return 201, core.memory.add(root, new, supersedes=body.supersedes)
            done = core.memory_review.submit(root, new, supersedes=body.supersedes)
            return (201 if done.outcome == "recorded" else 202), done

        status, result = await run(go)
        return _json(result, status)

    @v1.get("/projects/{project_id}/memory-overlaps", tags=["memory"])
    async def memory_overlaps(project_id: str) -> Response:
        """Active memories that may conflict or repeat each other. A prompt to compare
        them, not a finding that they disagree."""

        def go(core: Core) -> Any:
            return {"overlaps": core.memory.overlaps(project(core, project_id).root_path)}

        return _json(await run(go))

    @v1.post("/projects/{project_id}/memory-import", tags=["memory"])
    async def import_memory(project_id: str, body: ImportIn) -> Response:
        """Import AGENTS.md/CLAUDE.md-style instructions and ADRs from the repository
        (ADR 0021). Previews by default; send ``{"dry_run": false}`` to record."""
        return _json(
            await run(
                lambda core: core.memory_import.run(
                    project(core, project_id).root_path, dry_run=body.dry_run
                )
            )
        )

    @v1.get("/projects/{project_id}/memory/{memory_id}", tags=["memory"])
    async def get_memory(project_id: str, memory_id: str) -> Response:
        return _json(
            await run(lambda core: core.memory.get(project(core, project_id).root_path, memory_id))
        )

    @v1.post("/projects/{project_id}/memory/{memory_id}/verify", tags=["memory"])
    async def verify_memory(project_id: str, memory_id: str, body: VerifyIn) -> Response:
        return _json(
            await run(
                lambda core: core.memory.verify(
                    project(core, project_id).root_path, memory_id, body.actor, body.by, body.note
                )
            )
        )

    @v1.post("/projects/{project_id}/memory/{memory_id}/retract", tags=["memory"])
    async def retract_memory(project_id: str, memory_id: str, body: RetractIn) -> Response:
        return _json(
            await run(
                lambda core: core.memory.retract(
                    project(core, project_id).root_path, memory_id, body.actor, body.reason
                )
            )
        )

    @v1.get("/projects/{project_id}/memory-suggestions", tags=["memory"])
    async def list_suggestions(
        project_id: str,
        status: Annotated[list[SuggestionStatus] | None, Query()] = None,
    ) -> Response:
        """Memories agents suggested; pending ones by default, oldest first."""
        return _json(
            await run(
                lambda core: core.memory_review.list_suggestions(
                    project(core, project_id).root_path, status or (SuggestionStatus.PENDING,)
                )
            )
        )

    @v1.post("/projects/{project_id}/memory-suggestions/{suggestion_id}/approve", tags=["memory"])
    async def approve_suggestion(project_id: str, suggestion_id: str, body: ApproveIn) -> Response:
        """A person makes the suggestion a memory (agent provenance, `asserted`;
        ``verify`` also verifies it)."""
        return _json(
            await run(
                lambda core: core.memory_review.approve(
                    project(core, project_id).root_path,
                    suggestion_id,
                    body.actor,
                    body.verify,
                    body.note,
                )
            )
        )

    @v1.post("/projects/{project_id}/memory-suggestions/{suggestion_id}/reject", tags=["memory"])
    async def reject_suggestion(project_id: str, suggestion_id: str, body: RetractIn) -> Response:
        return _json(
            await run(
                lambda core: core.memory_review.reject(
                    project(core, project_id).root_path, suggestion_id, body.actor, body.reason
                )
            )
        )

    @v1.get("/projects/{project_id}/memory-policy", tags=["memory"])
    async def get_memory_policy(project_id: str) -> Response:
        """How agents' memories are handled: ``review`` (default) or ``record``, per kind."""
        return _json(
            await run(lambda core: core.memory_review.policy(project(core, project_id).root_path))
        )

    @v1.put("/projects/{project_id}/memory-policy", tags=["memory"])
    async def set_memory_policy(project_id: str, body: PolicyIn) -> Response:
        """Set the mode for ``kinds``, or the project's default when none are given."""
        return _json(
            await run(
                lambda core: core.memory_review.set_policy(
                    project(core, project_id).root_path, body.mode, body.actor, body.kinds
                )
            )
        )

    # -- changes ---------------------------------------------------------------------

    @v1.post("/projects/{project_id}/changes/analyze", tags=["changes"])
    async def analyze_changes(project_id: str, body: ChangesIn) -> Response:
        return _json(
            await run(
                lambda core: core.changes.analyse(
                    project(core, project_id).root_path,
                    body.spec,
                    staged=body.staged,
                    depth=body.depth,
                    include_inferred=not body.resolved_only,
                    limit=body.limit,
                )
            )
        )

    app.include_router(v1)
    return app
