# ADR 0022: Go support

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

The brief asks BitRoot to understand "files, languages, functions, classes, modules,
APIs … imports, dependencies and tests" across real repositories and languages. Go was
detected by the scanner but not parsed, so Go projects had files and nothing else. Go
differs from Python and TypeScript in one way that matters for resolution: a package is
a directory, and every file in it shares one namespace.

## Decision

**Parser** (`parser/go.py`, grammar `tree-sitter-go`):

- `func F` → function; `func (r *T) M` → method `T.M` with parent `T` (the type may live
  in another file of the package); `type T struct` → class, `interface` → interface,
  other type declarations → type. Doc comments are the `//` lines directly above.
- Imports keep the path and alias as written (`_` and `.` included).
- Calls with a plain callee (`f()`, `pkg.F()`, `x.y.M()`, `F[int]()`). Calls on the
  method receiver are recorded as `self.M` so resolution can use the receiver's type.

**Resolution** (`services/resolver.py`, resolver version 2):

- `go.mod` files give module paths; an import path under a module maps to its
  directory. Under a module but no such directory → unresolved; anything else
  (standard library, third-party) → external.
- The local name of an import is its alias, or the conventional package name (last
  path element; `vN`, `.vN`, `go-` and `-go` stripped). If a package declares a
  different name, calls through it are simply not linked; nothing wrong is asserted.
- `pkg.F()` → resolved to `F` in that package; `F()` → resolved within the same
  package (any file), or through a dot import; `recv.M()` → resolved to `T.M` in the
  package; `T.M` method expressions → same package. Other `x.M()` calls fall back to the
  existing unique-name inference, labelled inferred.
- Import links point at the files of the imported package this file actually uses; a
  package used only for side effects links to its first file. This avoids linking
  every importer to every file of large packages.

**HTTP routes** (parser version 2, extends ADR 0018):

- `go-net-http`: `HandleFunc`/`Handle` on `http` or a receiver named like a mux
  (`mux`, `router`, `r`, `srv`, `server`, `*Mux`, `*Router`). Go 1.22 patterns such as
  `"GET /items/{id}"` give the method; otherwise `ANY`. Host patterns are skipped.
- `go-router` (Gin, Echo, Chi, Fiber, route groups): `GET`/`Get`/`POST`/`Post`/…/`Any`
  on a receiver named like a router (`r`, `router`, `e`, `app`, `g`, `api`, `v1`,
  `*Router`, `*Group`, …), with a string path starting with `/` and a handler argument.
- HTTP clients (`http.Get(url)`, `client.Get(...)`) do not match. Group prefixes
  (`r.Group("/v1")`) are not applied, as for Express mounts.
- On 192 Go files in the local module cache containing `Get(`, `Post` or `Handle`
  calls, the 4 routes found were all genuine `http.HandleFunc` registrations, with no
  false positives.

## Evidence

On `typescript-go` (4,533 Go files; read from the local Go module cache into a scratch
home, single run on one laptop, an observation and not a benchmark): 34,572 resolved
and 16,098 inferred call links, 15,303 resolved package imports, 5,457 external imports
and 1 unresolved import. Relationship resolution for the whole project took about 0.6 s.

## Consequences and limits

- 528 Go files parsed with syntax errors: they use Go 1.26 `new(expr)`, which the
  grammar does not support yet (513 are in one generated test folder). Their symbols
  are still extracted and the files are marked partial.
- Directories named `build`, `out`, `target` or `dist` that hold Go packages were
  skipped as build output; ADR 0023 keeps their `.go` files. After that change the
  unresolved import above resolves (0 unresolved).
- Interfaces are not linked to their implementations (Go satisfies them implicitly).
