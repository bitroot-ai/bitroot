# ADR 0018: HTTP routes declared in code

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

"Understand the codebase" in the product brief lists APIs and services alongside files,
symbols and imports. BitRoot knew every handler function but not that it served
`POST /subscriptions`. A task such as "add subscription management" should surface the
existing endpoints, and an agent should be able to list a project's API surface without
reading every router.

## Decision

Routes are **facts extracted at parse time**, by the same Tree-sitter pass that
produces symbols, and stored in `http_routes` (migration 0010). They are replaced with
the file's other facts and deleted with the file. Parser versions go to 4, so the next
index run re-parses Python and TS/JS files once.

Only established conventions are recognised (`parser/routes.py`):

| Framework label | Recognised form |
| --- | --- |
| `decorator` | `@x.get/post/put/patch/delete/head/options("/p")`, `@x.route("/p", methods=[...])`, `@x.api_route`, `@x.websocket`: FastAPI, Flask, Starlette style |
| `django` | `path()` / `re_path()` / `url()` in `urls.py` or any module assigning `urlpatterns`; `include()` skipped |
| `express-style` | `app.get("/p", handler)` with a server or router-named receiver (`app`, `server`, `router`, `api`, `fastify`, `*Router`) and at least two arguments |
| `next-app` | `app/**/route.ts` exporting `GET`, `POST`, ... (route groups `(x)` and slots `@x` dropped) |
| `next-pages` | `pages/api/**` (method `ANY`) |

Paths must be plain string literals; f-strings and template strings with
substitutions are skipped rather than guessed.

**What is not inferred.** Prefixes added where a router is mounted
(`include_router(prefix=...)`, `app.use("/api", router)`, Django `include()`) are not
composed, so paths are reported as written and may be relative to a mount point. Every
interface says so.

**Access.**

- `bitroot routes [MATCH] [--method GET]`
- `GET /v1/projects/{id}/routes?match=&method=`
- MCP `list_http_routes` (read-only)
- Context packages gain an "HTTP endpoints" section: routes whose path or handler
  shares a word stem with the task. Words matching more than half of a project's
  routes (`api`, `v1`) are ignored, since they do not single any route out.
- Browser UI: the Code view lists every endpoint with a filter, and "Brief me" shows
  the endpoints in the briefing. Each links to its handler (or URLconf file).
- Context history records the routes a package returned, as `METHOD /route @ path:line`.

## Consequences

Measured on the acceptance repositories (read-only, against grep ground truth):

| Repository | Found | Ground truth |
| --- | --- | --- |
| Plane (Django) | 387 | ~385 `path()`/`re_path()` entries, excluding 8 `include()` |
| BlueBottleCap (Next.js) | 32 | 30 exported handlers in tracked `route.ts` files + 2 untracked route files |
| portside, study-desk | 0 | no server routes |

The first Plane run found only 56. Plane keeps URLconfs in `urls/` packages, not files
named `urls.py`, which led to the `urlpatterns` rule.

Limits:

- Frameworks outside the table (NestJS decorators, Spring, Rails, Go) are not detected.
- Method `ANY` for Django and Next.js pages: the allowed methods live in view code.
- An Express-style call on an unusually named receiver is missed; a non-HTTP object
  named like a router with a matching method and a `/`-string first argument would be
  a false positive.
- On Plane, the task "add archiving to cycles" brings up exactly the five cycle-archive
  endpoints, out of 387.
