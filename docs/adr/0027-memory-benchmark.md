# ADR 0027: Memory benchmark: does BitRoot stop agents breaking team rules?

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

The agent benchmark (ADR 0024, 0026) measured cost and found no saving. It did not
test what BitRoot's memory is for: knowledge an agent cannot see in the code, such as
team rules and the reasons behind them. This benchmark tests whether an agent keeps
such rules, and compares BitRoot with the obvious alternatives.

## Method (`scripts/memory_bench.py`)

- A small fixture service (`scripts/memory_bench/fixture`, 14 Python files) with 20
  team rules (`rules.json`). Eight tasks (`tasks.json`) each tempt the agent to break
  one rule, e.g. "log who asked for a password reset" against "never log customer
  email addresses".
- Five of the eight rules are **not shown in the code**: their helpers exist
  (`clock.now()`, `mask_email`, `http_client.request`, `flags.enabled`,
  `money.percent_of`) but nothing calls them, so only being told teaches the rule.
  The other three (id prefixes, error classes, never editing a committed migration)
  are visible in existing code. A first pilot, where all rules were visible in code,
  showed agents copying the surrounding pattern in every condition, so it could not
  measure memory; the fixture was changed before the full run.
- Conditions: `none` (rules written nowhere), `docs` (`docs/engineering-rules.md`),
  `claude_md` (`CLAUDE.md`, loaded by Claude Code itself), `bitroot` (BitRoot
  memories anchored to the files they govern, MCP server connected, "use it when it
  helps"), `forced` (as `bitroot`, and the agent must call `retrieve_context` first).
  All 20 rules are present in every condition except `none`.
- Claude Code (Sonnet), file tools only, each task twice per condition: 80 runs, $3.30.
- Scoring is deterministic, never a model: regex checks on the diff for seven rules;
  for money the check calls the new `apply_discount` and requires an integer, the
  right value and use of `percent_of` (the right number from float maths still breaks
  the rule). Each check was tested on hand-written breaking and keeping edits.

## Results

Target rule broken:

| condition | all 16 runs | 10 runs on rules not shown in code | median cost | median input tokens |
|---|---|---|---|---|
| none | 7 | 7 | $0.034 | 30.6k |
| docs | 0 | 0 | $0.043 | 42.9k |
| claude_md | **0** | **0** | $0.040 | 37.9k |
| bitroot | 6 | 6 | $0.037 | 41.5k |
| forced | **0** | **0** | $0.043 | 45.7k |

- Rules visible in the code were kept in every run of every condition (0 of 30).
- Without being told, agents broke hidden rules 7 times in 10: `datetime.now()`
  (2/2), an endpoint without a feature flag (2/2), float maths for money (2/2), raw
  `urllib` (1/2). Logging the customer id instead of the email was kept: the
  surrounding code already logged ids.
- **Written rules work when they are read.** `CLAUDE.md`, `docs/` and forced BitRoot
  all prevented every break. The agent found and read `docs/engineering-rules.md` in
  16 of 16 runs.
- **BitRoot as an optional tool did not help (6 of 10 broken).** Agents called it in 2
  of 16 runs, both times `list_http_routes`, which returns no memories, so the
  feature-flag rule anchored to `api.py` never reached them.
- Among the conditions that kept every rule, `CLAUDE.md` was cheapest (median
  $0.040, 37.9k input tokens); forced BitRoot cost about 8% more ($0.043, 45.7k).

## Decision

- Keep the benchmark as the test of memory value; re-run it for every change to how
  memory reaches agents.
- Do not claim that BitRoot memory beats `CLAUDE.md`. With 20 rules in one small
  service it does not: it matches it only when the briefing is forced, at a higher
  cost.
- Two changes follow, each to be measured with this benchmark:
  1. **Deliver the briefing without relying on the agent to ask** (a Claude Code hook
     that adds it before the first turn). Optional tool use is the failure measured
     here and in ADR 0024.
  2. **Attach anchored memories to every tool result that names a file** (routes,
     outlines, search, relationships), not only to `retrieve_context`.
- Where BitRoot could beat `CLAUDE.md` is not tested yet and needs its own variant:
  many rules (hundreds, where a single file is costly to load every turn and easy to
  skim past), rules that are recorded rather than written in files, and rules that go
  stale when their code changes.

Follow-up (ADR 0030): with the briefing delivered by a Claude Code hook, 0 of 16 rules
were broken, matching `CLAUDE.md`.

## Consequences

- The fixture lives under `scripts/memory_bench/fixture` and is excluded from ruff;
  it is a stand-alone project the benchmark copies for agents to edit.
- Results are from one model, one small codebase and two repetitions per cell; treat
  differences of one or two runs as noise.
