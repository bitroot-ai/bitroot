# Full evaluation: feasibility pilot (exploratory)

2026-12-05. Plan: `scripts/real_eval/FULL_PLAN.md` (frozen in 0e6cc6b, two runner
amendments). **Exploratory: 4 tasks × 5 cells × 1 repetition. Not pooled with the
confirmatory runs and not evidence for or against the claim.** Its purpose is to show
that the runner, the checks and the logging work, and what the full run will cost.

Claude Code 2.1.323 (pinned), model `claude-sonnet-5-5` in every run. Raw rows:
`real-full-pilot.jsonl` (22 attempts); report output `real-full-pilot/report.txt`;
diffs, BitRoot test output, transcripts (`transcripts.tar.gz`) and the runner's logs in
`real-full-pilot/`.

## Did the pipeline work?

Yes, after two runner fixes, both recorded as amendments in FULL_PLAN.md with new hashes.
Neither changes a rule, task, check or the ranking.

1. **Plane ignores `CLAUDE.md`** (`.gitignore` line 104), so the runner could not
   commit the rules file and stopped at run 3. Fixed with `git add -f`.
2. **The Claude plan's 5-hour usage limit** stopped runs 19 and 20 (HTTP 429). Both
   attempts are kept in the file. The runner now retries a run stopped by the limit,
   stops itself at a limit, and the report scores the first attempt the limit did not
   stop. Any other failure is still scored.

Every scored run exited 0. Each row has the model id and version, the briefing
received, the miss stage for each checked rule, tool calls, tokens, and for BitRoot the
test suite in the clone (green in all 10 BitRoot runs). The diagnostic agrees with the
briefing the agents actually received: recall was 8/15 (small) and 2/15 (large), the
same rules as the pre-run coverage measurement for these four tasks.

## What it showed (20 scored runs; too few for any claim)

| Cell | Broken / applicable | Median input tokens | API-equivalent cost |
|---|---|---|---|
| small / none | 2 / 13 | 137.5k | $0.44 |
| small / rulesfile | 0 / 14 | 130.5k | $0.54 |
| small / bitroot | 1 / 13 | 105.5k | $0.45 |
| large / rulesfile | 0 / 14 | 250.1k | $0.79 |
| large / bitroot | 2 / 14 | 116.5k | $0.44 |

- The broken checks were all on BitRoot tasks. **B9** (add tests) was broken in
  br-memory-cap with no rules, small Bitroot and large Bitroot. **B7** (no network
  calls) was broken in br-update-check with no rules and large Bitroot. The rules file
  broke nothing at either size.
- Every Bitroot break was a rule **missing from its briefing**: B9 was never a
  candidate, and B7 at ~300 rules was cut by the per-file cap. When B7 was in the
  briefing (small arm), it was followed.
- **No Bitroot run called the MCP server** (0 calls in 8 runs), so in practice
  condition C is the prompt briefing alone. A rule the briefing misses is not recovered
  later.
- **Tokens:** at ~300 rules the rules file roughly doubled median input tokens (250k vs
  117k for Bitroot). At 10 rules the difference was small (131k vs 105k).
- **Plane:** 0 broken in all 10 runs, including with no rules. These two plane tasks
  did not tell the conditions apart, because the agent followed plane's conventions
  from the code around it. The confirmatory set has 8 plane tasks, and the tasks are
  not changed after seeing results.

The report's bootstrap and sign-test lines are printed for completeness. With 4 tasks
and 1 repetition they mean nothing, and no conclusion is drawn from them.

## What this means for the full run

- **Usage:** these 20 runs (about 15 minutes of agent time), after the session's
  earlier work, reached the 5-hour plan limit. 240 runs will take many limit windows,
  roughly 2–4 days of resumed runs. The runner now resumes cleanly.
- **Expectation, written down before the confirmatory runs:** at ~300 rules Bitroot's
  first briefing holds 11 of the 58 checked rules (FULL_PLAN coverage table), and the
  agent does not query the MCP server for more. The pre-registered "not worse than the
  rules file" claim is therefore likely to fail in the large arm. The confirmatory run
  will measure it. Ranking is not changed before then (Stage 5).
- Nothing in the pilot calls for a change to tasks, checks or rules.
