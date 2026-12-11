# ADR 0023: Keep Go packages in build-named folders

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

The scanner drops directories named `dist`, `build`, `target` and `out` as build output
(ADR 0004). In Go these are also ordinary package names: `typescript-go` has a real
`internal/execute/build` package, so its files were never indexed and every import of
it was unresolved (ADR 0022).

The rule must stay path-based: git listing and the filesystem walk have to agree
(ADR 0004), and the walk decides about a directory before reading its contents.

## Decision

`build`, `out`, `target` and `dist` become *ambiguous* names. A file under them is still
excluded unless all three hold:

1. it is a `.go` file (Go tooling never writes `.go` files as build output),
2. every excluded directory above it is one of the ambiguous names (anything under
   `node_modules`, `vendor`, `.git`, … stays excluded), and
3. it lies inside a Go module: at or below a directory containing a `go.mod` that is
   not itself inside an excluded directory.

Everything else under those directories (compiled JavaScript in `dist/`, Rust's
`target/`, notes and assets) stays excluded, so non-Go projects are unaffected. The
filesystem walk descends into an ambiguous directory only inside a Go module, and
`go.mod` locations are known before their subdirectories because the walk is
top-down. Git mode reads them from the file list.

## Evidence

Tests cover both scan modes, nested hard exclusions and `.go` files outside a
module. Re-indexing `typescript-go`: 7 files added (all `.go`, all in
`internal/execute/build`), unresolved Go imports 1 → 0, and 104 relationships now
reach that package.

## Consequences

- Go repositories with build-named packages are complete.
- A Go module that keeps generated `.go` files under `build/` will now index them;
  they are real code the module compiles, so that is intended.
- Other languages that use these names for source (rare) are unchanged; a project can
  still restore files with its own rules once per-project overrides exist.
