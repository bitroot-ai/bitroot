# ADR 0049: Import-only edits do not make a file's importers dependents

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

Change impact (ADR 0009) starts a walk from a whole file when module-level code
changed, and every file that imports it becomes a known dependent. An edited import
line counted as module-level code. On polar `35f5e7e` (Milestone 2,
`docs/REAL_WORLD_VALIDATION.md`, bug 4), new `import` lines in `kit/db/postgres.py` and
`logfire.py` made 87 files known dependents, of which 7 were real. The walk also listed
255 possibly affected files and 379 related tests. Over the 9 commits in parsed
languages, 33 of 115 known dependents were confirmed, and 34 of 39 real dependents were
found.

What a file imports does not change what its importers get from it. The exceptions
are re-exports: TypeScript `export … from`, and imports in a Python package's
`__init__.py`, which is how a package offers names.

## Decision

1. **The parsers record each import statement's lines** (`ParsedFile.import_spans`;
   Python, TypeScript/JavaScript, Go). A multi-line import counts as a whole. A
   TypeScript `export … from` is not an import here.
2. **Changed lines inside an import statement are import lines**
   (`ChangedFile.import_lines`), kept apart from `module_lines`. A hunk that changes
   both reports both. Only module lines start a walk from the whole file. In a Python
   `__init__.py`, import lines stay module lines.
3. **A test file edited in the same diff that uses a changed code file is a related
   test** ("test changed in this diff"), even when no changed symbol reaches it. Before
   this change, polar `35f5e7e`'s own `test_postgres.py` was listed only because of the
   flood. It tests an event listener that a decorator registers when the module loads,
   which no symbol link shows.
4. The CLI and the browser UI show import lines separately: "import lines … (importers
   are not affected)". The JSON output has the new `import_lines` field.

## Results

Same 9 commits, same index and settings, before and after
(`docs/benchmarks/realworld-impact-adr0049-{before,after}.jsonl`,
`scripts/realworld/impact_compare.py`). Before matches the published Milestone 2
numbers.

| | Before | After |
|---|---|---|
| Known dependents listed | 115 | 34 |
| of them confirmed by the hand review | 33 | 33 |
| Real dependents found (known or possible) | 34/39 | 34/39 |
| Possibly affected files | 269 | 17 |
| Related tests | 421 | 53 |
| Commit's own test listed | 6/8 | 6/8 |

Polar `35f5e7e` alone: 87 → 7 known (all 7 real), 255 → 2 possibly affected, 379 → 11
related tests, with all 3 of its own tests listed. The one other change is polar
`dc39c7f`: one unconfirmed known dependent (`config/src/generate.ts`) is now reached
at two hops and listed as possibly affected. Those 9 commits are the set the problem
was found on, not a held-out set.

## Consequences

- A removed import that other files imported through this file (a re-export by
  accident, outside `__init__.py`) is not reported. The importers' own imports then
  fail to resolve, and the next index shows it.
- A module-level effect that only an import enables, such as a side-effect import
  (`import "./polyfill"`), is not treated as module code. Its importers are not
  listed.
- Rule 3 adds tests only when they are part of the diff, so it cannot flood.
