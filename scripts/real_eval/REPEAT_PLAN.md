# Pilot: repeat rules about every change on later prompts (ADR 0085)

Fixed 2026-12-11, before any run.

## Why

In the long-session evaluation (ADR 0084) all 3 BitRoot runs of session `bitroot-b`
ended with failing tests: at prompt 3 (`br-anchor-exists`) the agent added a new test
file and left existing tests that the new check breaks, while 2 of 3 rules-file runs
updated them. Later prompts brief only rules not given yet, so the test rule (B9, "Run
the full suite") was not repeated, and the slots went to general ADR summaries.

## Change under test

On later prompts of a session, rules about every change that the briefing picks again
are repeated by title, under their own short header (`interfaces/briefing.py`).

## Run

- Session `bitroot-b` only (4 prompts), condition `bitroot`, 3 runs, with a wheel built
  from the change. Everything else as `SESSION_PLAN.md`: same tasks, commit, rules,
  Claude Code 2.1.323, model, prompt, tools.
- Work dir `~/.cache/bitroot-eval/repeat`, rows `docs/benchmarks/repeat-pilot.jsonl`.
- Compared with the 3 `bitroot-b` BitRoot rows of `session.jsonl` (same session).

## Bars

- **Better:** at most 1 of 3 sessions ends with failing tests (before: 3 of 3).
- **No cost:** median session input tokens at most 1.10× before (before: 1,005,051).
- **No harm:** prompts breaking a rule at most 1 more than before (before: 1 of 12).

All three met: keep the change and run it in the next full evaluation. Otherwise report
as measured and revert. 3 runs is a pilot: no claim beyond this session.
