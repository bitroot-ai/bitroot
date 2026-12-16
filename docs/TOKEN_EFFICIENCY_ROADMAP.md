# Token efficiency roadmap

Follows `docs/TOKEN_EFFICIENCY_AUDIT.md` (measurements, ECE metric, ranked ideas) and
records what happened since. No percentage is promised before it is measured.

## Where we are [recorded]

| Measure | Value | Source |
|---|---|---|
| Median input, single prompt | 115k none · 164–169k BitRoot | SCORECARD |
| Core tool set | −8.8% per turn; whole session cheaper in 7 of 16 tasks | ADR 0057 |
| 4-prompt sessions | 1.03× none · 0.74× CLAUDE.md · 0.33× a code-graph tool | ADR 0084 |
| Pointers read by agents | 16% read, 12% edited | audit §5 |
| Command-output squeeze | 0% saving on offline replay | ADR 0081 |

The honest summary: BitRoot is cheaper than a big rules file and roughly equal to no
rules over sessions; it is more expensive than no rules on single prompts.

## Where the tokens go [hypotheses to measure]

1. **Pointers that are not used** (84% unread) still cost every turn they stay in context.
2. **Rules that don't apply** to the task (precision unmeasured; E5).
3. **Duplicate rules:** a CLAUDE.md that Claude Code already loads, re-sent as BitRoot
   rules. Skipping them saved ~10% at 300 rules but may raise violations (audit #4).
4. **Exploration not reduced:** wrong pointers don't cut Read/Grep; good ones might.
5. **Tool definitions** every turn (addressed by ADR 0057 for briefed agents).
6. **Repeated context across sessions:** rules are re-briefed each session by design.

## Work, in order

| # | Change | Measured by | Guard (must not get worse) |
|---|---|---|---|
| T1 | Measure rule and pointer precision on E1 runs (no code change) | E5 | — |
| T2 | Pointers only above a confidence threshold, else none | E4 + E6 | pointer recall of useful files; rules broken |
| T3 | Better pointers (P7) — useful only if they cut exploration calls | E4, exploration before first edit | rules broken |
| T4 | Shorter rule text for long rules (titles only past budget, already ADR 0031) — tune budget | E6 | rule adherence E1 |
| T5 | Skip rules the agent already loads from its own file | E1 + E6 | violations within 1 point |
| T6 | Task classification: no briefing for trivial prompts (exists), small briefing for questions | E6 | — |

Not pursued: command-output squeeze by default (0% measured), any cut that removes
provenance from the briefing, dropping memories to save tokens.

## Reporting

Every result gives first-turn and whole-session numbers separately, against none,
path-scoped rules and CLAUDE.md, with rule adherence beside it. A token saving that
costs adherence is reported as a trade-off, not a win.
