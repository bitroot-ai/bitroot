# Plan (from 2026-12-16)

![The plan on one page](assets/plan-2026-12.png)

This replaces the milestone audits that used to live here (see git history). It is the
one plan; status goes in `docs/SCORECARD.md`, not new planning documents.

**Goal for the next eight weeks:** prove that BitRoot learns, beyond the easy case and
across agents. Learning is the part that is BitRoot's own, matches the aim (CLAUDE.md),
and already has a first result: a rule said once was broken in 0 of 12 next sessions
against 11 of 12 with no memory (ADR 0076). Everything else waits until learning has
earned it.

Testers are recruited in the background throughout. They gate only the team product
(phase 4), not building.

## Phase 1, 16–31 Dec: learning beyond the easy case

- Run the CAPTURE5 evaluation (ADR 0103, `scripts/real_eval/CAPTURE5_PLAN.md`): lessons
  the agent works out for itself, not rules said plainly in a prompt.
- Release 0.1.0b23 with what the evaluation shows works.
- In the background: keep recruiting testers from the HN and dev.to replies.
- **Done when** the CAPTURE5 results are recorded as measured, pass or fail, and shown
  on `/benchmarks`.

## Phase 2, 1–21 Jan: learning across agents, against the real baseline

- Tell Claude Code a rule once, then check whether Gemini CLI follows it in the next
  session (Copilot CLI as the second agent; no Codex subscription, so Codex evidence
  comes from testers). This is the claim a rules file cannot make.
- Compare against Claude Code's path-scoped rules (the baseline in `docs/CLAIMS.md`):
  fewer tokens, or fewer human edits, for the same rule-following.
- Cold fourth prompt: re-run the fourth session prompt in a fresh session on the same
  tree, three times on each of the 12 trees, against the three warm runs, with the bar
  written before the first run. It separates drift from the code the agent wrote from
  drift from a long context (promised on dev.to, 16 Dec).
- **Done when** all three are measured and on the site, losses included.

## Phase 3, Jan–Feb: real users

- Five testers use BitRoot for a week on real code and file reports.
- Fix only what they hit.
- **Done when** 5 reports are in, at least 3 testers keep using it after the week, and
  the tester wall has real entries.

## Phase 4, only after phases 1–3: the team product

- Team sync beta with 3–5 design partners (ADR 0104, `docs/PRICING_PLAN.md`).
- Charge only when design partners keep using it after the free period.

## When to change course

| If | Then |
|---|---|
| CAPTURE5 shows agents' own lessons are not captured reliably | Narrow the learning claim to "rules you say once" and make that excellent |
| The second agent does not follow a rule learned in Claude Code | Fix delivery before anything else; cross-agent memory is the pitch |
| Path-scoped rules match BitRoot on every measure | Rethink the product before building more, and say so publicly |
| Fewer than 3 testers by mid-February | The problem is distribution: stop building and sell for two weeks |

## Stopped until this plan says otherwise

- Site redesigns, animation and copy polish
- Pricing and Pro work (written down, parked)
- Several sessions editing `main` at once
- Token-cost work outside phase 2's head-to-head
- New planning documents

## Weekly rhythm

- **Monday:** one goal for the week, written at the top of `docs/SCORECARD.md`'s log.
- **Friday:** the result, as measured, in `docs/SCORECARD.md`.
- **Every second Friday:** check the "When to change course" table.
