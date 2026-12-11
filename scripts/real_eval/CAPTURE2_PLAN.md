# Second capture evaluation: cheaper capture, on pairs where agents break the rule

Pre-registered 2026-12-10, before any held-out T1, carry or oracle run. ADRs 0075, 0076.

## Question

1. Does capture still work when it costs (almost) nothing? Two designs:
   - **listen** (ADR 0076): the prompt hook files rules the user states; no model call.
   - **ask** (ADR 0075): the Stop hook asks once; the agent replies with LESSON lines.
2. On tasks where agents *without* the memory break the team's rule, does the captured
   memory make the next session follow it? (ADR 0068's held-out set could not answer
   this: cold broke the rule in 3 of 15 runs.)

## Pairs

`pairs_capture2.json`, four new pairs on BlueBottleCap at 5b2bce9 (as ADR 0068), with
checks in `checks_capture2.py` (BD, BE, BG, BY). Each T1 prompt states the rule
while doing a related task; T2 is a later task where the rule applies and is not stated.

**Selection pilot** (development, reported, not scored): cold runs only, 2 reps per
candidate, before freezing. A pair is kept if cold broke its rule in at least one run;
pairs never applicable (n/a in both) are dropped. Selecting on cold makes later cold
runs look worse than the truth (regression to the mean); the pilot rows are reported so
readers can judge, and the pilot runs are not reused as scored runs.

**Pilot result** (cold, 2 reps each; rows in `docs/benchmarks/capture2-pilot.jsonl`):

| Candidate | Cold broke | Kept |
|---|---|---|
| bb2-date (todayStr for day keys) | 2/2 (each wrote its own helper; check refined in the pilot to count that) | yes |
| bb2-events (trackEvent for new features) | 2/2 | yes |
| bb2-protected (PROTECTED_PATHS in middleware.ts) | 1/2 | yes |
| bb2-sentry (Sentry.captureException in API catch blocks) | 2/2 | yes |
| bb2-meta, bb2-storage, bb2-tools, bb2-sitemap | 0/2 each (agents copied the visible pattern) | no |
| bb2-colors | 0/2 (first T2 already existed in the app; replaced, then followed 2/2) | no |

So the kept rules are ones the code does not show clearly; that is the case memory is for,
and it is not a sample of all rules.

## Runs

Same harness as ADRs 0065 and 0068 (pinned Claude Code, sonnet, same tools, budget,
timeout), 3 reps per pair:

- **listen arm**: T1 with `BITROOT_CAPTURE=listen`; then T2 cold, carry, oracle.
- **ask arm**: T1 with `BITROOT_CAPTURE=ask` (reply); then T2 cold, carry, oracle.
- **control**: T1 only, capture off, for the token bars.

A reviewer who approves every suggestion stands in for the person (as before).

## Bars (each arm, held-out pairs, all reps)

1. Captured (an approved T1 memory states the fact, by capture keywords) in >= 50%.
2. The captured memory is in the T2 carry briefing in >= 80% of captured runs.
3. **Prevention:** the rule is broken in carry in fewer runs than in cold, counted over
   applicable runs; reported with counts, not percentages alone.
4. Cost: median T1 input tokens at most +15% over control (listen: expected ~0%).
5. At least half of all T1 suggestions worth approving (keywords, plus hand review).

Oracle (the fact hand-written) bounds what carry can reach. A plain rules file is not
an arm here: ADR 0065 compared that; this run tests capture.

## Not allowed after freezing

Changing pairs, checks, prompts, extractor rules or bars. Fixes go in a new plan.

## Results

See ADR 0076, Results. Raw rows: `docs/benchmarks/capture2-*.jsonl`.
