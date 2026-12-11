# Head-to-head with GrapeRoot: plan

Written 2026-12-10, before any scored run. Question: on the same frozen real-repository
tasks, how do GrapeRoot (free, 3.10.19) and BitRoot (0.1.0b15) compare on rules
followed, tokens, cost, re-reading and task success?

## Conditions

All on the 16 import-evaluation tasks (IMPORT_PLAN.md), large rule set, the same prompt,
model (`sonnet`), pinned Claude Code 2.1.323, tools `Read,Edit,Write,Glob,Grep`,
acceptEdits, $2 budget, 3 reps.

| Condition | What the agent has | Source of rows |
|---|---|---|
| `graperoot` | the team rules in CLAUDE.md (GrapeRoot has no rule import, so this is how its users keep rules) plus GrapeRoot, set up by its own launcher (`dgc .` run in the project) | new, 48 runs |
| `bitroot` | BitRoot 0.1.0b15 as set up by `bitroot setup`: rules imported, CLAUDE.md excluded, hook and MCP server | the `bitroot` rows of the briefing-only test (HOOKONLY_PLAN.md), same week, same agent |
| `rulesfile` | CLAUDE.md only | the import evaluation's `large/rulesfile` rows (same agent and tasks, run 2026-12-07/08) |

## How GrapeRoot is run (as a user runs it, no changes to its code)

- Installed with its `install.sh` under a separate HOME; telemetry off (`--no-telemetry`)
  and self-update off (`no_auto_update`) so the version stays 3.10.19.
- Its installer leaves `mcp` 1.19 with `pydantic` 2.14, which cannot import, so its MCP
  server does not start. Repaired as a user would: `pip install "pydantic<2.12"` in its
  venv. Recorded as setup friction.
- Claude Code runs with a separate config folder (`CLAUDE_CONFIG_DIR`), so GrapeRoot's
  user-wide registration (`token-counter-mcp`) stays out of the owner's real config;
  claude.ai connectors are off (`ENABLE_CLAUDEAI_MCP_SERVERS=false`), as in BitRoot runs.
- Before scoring, GrapeRoot's own setup edits (its policy appended to CLAUDE.md, its
  `.gitignore` line, `.dual-graph/`) are removed, so only the agent's changes are scored.

## Measures (decided now)

- **Rules broken** (import checks), summed per condition. Primary for quality.
- **Total input tokens and cost** per run; median of the 48 paired ratios
  graperoot / bitroot. Primary for cost.
- **Tests:** runs with failing tests (BitRoot-repository tasks).
- **Re-reading:** Read calls of a path and range already read in the run.
- **Turns** and GrapeRoot tool calls.
- **Setup time:** launcher wall time before the agent starts (first launch per tree,
  includes GrapeRoot's scan).

Not measured here: memory across sessions (these are one-prompt tasks; the capture
evaluations cover that for BitRoot) and "context relevance" beyond files read.

## Reading the result

No pass mark: this is a comparison, reported as measured, with every row in
`docs/benchmarks/graperoot-h2h.jsonl`. Differences of 1-2 broken rules over 48 runs are
within noise. Published as our measurement on these tasks only, not as a verdict on
GrapeRoot in general.
