# Long sessions, BitRoot 0.1.0b20 against CodeGraphTool

Fixed 2026-12-12, before any run.

## Why

The long-session evaluation (`SESSION_PLAN.md`, ADR 0084) used BitRoot 0.1.0b15. Since
then b16–b20 changed setup, error handling, history masking and ranking (ADR 0087).
The owner asked whether BitRoot is now better than CodeGraphTool.

## Run

- Same 4 sessions, tasks, rules, prompt, tools, Claude Code 2.1.323 and model as
  `SESSION_PLAN.md`. Two conditions only: `bitroot` (0.1.0b20, the wheel the site
  serves) and `codegraph` (the same CodeGraphTool install), both run fresh, 3 runs each:
  24 sessions, 96 prompts. Order shuffled per session and run (seed 20261212).
- Session names prefixed `h20-` so no earlier log is overwritten.
- Work dir `~/.cache/bitroot-eval/h2h20`; rows `docs/benchmarks/h2h20.jsonl`.
- Rows cut by a usage limit are dropped and the session rerun from prompt 1.

## Measures

As `SESSION_PLAN.md`: input tokens per session (paired by session and run), prompts
that broke a rule; secondary: sessions ending with failing tests (BitRoot repo), cost.

## Verdicts

- **BitRoot is better:** median paired session ratio BitRoot/CodeGraphTool ≤ 0.80 **and**
  no more prompts breaking a rule than CodeGraphTool.
- **BitRoot keeps its lead** (the earlier bar): ratio ≤ 0.80 and at most 2 more prompts
  breaking a rule than CodeGraphTool.
- Otherwise: reported as measured, no claim. 12 sessions per condition is small; a
  difference of one or two prompts is within noise.

## Outcome

Not run (2026-12-12): the owner chose to build the learning loop first. b20 changed
nothing these English test repos exercise, so the result would likely repeat ADR 0084.
