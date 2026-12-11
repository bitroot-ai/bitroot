# Multi-session memory evaluation: results

Pre-registered in `scripts/real_eval/MEMORY_PLAN.md` (frozen in `bbdde8d`). Claude Code
2.1.323, sonnet, BitRoot 0.1.0b10 wheel pinned by SHA-256. 10 task pairs (5 on BitRoot,
5 on Plane) × 3 repetitions × 4 runs = 120 scored runs, 2026-12-09. One run stopped by
the usage limit was rerun and kept with `limit_hit`, as planned. Raw rows:
`real-memory.jsonl`; report: `real-memory-report.txt`.

The question: does a fact an agent learns in task 1 reach task 2 through BitRoot's
memory, and does it help there?

## Result in one line

**Nothing carried over: in 30 runs of task 1 the agent never suggested a memory.** The
primary claim (less rediscovery in task 2) is therefore **not supported**. When the
right memory was given by hand (the oracle run), it was briefed in 27 of 30 runs and
the agent broke the checked rule in 3 runs, against 9 with no memory.

## Capture (task 1)

| Measure | Result |
|---|---|
| Runs that suggested the fact | **0 of 30** |
| `record_engineering_memory` calls | 0 in every run |
| Suggestions approved, with evidence or anchors | 0 of 0 |

Task 1's prompt does not ask the agent to save anything (the owner chose a realistic
prompt). With the suggestion tool offered by default (ADR 0059) and the capture line
in the first briefing (ADR 0060), Claude Code still never used it. Because nothing was
captured, every T2-carry run had the same memories as T2-cold, so carry against cold
measures run-to-run variation only.

## Task 2

| Run | Runs | Check followed / broken / n/a | Median Read+Grep+Glob before first edit | Median input |
|---|---|---|---|---|
| cold (no memory) | 30 | 7 / 9 / 14 | 4 | 64k |
| carry (task 1's memories) | 30 | 10 / 6 / 14 | 5 | 75k |
| oracle (the right memory, hand-written) | 30 | 15 / 3 / 12 | 5 | 74k |

- **Primary, rediscovery (carry vs cold):** lower in 4 of 10 pairs, higher in 4,
  p = 1.00. **Not supported.**
- **Input tokens, carry vs cold:** lower in 4 of 10 pairs, p = 0.75. The runner's
  "net saving" line (+16k per task) is not meaningful here: no memory was carried, so it
  is noise between identical conditions.
- **Ceiling, oracle vs cold:** the rule was broken in 3 of 18 checked oracle runs,
  against 9 of 16 cold. Not pre-registered as a test, and small, but in the same
  direction as the core-tools evaluation: a relevant rule in the briefing is followed.
  Oracle used more input than cold in 7 of 10 pairs (p = 0.34).
- **Exploration did not fall even with the oracle memory** (lower in 3, higher in 4 of
  10 pairs). A briefed fact changed what the agent wrote, not how much it read first.

Checked rule, followed / broken per pair:

| Pair | Cold | Carry | Oracle |
|---|---|---|---|
| br-errors | 0/2 | 2/0 | 2/0 |
| br-events | 2/0 | 2/0 | 2/0 |
| br-offline | 0/2 | 0/2 | 0/2 |
| br-tests | 0/2 | 0/2 | 1/1 |
| br-time | 1/1 | 2/0 | 2/0 |
| plane-activity | 0/2 | 0/2 | 2/0 |
| plane-api-layer | 0/0 | 0/0 | 0/0 |
| plane-i18n | 0/0 | 0/0 | 2/0 |
| plane-membership | 2/0 | 2/0 | 2/0 |
| plane-permissions | 2/0 | 2/0 | 2/0 |

The carry–cold differences (br-errors, br-time) come from identical conditions and
show how much a single pair can swing between runs.

## Retrieval

- Carried memory in the briefing: 0 of 30 (none existed).
- Oracle memory in the briefing: **27 of 30**. The 3 misses are all br-offline, on
  BitRoot's own tree, where 36 imported ADRs filled the 8 rule slots ahead of the
  relevant constraint. Those runs broke the rule. This is scorecard problem 2.
- Knowledge Reuse Rate (audit section 11): undefined, 0 memories approved.

## What this means

1. **Capture is the gap.** Offering a suggestion tool and a one-line prompt is not
   enough for Claude Code to save what it learns. Self-learning stays at 2/10 on the
   scorecard.
2. **A memory that reaches the briefing is mostly followed.** The value is in the
   memory, once it exists.
3. **Ranking can hide the right memory** on repositories with many imported ADRs.

Next steps, in the audit's order: release b10, then testers (E1–E7). Capture and
ranking work (scorecard steps 3–4) comes after, each with its own pre-registered
evaluation.
