# ADR 0020: Recent git activity as a ranking signal

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

Search and context packages rank by text relevance (bm25, ADR 0007/0015) plus
structural adjustments. Git history (ADR 0019) is now stored. Files that changed often
lately are more likely to be the ones a new task touches, but that is a statistical
pattern, not a fact about the code, so it must be measured before it is used.

## Decision

Code hits in files touched by recent commits get a multiplicative boost:

    factor = 1 + ACTIVITY_WEIGHT · log1p(n) / log1p(max_n)

where `n` is how many of the newest 300 non-bulk commits (at most 50 files each)
touched the file and `max_n` is the busiest file's count. `ACTIVITY_WEIGHT = 0.5`,
so the busiest file gains at most 50%. Hits that receive it carry the adjustment
"changed in N recent commit(s)", so the reason is visible. Memory-only searches are
not affected. Without git history the factor is 1.

`SearchService.history_as_of(sha)` limits activity to commits older than a given
commit, so evaluation does not see the future. The acceptance test uses it.

## Evidence

Replay of real commits: for each commit, the query is its subject, the target the
code files it changed, and activity is computed as of just before it. Single runs on
one laptop; observations, not benchmarks.

| Repository | Commits | Weight | Top 5 | Top 10 | Recall@10 |
|---|---|---|---|---|---|
| BlueBottleCap-Saas | 127 | 0    | 0.638 | 0.819 | 0.681 |
|                    |     | 0.25 | 0.717 | 0.850 | 0.717 |
|                    |     | 0.5  | 0.740 | 0.866 | 0.736 |
| Plane              | 300 | 0    | 0.373 | 0.530 | 0.394 |
|                    |     | 0.25 | 0.383 | 0.523 | 0.392 |
|                    |     | 0.5  | 0.383 | 0.547 | 0.413 |

0.5 was best or tied on every measure in both repositories; the gain is large on the
smaller, actively developed project and small on Plane.

## Consequences

- Ranking now depends on recent history, so the same query can rank differently after
  new commits. The adjustment text says when this happened.
- Co-change (ADR 0019) is still reported only, not ranked: it lost to a same-directory
  baseline on one of the two repositories.
- The weight is a module constant; setting `activity_weight = 0` on the service turns
  the signal off.

## Amendment (2026-12-04): query cost

On Plane (5,000 commits, 87,442 commit-file rows) the activity query took about 2 s
per search: SQLite drove the join from every commit-file row of the project instead
of from the 300-commit window. The query now fixes the loop order (window outside,
files looked up by primary key) and returns identical results in about 2 ms; the
co-change query had the same flaw and got the same fix (75 ms → under 1 ms). A test
checks the query plans.
