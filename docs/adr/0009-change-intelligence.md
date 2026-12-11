# ADR 0009 — Change intelligence: changed symbols and graded impact

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

The product architecture (v1, §2E, build step 7) asks for Git change detection,
changed-symbol analysis, dependency traversal with potential-impact ranking,
related-test discovery, stale-knowledge detection and impact reports — distinguishing
directly changed components, known dependents and potentially affected components,
without claiming that any candidate is definitely broken.

## Decision

**Git, read-only.** `bitroot/vcs.py` runs `git` as a subprocess with fixed options
(`--no-ext-diff --no-textconv --relative -M -U0`, explicit `a/`/`b/` prefixes,
`core.quotepath=off`, `GIT_OPTIONAL_LOCKS=0`), so a user's git configuration cannot
change what is parsed. It only runs `rev-parse`, `diff`, `ls-files`, `log` and
`cat-file`. Revisions are validated (`--end-of-options`, no leading `-`). Blobs are
read through one long-lived `git cat-file --batch` process. Supported comparisons:
working tree (with untracked files) vs `HEAD`, `--staged`, one commit vs its first
parent (the empty tree for a root commit), `A..B` and `A...B`. A project inside a
larger repository sees only its own sub-tree.

**Changed symbols** come from parsing both versions with the ordinary parsers and
comparing symbols by qualified name (and occurrence, for repeated names such as a
property's getter and setter) and content hash. Moved code is not a change. A class is
*modified* only when its own lines change (or its header), not because a method did —
the method is reported instead. Blank and comment-only lines are ignored. Changed lines
outside every symbol are reported as module-level changes. Files without a parser, or
binary, or over 1 MiB are listed but not analysed. Content-identical renames are not
parsed.

**Impact** walks the stored relationship graph towards dependents from each changed
symbol (and from the file, for module-level changes and whole-file additions or
deletions), up to `--depth` hops (default 2):

| Category | Rule |
|---|---|
| changed | in the diff (a fact from git and the parsers) |
| known dependent | one *resolved* link to something changed |
| potentially affected | 2+ hops, any inferred link on the way, or a **name match** to a deleted symbol that the index no longer has |
| related test | test code reaching a change within depth + 1 hops (tests often go through a helper), plus naming-convention test files; tests edited in the same diff are kept and marked |

Each item carries the change it was reached from, the link chain, the weakest
resolution, and a reason ("calls X — its signature changed (resolved,
import_binding)"). Items reached from several changes rank higher. Every report says
these are places to check, not predicted failures.

**Stale knowledge.** Active memories anchored to a changed file, or to a changed
symbol (or its container or member), are listed for review with the reason.

**The graph is the index's view.** If a changed file's new side differs from what is
indexed (an older commit, un-indexed edits), the report warns. A symbol deleted by the
change is still found in a stale index (its dependents are listed); once re-indexed it
is gone, and code that still mentions its name is reported as a name match, labelled
inferred.

Nothing is persisted: reports are computed on demand. The data model's "Git change
records" remain unbuilt until something needs history (e.g. co-change statistics).

## Consequences

Measured on this machine, single runs — observations, not benchmarks. Plane: 60
recent non-merge commits touching Python/TypeScript, each analysed against an index
of that very commit (a local clone in a scratch directory, checked out commit by
commit; the user's checkout was not touched):

- Time to analyse a commit: median 0.30 s, max 10.3 s (a 1,560-file commit). A
  1,365-file rename commit took 28.8 s before blob reads were batched, 1.9 s after.
- Every one of 25,222 non-blank, non-comment changed lines in modified files was
  attributed to a reported symbol change or to module-level lines (a consistency
  check of the attribution logic, not of the parsers).
- Co-changed code files (commits with 2–20 changed code files) linked to another
  file of the same commit within 2 hops: 75 of 210 in either direction (Python 15/29,
  Python tests 8/26, TypeScript 52/155); 37 of 210 as dependents of another change.
  Sampled unlinked cases were parallel edits (migrating many components to an
  external package), HTTP contract tests, and framework-dispatched code (Django
  views, Next.js route pages) — no static link exists. On BitRoot's own 6 commits:
  85 of 85.
- Commits changing both code and tests whose changed test appears among the related
  tests: 17 of 21. Misses: three HTTP contract tests, and the 1,560-file commit.

Known limits:

- Framework dispatch (URL routing, signals, HTTP test clients, file-system routes) is
  invisible to the graph, as are the other limits in ADR 0008.
- A module-level change marks every importer of the file; which module-level names
  changed is not tracked.
- A renamed symbol appears as deleted plus added.
- Above 300 changed entities the graph is walked once from all of them: items no
  longer count how many changes reach them, and tests edited in the diff are not
  listed as related tests.
- Co-change linkage is a weak proxy for usefulness; there is no labelled ground truth
  for "affected" yet.
