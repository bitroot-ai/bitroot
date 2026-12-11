# ADR 0025: Score file words by rarity, without length normalisation

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

Whole-file search hits (ADR 0015) match a task against every word a file uses, in the
FTS5 `words` column. FTS5's BM25 divides each match by the document's length relative
to the average (b = 0.75, fixed). A file's `words` are its distinct vocabulary, so
large central files — page components, stores, layouts — have long `words` columns
and every match counts for less. On BlueBottleCap, `LandingPage.tsx` (1,242 distinct
words) scored roughly a quarter of a typical file per matched word, and the files a
task most often touches dropped out of the briefing.

Each word appears once in that column (term frequency is always 1), so the length
normalisation is the only thing separating a big file from a small one with the same
matches.

## Decision

File hits are scored as

    relevance = BM25(name, context, body) + Σ IDF(t)   over query terms t in the file's words

with `IDF(t) = ln(1 + (N − n_t + 0.5) / (n_t + 0.5))`, `N` the project's file count
and `n_t` the files whose words use `t` (prefix and stem matched like the search
itself, via FTS5 `words : "t"*`). No length normalisation. The existing multipliers
(query-word coverage, tests, stale parse, recent activity, whole-file x0.5) apply
unchanged. Symbol and memory hits are unchanged.

File candidates are drawn wider (300 instead of 50 by FTS5 rank) so large files the
old rank placed low are still rescored. Rarity, not file size, decides: a large file
that only shares common words with the task gains little.

## Evidence

Replay of real commits (subject as the query, changed code files as the target;
`history_as_of` keeps git activity leak-free). "Files@5": a changed file is among the
top five file hits. "Briefing": anywhere in the default context package.
"Hub commits": commits touching a file in the top 10% by vocabulary size.

| repository | commits | files@5 before → after | briefing before → after | hub commits files@5 |
|---|---|---|---|---|
| BlueBottleCap | 127 | 0.717 → 0.819 | 0.850 → 0.890 | 0.674 → 0.848 (92) |
| Plane | 138 | 0.710 → 0.732 | 0.797 → 0.812 | 0.714 → 0.758 (91) |

The briefing's combined top five (symbols first, then files) was unchanged on Plane
(0.616) and rose on BlueBottleCap (0.740 → 0.756). No measure got worse.

Latency on Plane (8 queries x 3, same machine): file search median 3.17 s before,
3.05 s after; context package 6.69 s before, 6.31 s after. The extra per-term queries
were not measurable against the existing cost. That cost was the recent-activity
query (ADR 0020), fixed the same day: Plane file search 3.05 s → 17 ms, context
package 6.31 s → 63 ms (medians, same queries).

A prototype sweep of the normalisation strength (b from 0.75 to 0) never got worse
as b fell, on either repository, and b = 0 was best on each.

## Consequences

- One extra FTS5 query per query term for file searches; no measurable latency
  change (see Evidence).
- Large data files that share rare words with a task can now rank higher; the
  query-coverage multiplier still limits partial matches.
- No schema change and no re-index: existing indexes already hold the words.
