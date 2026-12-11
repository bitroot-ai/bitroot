# ADR 0014: A repeatable acceptance test against real repositories

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

Step 10 of the blueprint is "Scale and expand: web, mobile, teams, cloud". The brief
asks for local-first work with no cloud infrastructure, and the blueprint asks for
something before any expansion:

- **The first acceptance test.** Run its seven steps "across multiple real
  repositories and languages", and evaluate "indexing correctness, retrieval
  relevance, freshness, persistence and operational reliability".
- **Rule 10, measured intelligence.** "Evaluate retrieval quality and impact analysis
  against real repositories."

Until now each increment was checked once, by hand, on one or two repositories. That
does not catch regressions, and it leaves no number to improve against.

## Decision

**`bitroot acceptance PATH…`** (and `bitroot.acceptance.run_acceptance`) runs the
seven steps against each repository and reports a result for every check. Each result
is one of:

- *pass* or *fail*, against a stated threshold;
- *measured*, for numbers with no honest threshold yet;
- *skipped*, with the reason.

**Ground truth comes from outside BitRoot wherever possible.**

| Step | Check | Evidence |
| --- | --- | --- |
| 2 index | Every file accounted for | `git ls-files` (tracked and untracked, ignores applied): each file is indexed or skipped by a named rule, and nothing else is indexed |
| 2 index | Hashes match | 40 sampled files re-hashed from disk |
| 3 structure | Structure extracted | Symbols found; under 2% of parseable files fail to parse |
| 3 structure | Relationships are backed by source | 40 sampled resolved imports, calls and inherits each. The source text at the claimed line must name the target, and the target file must exist. Needs at least 98% |
| 4 memory | Knowledge recorded | Human provenance, anchored to a central symbol, fresh |
| 5 context | Brief | A task built from that symbol's name brings up the anchored code and the memory |
| 5 context | Retrieval relevance (*measured*) | Up to 40 recent commits: the subject is the task, and the source files the commit changed are the answer. The comparison is a grep baseline that ranks files by how many query words they contain |
| 6–7 return | Index survived, knowledge retrieved | A fresh `Core` on the same data. Refresh finds no work, and the memory is listed and briefed |
| freshness | Edits flag knowledge | One anchored file is copied to a scratch project and edited there. The edit must be indexed, the memory flagged, and the brief must show it needs review |

**Safety.**

- The repositories are only read; a test proves this by hashing the repository
  before and after.
- Data goes to a temporary home unless `--home` is given, never to the user's
  `BITROOT_HOME`.
- Sampling uses a fixed seed, so reruns check the same items.
- Any exception becomes a failed check with its message; it does not crash the run.

**Retrieval is measured against commits, not docstrings.** The first version queried
with symbols' docstrings and scored 100%. Docstrings are themselves in the search index,
so that was circular, and it was dropped. Commit subjects are written by people and
never indexed, and the files a commit changed are what its author needed. Two caveats:
the index is today's tree, not the tree at the commit, and many subjects are terse.
The numbers therefore understate how a real task description performs. The grep
baseline puts them in context.

## Results

These are from 2026-12-04, on the development Mac, one run each. All five
repositories pass every pass/fail check, and `bitroot acceptance` took 11.4 s for all
five.

| Repository | Files | Symbols | Index | Links checked | Commits | Top 5: BitRoot / grep | Top 10: BitRoot / grep |
| --- | --- | --- | --- | --- | --- | --- | --- |
| BitRoot (Python) | 102 | 975 | 0.20 s | 91/91 | 1 | 100% / 100% | 100% / 100% |
| Plane (TS + Python, open source) | 4,625 | 14,450 | 4.39 s | 120/120 | 40 | **60% / 48%** | **65% / 62%** |
| Private TS/React app | 272 | 925 | 0.34 s | 80/80 | 40 | 62% / **72%** | 78% / **85%** |
| Private VS Code extension (TS) | 30 | 103 | 0.04 s | 82/82 | 5 | 80% / **100%** | 100% / 100% |
| Private static site (JS) | 14 | 2 | 0.02 s | none resolved | 14 | 43% / **100%** | 43% / **100%** |

Notes on the results:

- **Two failures in early runs were bugs in the test.**
  - Multi-line imports name their module several lines below where the statement
    starts, so the evidence window is now 40 lines.
  - A symlink is skipped by rule, but the test had removed symlinks from git's list.
  - Neither was a BitRoot defect.
- **Retrieval has a real gap.** BitRoot beats grep on the large repository but loses
  on the small ones. The reason is that a file's search document holds its path,
  symbol names, signatures, docstrings and imports. It does not hold the words used
  inside function bodies, comments or strings, and grep sees all of them. A JavaScript
  site with two symbols is almost invisible to BitRoot's search, which is the
  extreme case. This is the next thing to improve, and this harness is how the
  improvement will be measured. Addressed in ADR 0015.

## Consequences

- Every later change to scanning, parsing, relationships or retrieval can be checked
  on real code with one command, and retrieval changes can be compared on the same
  commits.
- This is not a substitute for the blueprint's "measured value" question: whether
  BitRoot reduces real developer effort. That needs people doing real tasks.
- The repositories used are on one machine. Python, TypeScript and JavaScript are
  covered; Go, Java and others are not yet parsed, so they are not tested.
