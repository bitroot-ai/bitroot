# Token plan: how BitRoot could reach 8/10 on token cost

- **Date:** 2026-12-16
- **Status:** plan only. Building waits for step 6 of the scorecard path, after testers,
  capture and code pointers (`docs/SCORECARD.md`).
- **Today:** token cost scores 3/10.

## Where we are (measured)

- **Single prompts:** median input is 115k tokens with no rules and 164–169k with
  BitRoot (ADR 0057).
- **4-prompt sessions:** BitRoot uses 1.03× the input of no rules and 0.74× a rules
  file (ADR 0084).
- **Where the extra input comes from** (`docs/TOKEN_EFFICIENCY_AUDIT.md`):
  - fixed context resent every turn: tool definitions (~1.65k), the briefing (~600)
    and the server instructions (~200);
  - about 3 extra turns spent following rules, mostly writing tests. A rules file
    costs more turns still (18.5 against BitRoot's 17).

## The honest ceiling

The scorecard's 8–9 bar is "total input at or below no rules, rules still kept". On
single prompts that is probably out of reach: the extra turns are the cost of following
the rules, which is what BitRoot is for. On multi-prompt sessions BitRoot is already
near parity. Measuring the bar across prompts and sessions, in dollars, is an owner
decision and needs its own ADR. It must not be changed quietly.

## Check of lever 1 on existing data (2026-12-16)

Lever 1 is "drop the fixed per-turn context". It was already tested as hook-only
BitRoot (no MCP server) against full BitRoot: 16 tasks × 3 runs, raw rows in
`docs/benchmarks/hookonly.jsonl`, plan in `scripts/real_eval/HOOKONLY_PLAN.md`. The
numbers below were recomputed from those rows. Earlier write-ups reported input tokens
only; the cost columns are new.

| | Full BitRoot | Hook only |
|---|---|---|
| Median input tokens | 157.7k | 154.1k |
| Paired input ratio (hook only ÷ full) | — | 0.886, lower in 31 of 48 pairs |
| Median cost per run | $0.148 | $0.146 |
| Total cost, 48 runs | $8.14 | $7.95 (−2.3%) |
| Median first turn | 10.4k | 8.2k |
| Rules broken | 13 | 18 |

What this shows:

- **Tokens:** removing the tool definitions cuts input tokens by about 11%.
- **Cost:** it saves only about 2–3% in dollars, because those tokens are cache reads.
- **Rules:** five more rules were broken, so the result was ruled "not supported" and
  full BitRoot stays the default.
- **Conclusion: fixed context is not where the money is.** Shrinking what BitRoot adds
  to each turn cannot reach 8/10. The money is in turns and reads: what the agent does,
  not what BitRoot sends.

This corrects the plan given in chat on 2026-12-16, which ranked lever 1 as the biggest
lever. That was true for raw tokens and wrong for cost.

## The levers, re-ranked by expected cost saving

1. **Cut rediscovery across sessions.** Use handover notes (ADR 0093) and captured "where
   things live" facts, so a later session does not search again. This is BitRoot's own
   token story, which a stateless compressor cannot tell. Never measured; needs a
   multi-session evaluation. Depends on capture (step 3).
2. **Shorter exploration through precise pointers.** Name the right two files so the
   agent does not grep through eight. Today agents read 16% of named files, and QA2-2
   found every pointer went to frontend files. Depends on step 5 (pointer precision
   ≥ 50%).
3. **Repeat-read guard and single-function reads** (`BITROOT_SAVE`, ADR 0080). Already
   built; the pilot found nothing to save on one-prompt tasks. Test it on long sessions
   only.
4. **No duplicate rules.** Skip rules the agent already loads from CLAUDE.md: about 10%
   input at 300 rules. Risk: duplication may be what keeps rules followed, so ship only
   with a rule-breaking check.
5. **Trim fixed context.** Worth about 2–3% in cost (above), and it broke more rules.
   Revisit only as a final polish, perhaps by sending tool definitions after the first
   prompt only.

**Not planned:** compressing tool output. That is a different product, published tools
of that kind do not measure answer quality, and it pulls BitRoot away from memory.

## How it is measured

- **Design:** a pre-registered evaluation with three arms — no rules, Claude Code
  path-scoped rules, and BitRoot.
- **Tasks:** multi-prompt and multi-session, on real repositories at fixed commits.
- **Primary measure:** total cost in dollars, so cached tokens count at their price.
  Input tokens are reported alongside.
- **Guardrails:** no more rules broken than path-scoped rules (+2 at most), and no more
  failing tests (+1 at most).
- **8/10:** cost ≤ path-scoped rules and ≤ 1.05× no rules, guardrails held.
- **9/10:** cost below no rules across sessions, guardrails held.

## Order and effort

1. **Prerequisite:** capture and pointers (steps 3 and 5).
2. **Levers 1 and 2:** built and evaluated together in a multi-session evaluation, about
   2–3 weeks.
3. **Levers 3 and 4:** added as arms if 1 and 2 hold, about 1 week.
4. **Owner decision first:** the ADR that changes the measure to dollars over sessions.

Any lever can fail its evaluation. A failure is reported as measured.
