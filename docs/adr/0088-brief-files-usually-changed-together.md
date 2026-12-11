# 0088 Brief the files usually changed together with the task's main file

Date: 2026-12-12
Status: rejected (pilot bars missed, 2026-12-12; code reverted)

## Context

Agents change one file and leave others that must change with it: in the long-session
evaluation (ADR 0084) all 3 BitRoot runs of session `bitroot-b` left existing tests
broken by their change. A project's git history already says which files move
together, and BitRoot stores it (ADR 0019), but only `bitroot log` shows it. This is
the first learning loop chosen by the owner: knowledge learned from the project's own
work, without a model and without anyone stating it.

## Decision

- When a briefing has a main file (its first code pointer), add one line naming up to 4
  files committed with it, at least twice, that still exist, ranked by shared commits
  over the commits of either file (Jaccard), so files changed in most commits (README,
  a central module) do not crowd out specific links.
- Once per file per session: later prompts add it only for a new main file.
- Labelled as git history, with "If your change affects them, update them too": a
  pattern, not a dependency.

## Consequences

- About 200 characters more when the main file has history; nothing without git.
- Commits of more than 50 files are ignored (ADR 0019), so bulk edits do not count.
- Offline replay of session `bitroot-b`: prompt 2 names `tests/test_memory.py` with
  `services/memory.py`; prompt 3 does not name the other three test files its change
  breaks, so the effect may be partial.

## Result

Pilot (`scripts/real_eval/COCHANGE_PLAN.md`, session `bitroot-b`, 3 runs, rows
`docs/benchmarks/cochange-pilot.jsonl`): sessions ending with failing tests 3/3 → 2/3
(bar ≤ 1: missed); median tokens 1,005,051 → 920,332 (bar ≤ 1.10×: met); prompts that
broke a rule 1/12 → 4/12 (bar ≤ +1: missed). B9 (tests for each change) broke on
prompt 3 in all three runs: naming co-changed files did not make agents update the
existing tests. Code reverted.
