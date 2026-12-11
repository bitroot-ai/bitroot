# 0084 Long-session evaluation: BitRoot's lead is not supported by the plan's bars

Date: 2026-12-11
Status: accepted (a measured result; no product change)

## Context

The one-prompt head-to-head (2026-12-10) found BitRoot used far fewer tokens than
CodeGraphTool and a rules file at similar accuracy. One-prompt tasks hide costs that grow
over a session, so `scripts/real_eval/SESSION_PLAN.md` fixed verdicts in advance for
4-prompt sessions: 4 sessions × 4 conditions × 3 runs.

## Result

All 48 sessions ran (`docs/benchmarks/session.md`). BitRoot used 0.33× CodeGraphTool's
input tokens and 0.74× the rules file's, and broke a rule in 10 prompts against 11 for
the rules file and 7 for CodeGraphTool. The plan allowed at most 2 more broken prompts than
either; 3 more than CodeGraphTool misses that bar, so "BitRoot keeps its lead" is not met.
"CodeGraphTool saves tokens in long sessions" is not supported (2.44× the rules file).

## Decision

- Make no lead claim from this evaluation. State the token numbers as measured.
- Keep the 2026-12-10 one-prompt claim scoped to one-prompt tasks.
- Look at the secondary signal before the next run: BitRoot sessions ended with failing
  tests in 5 of 6 on its own repo, against 1 of 6 for the rules file (small sample).

## Consequences

The public pitch stays "about as accurate as a full rules file, with fewer tokens", not
"more accurate than CodeGraphTool". Rule-following at prompt 3 (3 broken for BitRoot, 5 for
CodeGraphTool, 6 for the rules file) and the failing-tests signal are the places to dig.
