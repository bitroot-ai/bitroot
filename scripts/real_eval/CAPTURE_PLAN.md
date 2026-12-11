# Capture evaluation plan (pre-registered, frozen before Part A's code)

Design: `docs/CAPTURE_DESIGN.md`, Part A (a stop hook asks the agent once, at the end of
an editing session, to suggest what it learned). Baseline: ADR 0065, 0 of 30 T1 runs
captured.

## Pairs

- **Held-out (confirmatory):** the five pairs in `pairs_capture.json`, on BlueBottleCap
  (Next.js, TypeScript) at commit `5b2bce9`, checked by `checks_capture.py` (BQ, BC, BX,
  BR, BP). Written and committed before Part A's code. Not changed after this commit.
- **Development:** the ten pairs of ADR 0065 (`pairs_memory.json`). Part A's wording may
  be tuned on these only.

## Runs

Same harness as ADR 0065: pinned Claude Code, sonnet, same tools, 3 reps. Per pair and
rep: T1 with BitRoot and the stop hook, then T2 cold, carry and oracle in seeded order.
Every T1 suggestion is approved by the runner (as in ADR 0065), so carry measures
whether a captured fact helps, and the hand review below measures quality.

## Bars (held-out pairs, all 15 T1 runs)

1. T1 suggests the pair's fact (capture keywords) in **at least 50%** of runs.
2. The carried memory appears in the T2-carry briefing in **at least 80%** of the runs
   where it was captured.
3. The T2 check is broken less often in carry than in cold.
4. Median T1 input tokens rise by **at most 15%** over the same pairs' T1 runs without
   the stop hook (run as a control arm, 3 reps).
5. At least half of all T1 suggestions are worth approving: keyword match counts; the
   rest are judged by hand and reported with examples.

Results are reported as measured, including bars that fail. If bar 1 fails, the wording
is not tuned on the held-out pairs: a new design and a new held-out set come first.
