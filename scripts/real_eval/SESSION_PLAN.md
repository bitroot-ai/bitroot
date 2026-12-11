# Long sessions: BitRoot, CodeGraphTool, a rules file and plain Claude over four prompts

Date: 2026-12-10. Written before any run.

## Question

The earlier head-to-head (CODEGRAPH_PLAN.md) gave each task its own one-prompt session.
CodeGraphTool is built for long sessions, where an agent keeps exploring one codebase across
many prompts. Over a four-prompt session, how do the conditions compare on tokens and rules?

## Design

- **Sessions.** The import evaluation's 16 frozen tasks (tasks, rules, checks, prompt and
  commits unchanged), chained four at a time in one Claude Code conversation, in file
  order: plane A (first four Plane tasks), plane B (last four), bitroot A, bitroot B.
  Prompt 1 starts the session (`--session-id`), prompts 2-4 continue it (`--resume`).
- **Scoring per prompt.** After each prompt the agent's changes are committed, so each
  prompt is scored on its own diff with the import checks. Setup files (CLAUDE.md,
  .gitignore, .cg-tool) are left out of every diff. Tests run once, after prompt 4.
- **Conditions**, all with the large rule set:
  | Condition | What the agent has |
  |---|---|
  | `none` | nothing |
  | `rulesfile` | the rules in CLAUDE.md |
  | `bitroot` | BitRoot 0.1.0b15 by `bitroot setup`: rules imported, CLAUDE.md excluded, hook and MCP server |
  | `codegraph` | the rules in CLAUDE.md plus CodeGraphTool 3.10.19 by its launcher (`cgt .`) on every prompt |
- **Agent.** Claude Code 2.1.323, Sonnet, tools Read, Edit, Write, Glob, Grep, acceptEdits,
  $2 budget per prompt (as before).
- **Size.** Pilot: plane A, one run per condition (16 prompts), unscored for the verdict.
  Full: 4 sessions x 4 conditions x 3 runs = 48 sessions, 192 prompts; condition order
  shuffled per session and run (seed 20261211). Rows hit by the usage limit are redone.

## Measures

- **Primary, tokens:** input tokens per session (sum of the four prompts), paired by
  session and run. Also per prompt position (1-4), to see whether a condition's cost
  grows or shrinks as the session goes on.
- **Primary, rules:** prompts that broke a rule, per condition.
- Secondary: tests failed after prompt 4, cost, turns, CodeGraphTool launcher time.

## Verdicts, fixed now

- **CodeGraphTool saves tokens in long sessions** if its median paired session ratio against
  `rulesfile` is 0.90 or below, with no more than 2 extra prompts breaking a rule.
- **BitRoot keeps its lead** if its median paired session ratio against `codegraph` is
  0.80 or below and against `rulesfile` 0.90 or below, with no more than 2 extra prompts
  breaking a rule than either.
- Anything else is reported as measured, with no claim. Rows go to
  `docs/benchmarks/session.jsonl` (pilot: `session-pilot.jsonl`).

## Amendment 1 (2026-12-11): second account

The first account hit its weekly limit on 2026-12-10 after 6 complete sessions (24 prompts).
The remaining sessions run on a second account of the same owner, with the same pinned
Claude Code 2.1.323 (re-downloaded after an auto-update removed it; SHA-256 checked
against Anthropic's manifest), model, tasks and conditions. The cut-off CodeGraphTool session
is rerun from prompt 1 as planned; its partial rows are kept in
`~/.cache/bitroot-eval/save/session.jsonl.bak-20261211`.
