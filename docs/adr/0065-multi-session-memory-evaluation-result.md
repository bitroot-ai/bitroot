# ADR 0065: The multi-session memory evaluation found no capture

- **Status:** Accepted (measurement; no product change)
- **Date:** 2026-12-09

## Context

The engineering memory audit asked whether a fact an agent learns in one task reaches
the next task through BitRoot. `scripts/real_eval/MEMORY_PLAN.md` pre-registered a
test (frozen in `bbdde8d`): 10 task pairs, 3 repetitions, task 1 then task 2 cold,
carry (task 1's approved suggestions loaded) and oracle (the right memory written by
hand). Primary measure: exploration before the first edit in task 2, carry against
cold, sign test over pairs.

## Decision

Record the result as measured (`docs/benchmarks/real-memory.md`):

- Task 1 suggested a memory in **0 of 30** runs, so nothing was carried. The primary
  claim is not supported (4 lower, 4 higher of 10 pairs, p = 1.00).
- The hand-written memory was briefed in 27 of 30 runs; the checked rule was broken in
  3 of 18 checked oracle runs against 9 of 16 cold.
- All 3 oracle misses were on BitRoot's own tree, where imported ADRs crowded the
  relevant rule out of the briefing.

No product change is made on this evidence alone. The scorecard keeps self-learning at
2/10. Capture and briefing ranking are the next design problems, after b10 and the
tester phase.

## Consequences

- The site and README must not claim that BitRoot learns from every task.
- A capture design needs its own pre-registered evaluation, with this one as the
  baseline (0 of 30).
