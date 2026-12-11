# ADR 0008 — Relationship intelligence: deterministic resolution, labelled inference

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

The product architecture (v1, §2C) asks for symbol relationships, a file dependency
graph, import and call graphs, test mapping and graph queries — starting with
deterministic relationships and labelling inferred ones separately. Change-impact
analysis and richer context packages depend on it. No language servers, type
checkers or models may be required.

## Decision

**Two layers of facts.** Parsers (extractor version 3) record *references exactly as
written*, per file and incrementally: calls (`f()`, `self.m()`, `mod.Cls()`,
`Cls().m()`), class bases, JSX component renders, and instance-attribute types
(`self.repo = repo` with `repo: Repo`, `private repo: Repo`, `this.x = new X()`).
Wrapped React components (`observer(...)`, `forwardRef(...)`, `memo(...)`) are
recognised as functions. Resolution into **relationships** is a separate, pure step
(`services/resolver.py`).

**Every relationship records `method` and `resolution`:**

| Resolution | Meaning | Examples of `method` |
|---|---|---|
| resolved | followed from what the code says | relative_path, relative_module, module_path, tsconfig_paths, workspace_package, import_binding, reexport, same_file, local_scope, self_method, inherited_method, attribute_type |
| inferred | a heuristic choice; may be wrong | workspace_package_convention, module_path_nearest, top_level_module_name, unique_name, naming_convention |
| external | outside the project | standard_library, third_party |
| unresolved | looks local, target not found | relative_path, tsconfig_paths |

Kinds: `imports`, `calls`, `inherits`, `renders`, `tests` (naming convention only —
other test links are ordinary edges from test files). Calls into external code are
not stored. A query result carries the weakest resolution along its path, and
`--resolved-only` excludes inferred links.

**Module resolution** follows the languages' own rules where they are knowable from
the repository: Python relative imports; absolute imports matched against module
paths, accepting a match only where its root directory is not itself a package (the
`sys.path` rule); TypeScript extensions, `index` files, `.js`→`.ts`, `tsconfig`
`paths`/`baseUrl` through `extends`, and workspace packages declared by a
`package.json` in the project. Configuration files are read only when their bytes
match the indexed hash.

**Unique-name inference** links a call only when the code offers no binding (a method
on a local variable, an untyped attribute) and exactly one project symbol of a
suitable kind has that name, excluding built-ins and very common method names.

**Derived, rebuilt as a whole.** Relationships cross files (a new file resolves
another file's import), so any index run that touches a file re-derives them from the
stored facts inside the index transaction. `RESOLVER_VERSION` triggers a rebuild when
the rules change. Parsing stays incremental.

**Graph queries** use NetworkX over file and symbol nodes: dependencies, dependents,
tests (test code reaching the target within N hops, plus naming-convention links),
shortest path, and stats (hub files, external packages, import cycles as strongly
connected components). Context packages now include the tests and direct users of
the top symbol hits, each with its reason and resolution.

## Consequences

Measured on this machine (wall-clock, single runs — observations, not benchmarks):

- Plane (4,625 files, 14k symbols): relationship rebuild 0.66–0.68 s producing ~40k
  relationships; full index 4.3–4.8 s (3.4 s before references were extracted —
  measured through the CLI rather than in-process, so only roughly comparable); a graph query
  or stats < 1 s including Python start-up.
- Resolved/inferred links whose callee name and target name disagree: 0.2% — all
  inspected cases were import aliases (`import { A as B }`), i.e. correct.
- Against `grep` call sites for uniquely named symbols in BitRoot's own code: every
  disagreement (80) was inspected; 31 of 32 "misses" were grep false positives
  (built-ins, docstrings, recursion), 1 was a real miss (fixed), and all 48 graph-only
  links were real (method calls, base classes). On Plane's Django code a sample of 25
  "misses" were all framework-name collisions (Django `.filter()`, `models.JSONField`)
  and a sample of 20 graph-only links were all correct. This is spot-checking, not a
  precision/recall benchmark: there is no labelled ground truth yet.

Known limits:

- Dynamic dispatch, untyped attributes, ORM managers, dependency-injection
  containers and values returned from functions are not followed (except through
  labelled unique-name inference).
- TypeScript interface members are not symbols, so calls through an interface-typed
  attribute fall back to inference. `export default X;` as a separate statement and
  package `exports` sub-path maps are not read.
- Rebuilding all relationships on every changed run is O(project); fine at Plane's
  size, revisit (per-file invalidation) if a large repository makes it noticeable.
