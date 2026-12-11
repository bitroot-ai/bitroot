# 0085 Repeat rules about every change on later prompts, by title

Date: 2026-12-11
Status: rejected (pilot `scripts/real_eval/REPEAT_PLAN.md` missed 2 of 3 bars; reverted)

## Context

Later prompts of a session brief only rules not given yet (ADR 0030), so follow-ups
cost almost nothing. In the long-session evaluation (ADR 0084) all 3 BitRoot runs of
session `bitroot-b` ended with failing tests: at prompt 3 the agent added a new test
file and left existing tests that its change broke. The test rule ("Run the full
suite") had been given at prompt 1 and was not repeated; the prompt's briefing was
general ADR summaries. A rules file keeps every rule in view on every prompt.

## Decision

On later prompts, rules about every change (ADR 0041, 0047: tests, changelog, review)
that the briefing picks again are named once more by title, at most 3, under "still
applies to every change (given earlier)". Rules on code are not repeated.

## Consequences

- A few title lines more on later prompts; bodies are not repeated.
- Agents are reminded of process rules when a later task needs them.
- If the pilot misses a bar, this is reverted and the result recorded.

## Result (2026-12-11)

The reminder reached the agent at prompt 3 in all 3 runs (`docs/benchmarks/repeat-pilot.jsonl`).
Sessions ending with failing tests stayed 3 of 3 (bar ≤1); median session tokens rose
to 1,148,061 from 1,005,051 (1.14×, bar ≤1.10); broken prompts 2 of 12 vs 1 (bar met).
Only 1 of 3 runs updated the old tests the change breaks. Repeating the rule's title
did not change what agents did, so the code change is reverted. The likelier cause is
that agents in this evaluation cannot run tests (no shell), so they miss tests broken
elsewhere; a rule reminder does not fix that.
