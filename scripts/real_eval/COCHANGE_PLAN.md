# Pilot: brief files that usually change together (ADR 0088)

Fixed 2026-12-12, before the code.

## Why

In the long-session evaluation (ADR 0084) all 3 BitRoot runs of session `bitroot-b`
ended with failing tests: at prompt 3 (`br-anchor-exists`) the change to
`services/memory.py` broke tests in `test_api.py`, `test_mcp.py`, `test_memory.py` and
`test_memory_review.py`, which the agent never opened. Repeating the test rule did not
help (ADR 0085). Git history at the task's commit (`6d53c52`) shows `memory.py`
committed together with `test_api.py`, `test_mcp.py` and `test_memory.py` (2 of its 6
commits each). BitRoot already computes this (ADR 0019) but never briefs it.

## Change under test

When the briefing's code pointers name a file, BitRoot adds one line naming the files
most often committed with it (git history, at least 2 shared commits), on the first
prompt and on later prompts whose top file is new to the session.

## Run

Exactly as `REPEAT_PLAN.md`: session `bitroot-b`, condition `bitroot`, 3 runs, a wheel
built from the change, same tasks, commit, rules, Claude Code 2.1.323, model, prompt
and tools. Work dir `~/.cache/bitroot-eval/cochange`; rows
`docs/benchmarks/cochange-pilot.jsonl`. Compared with the 3 `bitroot-b` BitRoot rows of
`session.jsonl`.

## Bars (as REPEAT_PLAN.md)

- **Better:** at most 1 of 3 sessions ends with failing tests (before: 3 of 3).
- **No cost:** median session input tokens at most 1.10× before (1,005,051).
- **No harm:** prompts breaking a rule at most 1 more than before (1 of 12).

All met: keep it and run it in the next full evaluation. Otherwise report as measured
and revert. 3 runs is a pilot: no claim beyond this session.

## Outcome (2026-12-12): not met, reverted

Failing tests 2/3 (bar ≤ 1), broken prompts 4/12 (bar ≤ 2), tokens 0.92× (met). See
ADR 0088's Result.
