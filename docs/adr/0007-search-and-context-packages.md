# ADR 0007 — Lexical search with explainable trust ranking, and context packages

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

Agents need to find the code and knowledge relevant to a task without exploring the
whole repository. The brief rules out vector databases, model dependencies and paid
APIs where deterministic processing is enough, and requires that inferred or stale
knowledge never be presented as fact. Ranking must therefore be deterministic,
reproducible and explainable.

## Decision

**One SQLite FTS5 index per database** (`search_index`, tokenizer
`porter unicode61 remove_diacritics 2`) with a side table `search_docs` mapping each
row to its project, kind (`symbol` / `file` / `memory`), path and stable ref. No new
dependency; it lives in the same database file and transactions as everything else.

**Documents have three weighted fields** — name 8 : context 3 : body 1:

| Kind   | name              | context                              | body                        |
|--------|-------------------|--------------------------------------|-----------------------------|
| symbol | symbol name       | path, parent, symbol kind            | signature, docstring        |
| file   | file stem         | directory, language                  | imported modules            |
| memory | title             | kind, tags, anchor labels            | body                        |

Identifiers are split for both indexing and queries (`getUserByID` → get, user, by,
id, plus the joined form), so natural-language queries find camelCase and snake_case
code. Query words are stopword-filtered, quoted (no FTS syntax injection), OR-joined,
and prefix-matched from 3 characters.

**score = BM25 relevance x trust factors**, each factor reported on the hit
(`--explain`):

| Factor                                         | Multiplier            |
|------------------------------------------------|-----------------------|
| query coverage (hit matched k of n query words) | k / n                 |
| memory confidence: verified / asserted / inferred | 1.0 / 0.85 / 0.6    |
| memory needs review (anchor changed/missing, aged) | 0.7                |
| file changed since it was parsed               | 0.8                   |
| test code (path heuristics)                    | 0.8                   |
| whole-file match                               | 0.5                   |

BM25 returns 5x the requested candidates (minimum 50) which are reranked. Retracted
and superseded memories are never returned. The multipliers are hand-chosen defaults,
documented as such; they are constants in one place and should be tuned against a
golden query set, not intuition.

**Kept in sync incrementally.** Index runs refresh the documents of the files they
touched, and memory changes refresh that memory's document — inside the same
transaction as the change. `SEARCH_VERSION` records the document format; a project
built by an older format (or upgraded from schema v4) is rebuilt in full on first use.

**Context packages** (`bitroot context TASK`) bundle, for one task: top symbols, top
files, memories that match the task, *plus memories anchored to the files found* (the
reason is recorded per memory — "matched the task" or "anchored to …"), and warnings
(never indexed, stale files, memories needing review). They carry pointers — path,
line range, signature, docstring — not file contents, so an agent reads only what it
needs. Output is Markdown for agents or JSON for programs.

## Consequences

- Measured on Plane (4,625 files, 12,246 symbols, Apple Silicon laptop): full index
  including search documents 3.4 s; no-op re-index 0.43 s; forced search-index rebuild
  plus one query 0.78 s; a context package 0.24 s (all wall-clock, including Python
  start-up). These are single-machine observations, not benchmarks.
- Lexical search misses synonyms ("login" does not find `authenticate`) and has no
  notion of call relationships; the relationship graph (not built yet) can add
  graph-proximity as another explainable factor. Embeddings remain an option only if a
  measured evaluation shows lexical + graph ranking is insufficient.
- Scores are comparable only within one search.
