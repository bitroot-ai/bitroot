# 0082 Show the user how much of the rule set each session's briefing carried

Date: 2026-12-10
Status: accepted

## Context

BitRoot's measured advantage is a small briefing: 158k median input tokens against 434k
for CodeGraphTool and 316k for the same rules in CLAUDE.md (docs/benchmarks, 2026-12-10).
Users cannot see it while they work. A competitor shows a token counter in every session.

## Decision

On the first briefing of a Claude Code session, the hook adds a `systemMessage`, which
Claude Code shows to the user and does not send to the model:

    BitRoot: briefed 3 of 312 rules for this prompt in ~410 tokens; all 312 would add ~18,000 tokens

- Tokens are estimated at 4 characters each and compare context size only. The line does
  not claim a whole-session saving: those numbers come from the benchmarks, not from one
  session.
- Shown once per session, only when the project has more rules than the briefing carried
  and the briefing is smaller than all the rules (a clean-install test of b15 showed a
  one-rule project a "saving" larger than the rules themselves).
- `BITROOT_QUIET=on` turns it off. The model's input is unchanged, so benchmark
  conditions are unchanged.
