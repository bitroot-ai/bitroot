# ADR 0101: Name the tests that cover the pointed-at code

- **Status:** Accepted, unmeasured with agents (Phase 2 plan P6)
- **Date:** 2026-12-16

## Context

In the four-prompt session evaluation (ADR 0084, `docs/benchmarks/session.md`), BitRoot
sessions ended with failing tests in 5 of 6 sessions against 1 of 6 for a rules file. On
the anchor-exists prompt, all three BitRoot runs wrote a new test file and left four
existing tests stale; runs that edited those tests passed. The briefing named the code to
change but not the tests that depend on it, although the index knows them (`bitroot
changes` and the MCP context results list covering tests; the hook briefing turned them
off with `max_related=0` to stay small).

## Decision

- The first briefing of a session adds one short section under the code pointers:
  "Tests that cover that code; run them, and update them if behaviour changes:" with at
  most 3 test files.
- They come from the relationship graph (`tests_for`) for each pointed-at symbol that is
  not itself a test. Files reaching more pointed symbols come first, then the nearest.
  Test files already shown as pointers are not repeated.
- No pointers, or no covering tests, means no section. A lookup failure is skipped and
  never blocks the briefing.

## Consequences

- About 60–150 characters more in briefings that have covering tests; the 2,500
  character cap still holds.
- Hook latency on BitRoot's own repository: about 110–250 ms warm (was about 40–120 ms).
- Unmeasured: whether agents then update or run those tests. The measure is the
  session evaluation's "tests failing at the end", against the 5/6 baseline, with the
  path-scoped rules arm (Phase 2 evaluation plan E6). Until then this is not claimed.
- Wrong pointers give wrong tests: this inherits the pointer weakness (QA2-2).
