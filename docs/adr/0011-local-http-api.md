# ADR 0011 — Local HTTP API (v1)

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

Build step 9 of the product architecture (v1) asks for a stable API that the desktop,
web and mobile apps will use. Section 5 lists the API groups (projects, indexing,
codebase, memory, relationships, context, changes, health) and example versioned
endpoints. It names FastAPI "when Core interfaces stabilize", and says the API is a
boundary, not the home of intelligence logic.

## Decision

**FastAPI, optional.** `bitroot serve` runs the API with uvicorn. FastAPI and uvicorn are
an optional extra (`api`), like the MCP SDK. The app is built by
`interfaces/api/app.py:build_app`. It calls the same services as the CLI and MCP server
and returns the same JSON shapes as the CLI's `--json`.

**Endpoints.** All are under `/v1`. Projects are addressed by id. Paths in requests are
relative to the project root.

| Group | Endpoints |
|---|---|
| Health | `GET /v1/health` (no token; status and version only) |
| Projects | `GET /v1/projects`, `POST /v1/projects`, `GET /v1/projects/{id}` (status) |
| Indexing | `POST /v1/projects/{id}/index` |
| Codebase | `GET …/structure`, `GET …/files/outline?path=`, `GET …/code/search?q=&kind=` |
| Context | `POST …/context` (JSON, or Markdown with `?format=markdown`) |
| Relationships | `GET …/relationships?target=&direction=`, `GET …/relationships/path?from=&to=`, `GET …/architecture` |
| Memory | `GET …/memory` (filters or `q=`), `POST …/memory`, `GET …/memory/{mid}`, `POST …/memory/{mid}/verify`, `POST …/memory/{mid}/retract` |
| Changes | `POST …/changes/analyze` |

The OpenAPI document is at `/v1/openapi.json`. The interactive docs page is off,
because it loads scripts from a CDN.

**Errors.** Every error has the body `{"error": {"code", "message"}}`. The code is the
Core's stable code, or `unauthorized`, `host_not_allowed` or `not_found`. The HTTP
status follows the code:

| Status | Codes |
|---|---|
| 404 | not found (project, memory, file not indexed) |
| 400 | invalid input or path, including failed request validation |
| 409 | invalid state, project conflict |
| 422 | git errors |
| 500 | storage errors |

**Security.** Listening on loopback is not enough on its own. Other local programs and
web pages in the user's browser can still send requests to `127.0.0.1`. The API adds
these checks:

- *Loopback only.* `bitroot serve` refuses any address that is not loopback.
- *Bearer token.* All endpoints except health need a token.
  - The token is random (32 bytes) and is created with mode `0600` in
    `$BITROOT_HOME/api-token`.
  - It is compared in constant time.
  - `bitroot serve --show-token` prints it for local apps.
- *Host header allow-list* (`localhost`, `127.0.0.1`, `[::1]`). This defeats DNS
  rebinding.
- *No CORS.* Cross-origin pages cannot send the `Authorization` header and cannot
  read responses.
- `Cache-Control: no-store` on every response.
- *Path containment.* Request paths must be relative and must stay inside the
  project. `..` and absolute paths are refused.

**Writes need provenance.** `POST …/memory` requires `source_type` (human, agent or
system) and `author`. As with the CLI, defaults depend on the source:

- An agent's memory starts `asserted`.
- Only verification by a human makes a memory `verified`.
- Memories can only be superseded or retracted, never edited or deleted.

There is no endpoint that deletes anything.

**One worker thread.** The MCP server and the API share
`interfaces/worker.py:CoreWorker`. One thread owns the SQLite connection and requests
are serialised.

**Registering projects.** `POST /v1/projects` registers any absolute directory, as
`bitroot init` does. A token holder can therefore make BitRoot read any directory the
user can read. This is the same power the user already has; BitRoot still never
writes into repositories.

## Consequences

`tests/test_api.py` has 11 tests. They cover:

- the token
- Host header checks, CORS and the token file's permissions
- every endpoint group
- path escapes
- the memory lifecycle, including provenance defaults and invalid state
- the error envelope

The API code has 100% line coverage.

### Measurements

These are single requests with curl against `bitroot serve`, using BitRoot's own index.
They are observations, not benchmarks.

| Request | Time |
|---|---|
| status | 31 ms (first request) |
| search | 11 ms |
| relationships, depth 2 | 2 ms |
| context package | 7 ms |
| change analysis of HEAD | 40 ms |

The server refused `--host 0.0.0.0`. It answered 401 without a token and 421 for
`Host: evil.example`.

### Known limits

- Indexing runs inside the request and blocks other requests until it finishes. On
  Plane that takes about 4.5 s. A job queue with progress reporting comes with
  continuous intelligence (file watching).
- There is one token per machine, with no scopes and no expiry. Teams and cloud need
  real authentication (step 10).
- The API is not under SemVer yet. `/v1` will change until a desktop app uses it.
