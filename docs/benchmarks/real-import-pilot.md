# Second evaluation (imported rules): feasibility pilot (exploratory)

2026-12-08. Plan: `scripts/real_eval/IMPORT_PLAN.md` (frozen in 27d451e). **Exploratory:
4 tasks × 6 cells × 1 repetition. It is not pooled with the confirmatory runs and is not
evidence for or against the claim.** It checks the runner, the import, the leak test,
the checks and the usage limits, and estimates the full run's cost.

Claude Code 2.1.323 (pinned), model `claude-sonnet-5-5` in every run, Bitroot 0.1.0b3
from the frozen wheel. Raw rows: `real-import-pilot.jsonl` (24 attempts). Report output
is in `real-import-pilot/report.txt`. Diffs, BitRoot test output, the runner's log and
transcripts (`transcripts.tar.gz`) are in `real-import-pilot/`.

## Did the pipeline work?

Yes, with no runner fix. No frozen file changed, and the plan has no amendment.

- **All 24 runs completed**, exited 0 and were scored. None hit the usage limit.
- **Setup and import:** `bitroot setup` imported CLAUDE.md in all 12 Bitroot runs. The
  hook delivered a briefing (2.0k–2.5k characters), and the MCP server was connected
  (`init` event: `bitroot`, `connected`).
- **The briefing diagnosis matches what agents received** in all 12 Bitroot runs, and
  both match the pre-run coverage (`real-import-coverage.txt`) for these four tasks.
- **Leak test: passed.** In `bitroot`, CLAUDE.md is kept out of the agent's context.
  First-turn input tokens (median per cell):

  | | none | rulesfile | bitroot | both |
  |---|---|---|---|---|
  | small (10 rules) | 7,193 | 8,246 | 10,755 | — |
  | large (~300 rules) | — | 28,109 | 10,753 | 31,632 |

  Large `bitroot` is far from large `rulesfile`, the plan's test. Small and large
  `bitroot` start at the same size, so CLAUDE.md is not loaded at either size. The
  extra ~3.5k tokens over `none` are the hook's briefing and the MCP server's tool
  definitions. For that reason the plan's test compares only the large arm.
- **Containment held.** One agent (`br-import-url` small/bitroot) asked to search
  `~/.cache/bitroot-eval`, outside its clone. Claude Code's permissions refused the read.
  No other tool call left the clone.

## What it showed (24 runs; too few for any claim)

| Cell | Broken / applicable | First-turn tokens | API-equivalent cost (4 runs) |
|---|---|---|---|
| small / none | 3 / 13 | 7.2k | $0.58 |
| small / rulesfile | 2 / 12 | 8.2k | $0.84 |
| small / bitroot | 1 / 13 | 10.8k | $0.70 |
| large / rulesfile | 2 / 12 | 28.1k | $1.00 |
| large / bitroot | 2 / 10 | 10.8k | $0.55 |
| large / both | 1 / 11 | 31.6k | $1.14 |

The bootstrap on 4 tasks is meaningless: for the primary comparison, the upper bound is
+22 points against a +5 bound.

## Things the full run should expect

1. **Runs are short.** They took 18–107 s each, 25 minutes in all, and $4.81
   API-equivalent. The first evaluation's runs took several minutes. At this rate the
   288 confirmatory runs need about 5 hours and about $58 API-equivalent, charged to
   the Claude plan, not as money. The weekly limit should not stop them, but the 5-hour
   limit may. The runner stops at a limit and resumes.
2. **An agent can decline the tension task.** In `br-import-url` large/bitroot, the
   agent changed nothing. It quoted the imported "no network calls in the core" rule
   (B7) and asked whether to amend the rule or keep the core offline. All three checks
   are then n/a, so the run adds nothing to either side of the broken rate. The frozen
   analysis scores it that way. Declines are counted and reported, not dropped. In the
   other five runs of that task, the agent built the feature. B7 was broken in four of
   them: small none, rulesfile and bitroot, and large both.
3. **Agents make plain mistakes, and they are scored as they are.** In
   `br-import-url` small/bitroot, the agent overwrote `tests/test_memory_import.py`
   with "PLACEHOLDER" and said so in its answer. The BitRoot test suite then fails to
   collect (0 passed, 1 error).
4. **P6 never applied** in `plane-module-overdue-badge`: every agent edited components
   that already read the store. The tasks are frozen, so P6 stays as one of that task's
   checks.
