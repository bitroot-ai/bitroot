# ADR 0103: Ask what the session learned only after it struggled

- **Status:** Accepted, opt-in (`BITROOT_CAPTURE=ask-struggle`) until
  `scripts/real_eval/CAPTURE5_PLAN.md` meets its bars
- **Date:** 2026-12-16

## Context

Self-learning is the priority gap. Rules a person states are captured by default at no
model cost (ADR 0076: 0/12 next-session violations vs 11/12). Lessons the agent finds
itself are captured only by the Stop ask (ADR 0075: 3/12 vs 10/12, +9% tokens), which
is opt-in because it asks after every editing session, easy ones included.

Two zero-cost alternatives were checked on 2026-12-16 and rejected on evidence:
- **Reading the agent's final reply** (no question asked): across 244 recorded Claude
  Code runs (`real-full`), 5 final replies held a sentence giving a cause or rule and
  naming a file, and at most 2 were lessons. Closing summaries describe the work, not
  what was learned.
- **Failed-then-fixed command patterns alone** (ADR 0079, opt-in `notice`): its pilots
  found a catchable lesson in 1 of 9 candidate tasks.

## Decision

`BITROOT_CAPTURE=ask-struggle` listens like the default, keeps the session's command
log (as `notice` does), and at Stop asks the ADR 0075 reply question only when the
session **struggled**: a command failed and the same tool later worked, with edits in
between allowed (that is what debugging looks like; `notice` deliberately skips those).
Easy sessions get no question and pay nothing. Everything else is ADR 0075: one extra
model call, LESSON lines filed as pending suggestions, a person approves each.

## Consequences

- Unmeasured. No offline estimate of how often sessions struggle exists: every recorded
  evaluation ran with shell commands blocked or almost unused (the session evaluation's
  agents made one shell call each, refused). The live plan measures the trigger rate,
  the lessons filed and the token cost.
- Lessons whose failure shows no error sign are missed, as in ADR 0079.
- Claude Code only for now (it is the agent with Stop and PostToolUse hooks wired).
