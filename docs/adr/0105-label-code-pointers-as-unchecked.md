# ADR 0105: Label code pointers as unchecked hints

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

QA2-2 (`docs/QA_2026-12-15.md`): for a backend task, every code pointer in the briefing
was a frontend file. Pointers come from word matching. About 27% are right on held-out
commits, and 67% of tasks get at least one right file (ADR 0089).

Four attempts to rank them better missed their held-out bars:

- co-change, ADR 0088;
- dead-code demotion, ADR 0089;
- path words, `scripts/pointer_eval/LAYERS_PLAN.md`;
- a confidence cutoff, `GATE_PLAN.md`.

The briefing still presented the pointers as "Code to look at first", which reads as a
recommendation.

## Decision

- The pointer heading now says what the pointers are: "Code to look at first, matched by
  words, not checked; often wrong, so verify before relying on it (path:line symbol):".
- The opening words stay the same, so evaluation scripts that find the section by them
  keep working.
- The longer heading exposed an off-by-one in the briefing's length budget: the
  contradiction notes were counted without their leading line break. That is fixed.
- Ranking is unchanged.

## Consequences

- About 70 more characters in the first briefing, resent each turn (~18 tokens).
- Whether agents now read fewer wrong files is not measured. Check it in the next agent
  run (the QA archive task, after 2026-12-18).
- QA2-2 stays open. The next candidate signal is the agent's own edits in the session,
  which needs agent runs (SCORECARD step 5).
