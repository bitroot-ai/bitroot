# Briefing-only evaluation plan

Written 2026-12-10, before any run. Question: does BitRoot without its MCP server (the
prompt hook's briefing only) cost fewer tokens than BitRoot with it, without more rules
broken or tests failed? Motivation: SAVE_PLAN.md found that BitRoot's first turn is 3.5k
tokens above no rules, mostly its tool list re-sent each turn, and runs take 17 turns
vs 14.

## Design

- **Tasks, rules, checks, prompt, agent:** the 16 import-evaluation tasks, large rule set,
  as frozen in IMPORT_PLAN.md; BitRoot 0.1.0b15 (the wheel in `real_eval_save.py`).
- **Conditions (paired by task and rep, order shuffled with a fixed seed):**
  - `bitroot`: setup's hook and MCP server (today's product);
  - `bitroot-hook`: the same hook, no MCP server.
  CLAUDE.md is imported and excluded from the agent's context in both.
- **Reps:** 3, so 96 runs.

## Measures (decided now)

- **Primary:** total input tokens per run, median of the 48 paired ratios hook / full.
- **Guards:** rules broken (import checks) and runs with failing tests, summed.
- **Also reported:** cost, turns, first-turn tokens.

## Verdict rule

- **Supported:** median ratio at or below 0.85, rules broken no more than 2 above
  `bitroot`, runs with failing tests no more than 1 above. Then briefing-only becomes the
  default setup and the MCP server an opt-in, in a new ADR.
- **Not supported:** anything else; reported as measured, no default changes.

## Pilot first (not scored)

The 4 pilot tasks, 1 rep, both conditions: checks the hook-only runs get the briefing
and no BitRoot tools. Rows: `docs/benchmarks/hookonly-pilot.jsonl`.
