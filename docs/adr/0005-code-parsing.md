# ADR 0005 — Code parsing with Tree-sitter

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

BitRoot needs structured facts about code — which classes, functions and imports a
file contains — that are deterministic, local, fast, and tolerant of broken code
(developers index work-in-progress). Results must stay consistent with the file
index from ADR 0004.

## Decision

**Engine.** Tree-sitter (`tree-sitter` 0.27 with the official per-language grammar
wheels: `tree-sitter-python`, `tree-sitter-typescript`, `tree-sitter-javascript`).
These ship prebuilt arm64 wheels for Python 3.13, need no compiler, and produce a
usable tree even with syntax errors. We avoid bundles of hundreds of grammars until
more languages are needed.

**Scope (v1).** Python, TypeScript (incl. TSX) and JavaScript (incl. JSX). Extracted:

- *Symbols:* class, function, method, interface, type, enum — with qualified name
  within the file (`Service.fetch`), parent, 1-based line span (including decorators
  and `export`), whitespace-collapsed signature, first line of docstring / adjacent
  JSDoc.
- *Imports exactly as written:* module specifier, imported name (`*` for wildcard /
  namespace, `default` for default imports, none for whole-module), alias, line.
  Also TS re-exports, `require("x")` and `import("x")` with literal specifiers.

Imports are **not resolved** to files here. Resolution involves path aliases,
package boundaries and runtime behaviour; it belongs to the Relationship Graph,
where results will be marked as inferred rather than confirmed.

**Extractors are pure** `(path, bytes) → ParsedFile` functions, walk the tree
iteratively (no recursion-depth failures), and never raise: a crash is recorded as
`failed` for that file only. Files with syntax errors are `partial` — facts from
recoverable regions are kept.

**Incremental parsing.** Each language extractor has its own version number. A file
is parsed only if its content hash or its extractor version differs from what was
last parsed. Parsing happens outside the database write lock; results are written
in the same transaction as the file snapshot. Bytes are re-read and verified against
the scanned hash: if a file changed between scanning and parsing, its previous
structure is kept and reported as **stale** until the next run, so stored symbols
always state which content they describe (`parsed_hash`).

**Storage.** `symbols` and `imports` tables keyed to `files (project_id, path)` with
`ON DELETE CASCADE`; per-file `parse_status`, `parser_version`, `parsed_hash`,
`parse_error`; per-run parse counts on `index_runs`.

## Consequences

- Measured on an M4 MacBook, single runs: Plane (3,719 TS/Python files) parses in
  2.65 s on first index; an unchanged re-index parses nothing (0.19 s total).
- Known grammar gap: `tree-sitter-typescript` 0.23.2 rejects some `import("x")`
  *type* expressions (e.g. `x: import("./m").T[]`). Affected files are marked
  `partial` (3 of ~3,900 parsed files across Plane and LanceDB); everything outside
  the error region is still extracted.
- Not yet captured: Python module-level variables/constants, JS `module.exports =`
  assignments, object-literal methods, call relationships. Adding them means bumping
  the extractor's `VERSION`.
- Adding a language = one extractor module + one registry line + tests.
