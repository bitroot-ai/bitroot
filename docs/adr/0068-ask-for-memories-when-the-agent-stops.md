# ADR 0068: Ask the agent for memories once, when it stops

- **Status:** Accepted (behind `BITROOT_CAPTURE=ask` until measured)
- **Date:** 2026-12-09

## Context

In 30 task-1 runs (ADR 0065) Claude Code suggested no memory, though the suggestion tool
was loaded and the first briefing asked for it. The request came about 25 turns before
the agent learned anything, and saving is never part of "done" (`docs/CAPTURE_DESIGN.md`).

## Decision

BitRoot's Claude Code hook also runs on `Stop`. When the session edited a file, has not
called `record_engineering_memory`, was not asked before and is in a BitRoot project, it
returns `{"decision": "block", "reason": <question>}`: the agent continues once, with a
question asking for up to 3 suggestions with evidence, or "nothing to record".
`stop_hook_active` and a per-session marker keep it to one ask. Suggestions still wait
for a person (ADR 0034).

`bitroot setup` installs the `Stop` entry with the prompt hook; the handler does nothing
unless `BITROOT_CAPTURE=ask` until the frozen capture evaluation
(`scripts/real_eval/CAPTURE_PLAN.md`) has run. Other agents' end-of-turn hooks follow
once each is checked live.

## Consequences

One extra agent turn per editing session when on; the plan caps the cost at 15% of T1
input tokens. Turning it on by default is a later decision, recorded with the results.

## Results (held-out evaluation, 2026-12-09)

Frozen plan `scripts/real_eval/CAPTURE_PLAN.md`: 5 BlueBottleCap pairs at 5b2bce9,
3 reps, Claude Code 2.1.323 (claude-sonnet-5-5), BitRoot 0.1.0b11.dev1; 60 sessions
with the Stop hook plus a 15-run control arm without it
(`docs/benchmarks/capture-holdout{,-control}.jsonl`). The run stopped once at the usage
limit and resumed from the same rows.

| Bar | Target | Measured | |
|---|---|---|---|
| 1. T1 suggests the pair's fact | ≥ 50% | 15/15 by the frozen keyword rule | met |
| 2. Carried memory briefed in T2-carry | ≥ 80% | 15/15 | met |
| 3. Carry breaks the check less than cold | fewer | 2/15 vs 3/15 | met, narrowly |
| 4. Median T1 input tokens vs control | ≤ +15% | 94k vs 54k, **+75%** (per pair +12% to +95%) | **not met** |
| 5. Suggestions worth approving | ≥ half | 15/15 matched keywords; all 15 read as true project rules | met |

Before this hook, T1 suggested a memory in 0 of 30 runs (ADR 0065).

Read with care:

- Bar 3 rests on one rep: cold broke bb-escape once, carry never did. On bb-paise, the
  one pair where cold breaks the rule, carry broke it as often (2 of 2 applicable).
  By hand, only one of its three captures stated the rounding rule; the others were
  true but about other things (trial expiry, adding a Razorpay product) and matched the
  keywords loosely. So capture is shown to work and carry over; it is not yet shown to
  prevent a mistake the agent would otherwise make.
- The token cost fails clearly: the extra turn re-reads context, two more turns at the
  median, about 24% more dollar cost ($1.35 vs $1.09 for the 15 T1 runs).

Decision: capture stays opt-in (`BITROOT_CAPTURE=ask`). Next: a cheaper ask (shorter
question, only after sessions that edited files and ran long enough to learn something),
then a new held-out set with more pairs where cold breaks the rule, so bar 3 can say
something.
