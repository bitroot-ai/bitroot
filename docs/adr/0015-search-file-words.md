# ADR 0015: Search what a file's code says, not only what it declares

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

The acceptance test (ADR 0014) measures retrieval against each repository's own
commits: the commit subject is the task, and the files the commit changed are the
answer. BitRoot beat a naive grep baseline on Plane but lost on the smaller
repositories, by as much as 43% against 100% top-5 on a small JavaScript site.

The cause was what search could see. A file's search document held its path, the
names, signatures and docstrings of its symbols, and its imports. The words inside
function bodies, comments, strings and JSX were not indexed, and grep sees all of
them. A file whose logic lives in a body or a template (most UI code, scripts, small
sites) was close to invisible.

## Decision

**Index each file's words.**

- While indexing, every code or Markdown file has its distinct words extracted:
  identifiers with their camelCase/snake_case parts, plus words from comments and
  strings.
  - The extraction is deterministic, with no model.
  - Stopwords, numbers and tokens over 40 characters are dropped. Long tokens are
    hashes or minified code.
  - Up to 4,000 distinct words are kept per file, in first-seen order.
- The words are stored in `file_words`, keyed by the content hash they were read from.
  - The words come from the same byte read that parsing uses, checked against the
    scanned hash, so stored words always describe the indexed content.
  - They are recomputed only when the content changes, and removed with the file.
- JSON, YAML and other data formats are left out because they would mostly add noise.

**A fourth search column.** The FTS5 index gains a `words` column for file documents.
Its weight equals the body column's: name 8, context 3, body 1, words 1. Matches in
it are highlighted, so "matched N of M words" accounts for them. Migration 0007
recreates the FTS table, since FTS5 tables cannot gain columns. Search documents are
derived data, so every project rebuilds them on next use (`SEARCH_VERSION` 2).

**Upgrading existing indexes.** The next `index` or `refresh` reads the words of
every file once. This records a run with no file changes. After that, refresh is
quiet again.

**Rejected after measuring.**

- *Other weights for the words column.* 0.25, 0.5 and 2.0 were within one or two
  commits of 1.0 on each repository. 1.0 was marginally best and is the plain choice.
  Finer tuning on the same 40 commits would fit the test, not the problem.
- *Counting a words-only match as half a covered query word.* The idea was to stop
  very large files from "covering" every query. It helped one repository and hurt
  another, so it was not adopted.

## Measurements

The commits, seed and grep baseline are the same as in ADR 0014, and every
pass/fail acceptance check still passes on all five repositories. The figures are the
share of commits with a changed file in the top 5 / top 10, and the share of changed
files found in the top 10.

| Repository | Commits | Before | After | grep baseline |
| --- | --- | --- | --- | --- |
| Plane (4,625 files) | 40 | 60% / 65% / 43% | **65% / 75% / 55%** | 48% / 62% / 41% |
| Private TS/React app (272) | 40 | 62% / 78% / 66% | 68% / 82% / 69% | 72% / 85% / 69% |
| Private VS Code extension (30) | 5 | 80% / 100% / 78% | **100% / 100% / 97%** | 100% / 100% / 90% |
| Private static site (14) | 14 | 43% / 43% / 40% | **100% / 100% / 100%** | 100% / 100% / 100% |

Cost, measured on Plane with single runs on the development Mac:

| | Before | After |
| --- | --- | --- |
| Full index | 4.4 s | 5.4–6.1 s |
| Database size | 62 MB | 79 MB |
| Context package | — | about 32 ms |
| Upgrading an existing index (one-time word backfill) | — | 3.5 s |
| No-change refresh | 0.096 s | 0.096 s |

## Consequences

- BitRoot now matches or beats grep on four of the five repositories. On the TS/React
  app it is still 2–5 points behind at top 5 and top 10, though level on recall.
  - The remaining misses are commit subjects that name a feature, such as "orbital
    system diagram". The file that implements it, `LandingPage.tsx`, never uses those
    words.
  - No lexical method finds those. Grep finds some of them only because it ranks huge
    files that contain every word near the top.
- Unlike grep, BitRoot still returns symbols with line ranges, related tests and
  dependents, and memories. A file-level score is a lower bound on what a context
  package gives an agent.
- Indexing reads each changed code file once more for its words, in the same pass as
  parsing. Files that are not code are not read for words.
