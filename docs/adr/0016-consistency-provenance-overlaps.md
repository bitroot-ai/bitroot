# ADR 0016: Interrupted runs, consistency checks, run provenance, file roles and memory overlaps

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

Comparing the blueprint's six subsystems with what is built left these gaps:

- **Continuous intelligence:** "index consistency checks and interrupted-job
  recovery". A run killed mid-way stayed `running` forever, and nothing checked that
  derived data still matched the facts it came from.
- **Repository intelligence:**
  - The output should include "the Git revision analyzed".
  - A "file classifier" should distinguish source, config, test and documentation.
- **Engineering memory:** "staleness, invalidation and conflict detection". Staleness
  existed (ADR 0006). Conflict detection did not.

## Decision

**Interrupted runs.** Each run records `owner_pid`, the process running it
(migration 0008). Before a new run, and when status is read, any `running` run whose
process no longer exists is marked failed, with the error "interrupted".

- *Nothing else needs undoing.* Index data commits atomically with the run's
  completion, so an interrupted run changed only its own row.
- *Runs that may still be live are left alone.* That covers runs of the current
  process, where another thread may be indexing, and runs of live processes.
- *Windows is excluded.* `os.kill(pid, 0)` would send CTRL_C_EVENT there, so it is
  never called. Unrecovered runs only keep a misleading label; the index itself is
  unaffected.

**`bitroot doctor [--repair]`** (and `GET /v1/projects/{id}/doctor`). Each check
reports ok, warning or problem:

| Check | Looks at |
| --- | --- |
| Database | SQLite `quick_check`, `foreign_key_check` and FTS5 `integrity-check` |
| Repository | The registered root is accessible (catches an unmounted drive) |
| Interrupted runs | Runs recovered as above |
| Code structure | Files parsed from content that has since changed |
| File words | Searchable files without words for their current content |
| Search documents | Builder version; one file document per indexed file; no orphan FTS rows |
| Relationships | Derived by the current resolver |

- *What `--repair` does.* It re-indexes, rebuilds search documents and rebuilds
  relationships. All of that is derived data. It never changes engineering memory,
  never writes into the repository, and does nothing when the repository is
  inaccessible.
- *A bug the tests found.* Search rows whose metadata had gone made the rebuild fail
  with a rowid collision. Orphan rows are now detected and cleared first.
- *Exit code.* 1 if a problem remains.
- *Acceptance.* The acceptance test now also requires a clean doctor report after
  reopening.

**Git revision.** Each run records the commit checked out when it scanned
(`revision`; `NULL` outside git or before the first commit). `bitroot status` shows it
as "plus any uncommitted changes", because the index covers the working tree, not
the commit.

**File roles.** `scanner/roles.py` classifies each file as test, docs, config, source
or other from its path and language alone. The rules are deterministic and ordered:
test conventions first, then prose and docs folders, then data and build formats,
dotfiles and named tool configuration such as `vite.config.ts` and `conftest.py`. Code
inside `docs/` stays source. `status` reports counts per role. The role is computed,
not stored, so changing the rules needs no migration.

**Possible memory conflicts.** Telling whether two memories contradict each other
needs understanding. The brief rules out models where deterministic processing will
do, and also forbids presenting inferences as facts. So BitRoot flags only what it can
determine:

- *Same code:* two active decisions, constraints, conventions or instructions anchored
  to the same symbol, or to the same file. Notes are not guidance.
- *Similar title:* titles sharing at least 60% of their words, by Jaccard similarity
  of word sets, which suggests the same knowledge was recorded twice.

These appear in four places, always worded as "compare", never "conflict":

- `bitroot memory overlaps`
- `GET /v1/projects/{id}/memory-overlaps`
- a hint after `memory add`, suggesting `--supersedes`
- context-package warnings, when both memories are included

The UI's Memory view lists the pairs to compare.

## Consequences

The pass/fail checks still pass on all five acceptance repositories, now including
the doctor check. One more failure in the test was traced: `from pkg import mod`
imports `pkg.mod` without spelling it out. The evidence rule now accepts the package
and the member appearing separately, and a unit test pins this down.

Limits:

- Overlap detection misses contradictions between memories anchored to different
  code, or not anchored at all, unless their titles are similar.
- Overlap detection flags guidance on the same code that actually agrees. That
  costs one look; it is never presented as a conflict.
- File roles are path-based. A source file in an unusual test layout is classed as
  source.
- On Windows, interrupted runs are not recovered automatically.
