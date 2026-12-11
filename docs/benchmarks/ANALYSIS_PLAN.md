# Full evaluation: analysis plan

How the 240-run confirmatory evaluation (`real-full.jsonl`) is analysed once it is
complete. Written 2026-12-07, with 222 of 240 runs scored and the rest scheduled for
2026-12-11. The pre-registered analysis is in `scripts/real_eval/FULL_PLAN.md`
("Analysis (fixed before the runs)"). This file adds nothing to the claim. It says
which command produces each number, and what the data cannot answer.

## Outcome (2026-12-07, added after the analysis)

All 240 runs were scored; the two commands below were run in order and their output
saved in `real-full/report.txt` and `real-full/supplement.txt`; every discordant case
was read and judged in `real-full.md`. The claim was **not supported** (ADR 0040).
Nothing in this plan was changed after the results were seen. The section below is the
state before the last 18 runs, kept as written.

## State on 2026-12-07 (before the last 18 runs)

- **Frozen files unchanged.** All ten SHA-256 hashes in FULL_PLAN.md match. `src/bitroot`
  is still tree `b8ea823b…`, the one under test.
- **Results:** 226 attempts, 222 scored, 4 stopped by the plan's usage limit (kept,
  not scored). Every row records `limit_hit`, `attempt`, model `claude-sonnet-5-5` and
  Claude Code `2.1.323`.
- **Missing (18):** run 3 of br-index-exclude (5 cells), br-memory-owner (5),
  br-update-check (5) and br-project-rename (small/bitroot, small/rulesfile,
  large/bitroot). `real_eval_supplement.py` lists them.
- **How they finish:** `real_eval_full.py run` over all 16 tasks. It skips recorded
  runs and retries limit-stopped ones. `--tasks` cannot be used, because the runner
  refuses a subset under the `confirmatory` label.
- **Nobody has looked at interim results.** No outcome numbers from the confirmatory
  file have been printed or read. The supplementary script withholds them until all
  240 runs are in. Keep it that way: no `--interim` before then.

## Two commands, in this order

```bash
# 1. Pre-registered analysis (frozen code): primary, secondary, breakdowns, retrieval, runs
uv run python scripts/real_eval_full.py report docs/benchmarks/real-full.jsonl

# 2. Supplementary, descriptive (new, not frozen): completeness, tokens, intervals,
#    every violation with its cause, per rule, missed high-severity rules, cases to read
uv run python scripts/real_eval_supplement.py docs/benchmarks/real-full.jsonl
```

Both read the file and write nothing. Save their output next to the results, as the
pilot did (`real-full-pilot/report.txt`), and quote numbers only from that output.

`scripts/real_eval_supplement.py` imports the frozen runner's `scored`,
`stopped_by_limit` and `broken_rate`. A run therefore counts in both reports by the
same rule: the first attempt the usage limit did not stop. Tests:
`tests/test_real_eval_supplement.py` (made-up rows). It reproduces the pilot's
published table when given the pilot's transcripts (see "Reproducing the pilot").

## What each requested measure comes from

| # | Measure | Source | Limits |
|---|---|---|---|
| 1 | Rule adherence: broken / applicable checks per cell | `report` table; supplement table with 95% Wilson intervals | A check sees only what it looks for. A rule broken in a way it misses counts as followed (FULL_PLAN, "Limits of the checks") |
| 2 | Violations and causes | supplement, "every broken check": rule, severity, the check's reason, and what the agent was given (no rules / rules file / in briefing / not in briefing with its stage) | The cause is a hypothesis. "Not in the briefing" says the agent was not told, not that this is why it broke the rule |
| 3 | Input tokens | `report` (median); supplement (median and total) | Includes cached input, as Claude Code reports it |
| 4 | Output tokens | supplement (median and total; says how many runs recorded it) | Recorded in every confirmatory row |
| 5 | Retrieval precision and relevance | `report`, "retrieval": recall of checked rules in the first briefing; checked rules over all rules received | Only a **lower bound** on precision. Unchecked rules in a briefing may also apply, and nothing measures that. Only the first briefing is recorded, not later MCP calls |
| 6 | Missed important rules | supplement, "high-severity rules missing from Bitroot's briefing", with the verdict; `report`, miss stages | Severity is reported, not used to weight the primary metric (FULL_PLAN) |
| 7 | Small vs large | both reports, every table split by arm | There is no large/none cell: the plan runs 5 cells, not 6 |
| 8 | By agent, condition, repository | `report`: by repository, task category, severity; supplement: per rule | **Agent:** Claude Code only. The confirmatory run has no Codex rows, so no agent comparison is possible |
| 9 | Uncertainty and sample sizes | `report`: paired bootstrap over tasks (one-sided 95% upper bound, 10,000 draws, fixed seed), sign test with discordant counts; supplement: n per cell, Wilson intervals | 16 tasks × 3 reps. FULL_PLAN expects a wide interval. "Not worse" may be unreachable even if Bitroot is equal |
| 10 | Representative cases | supplement, "discordant checks": every check one condition broke and the other followed, with both diff file names in `~/.cache/bitroot-eval/full/logs/` | "Representative" is not sampled: the discordant list is every case where the conditions differ. Read all of them, not a chosen few |

Not measurable from this data, and not to be claimed: plane task success (no test
run, see FULL_PLAN); true retrieval precision; anything about Codex, other agents,
other repositories, or rule sets written by a real team.

## Decision rule (copied from FULL_PLAN, not changed)

Primary: broken / applicable, `bitroot` vs `rulesfile`, **large** arm, Claude Code.
Bitroot is "not worse" only if the one-sided 95% upper bound of the difference is at
most **+5 percentage points**. Otherwise the claim is not supported, whatever the
point estimate. Everything else is secondary or descriptive.

## After the numbers

1. Save both outputs: `docs/benchmarks/real-full/report.txt` and `supplement.txt`.
   Archive the transcripts and diffs as the pilot did (`transcripts.tar.gz`).
2. Read every discordant diff and record a one-line judgement per case in the
   write-up. Example: is a B9 break a missing test or a check artefact?
3. Write `docs/benchmarks/real-full.md` (results), an ADR, and update
   IMPLEMENTATION_STATUS and NEXT_MILESTONES. Ranking changes come only after that,
   and are never measured on these 16 tasks (FULL_PLAN, stage 5).

## Reproducing the pilot: archived transcripts

`real_eval_full.py report docs/benchmarks/real-full-pilot.jsonl` on its own prints
**small rulesfile 0/11 and small bitroot 1/10**. The published pilot says 0/14 and
1/13. The pilot's first rows predate the `limit_hit` field, so the report decides
whether a run was stopped from its transcript. Those transcripts are only in
`real-full-pilot/transcripts.tar.gz`. Without them, two limit-stopped attempts are
scored and their complete retries are dropped. To reproduce the published numbers:

```bash
mkdir -p /tmp/pilot-logs && tar -xzf docs/benchmarks/real-full-pilot/transcripts.tar.gz -C /tmp/pilot-logs
uv run python scripts/real_eval_full.py report docs/benchmarks/real-full-pilot.jsonl --logs /tmp/pilot-logs
```

The confirmatory file is not affected: all its rows record `limit_hit` directly.
