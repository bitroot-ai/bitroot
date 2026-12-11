# ADR 0057: A smaller tool set for agents the hook already briefs

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

In ADR 0050's evaluation, at 10 rules, BitRoot used a median of 147k input tokens.
That is fewer than the rules file (162k), but 43k more than no rules at all (104k).
`docs/benchmarks/real-import.jsonl` shows where the difference comes from:

- The first turn was 10.7k tokens against 7.2k with no rules, about 3.5k more. Every
  later turn carries that context again, over about 17 turns.
- Some of the rest is the agent doing what the rules ask, such as writing tests: 17
  turns against 14 with no rules, and 18.5 with the rules file.

Measured on 0.1.0b8, the fixed part sent on every turn was:

- MCP tool definitions: about 8,240 characters (about 2,060 tokens) for 12 tools with
  `--all-projects`, and about 1,650 tokens for 11 tools without it;
- the briefing: about 2,400 characters (about 600 tokens) on excalidraw;
- the server instructions: 830 characters (about 200 tokens).

The tool definitions are the largest part. The hook already gives the agent what
`retrieve_context` would return, and in the evaluation Claude Code called BitRoot's
tools 3 times in 144 runs.

## Decision

- `bitroot mcp --core-tools` offers six read tools: `retrieve_context`,
  `retrieve_memory`, `search_code`, `get_relationships`, `analyze_change_impact`, and
  `list_projects` with `--all-projects`. The opt-in write tools are unaffected.
- Setup passes `--core-tools` for the agents a hook briefs: Claude Code, Codex, Gemini
  CLI, the Copilot CLI and Cursor.
- Windsurf and OpenCode have no hook that can add context (ADR 0056), so they keep
  every tool.
- Setup run again upgrades existing entries in place.
- The briefing and the server instructions are unchanged. Cutting the briefing would
  risk the rule-following it exists for, which ADR 0050 measured.

## Consequences

- Tool definitions shrink from about 2,060 tokens to about 1,140 with
  `--all-projects`, about 45% smaller, on every turn.
- Over the evaluation's median of 17 turns, that is roughly 15k input tokens per task,
  most of them cached. This is an estimate, not a measurement.
- No token or cost claim changes until an evaluation measures it.
- Tools left out of the core set are still served without `--core-tools`, for example
  in the `--agent print` settings for other MCP clients.
- A live Copilot CLI run listed the six tools and called `retrieve_context`.
- The frozen evaluations do not change: `real_eval_import.py` pins 0.1.0b3, and the
  other scripts write their own server arguments.

## Measured result (2026-12-09)

The pre-registered evaluation (`docs/benchmarks/real-tools.md`) does not support a
token saving: core was lower in 7 of 16 tasks (p = 0.80), +8.4% total median input
tokens and +3.7% cost, with more turns per run (19.5 against 17). First-turn input fell
in all 16 tasks (−8.8%, p < 0.001), so the per-turn cut is real but too small to show
against the agent's own variation. Rules broken: 9/171 against 7/165. The decision
stands, since the smaller set costs nothing measurable, but no token or cost saving is
claimed.
