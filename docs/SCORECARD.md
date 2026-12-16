# BitRoot scorecard

An honest rating of how well BitRoot works, from measurements and real use, and what
it takes to reach 9/10. Update it when a measurement changes a score.

## 2026-12-09: 5.5 / 10

_Scores set 2026-12-09; evidence rows last updated 2026-12-16 (ADRs 0084, 0089, and the
pointer tests in `scripts/pointer_eval/LAYERS_PLAN.md` and `GATE_PLAN.md`, which changed
no score)._

BitRoot is a good tool for getting agents to follow team rules, but not yet the
self-learning memory it promises.

| Area | Score | Evidence |
|---|---|---|
| Getting team rules followed | 8 | Core-tools evaluation, 16 real tasks: 24% of checked rules broken with no help, 4–5% with BitRoot (`docs/benchmarks/real-tools.md`). On a private web project, a recorded rule reached Claude and was followed. |
| Setup and agent support | 8 | One-paste install. Seven agents connected and checked live (`docs/CROSS_AGENT_VALIDATION.md`). Rough edges: an identical rule recorded twice was not called a duplicate (fixed in `c0552a5`). |
| Trust and safety | 8 | Provenance on every memory; people approve suggestions; anchored rules are flagged when code changes; secrets refused; local only. |
| Pointing to the right code | 4 | Agents read 16% of the files the briefing names (`docs/TOKEN_EFFICIENCY_AUDIT.md`). On 120 held-out real commits, ~27% of briefed files are ones the commit changed and 68% of briefings name at least one (ADR 0089). HTML pages are indexed (ADR 0071); constants are searchable but not briefed, and demoting unreferenced code did not help (ADR 0089). |
| Token cost | 3 | Median input 115k tokens with no rules, 164–169k with BitRoot. The core tool set cuts each turn by 8.8% but not the total (ADR 0057). Over 4-prompt sessions (ADR 0084): 1.03× no rules, 0.74× a rules file, 0.33× CodeGraphTool. |
| Self-learning | 6 | Second held-out evaluation (ADR 0076, pre-registered, 4 rules agents break without memory): with BitRoot hearing the rule once in a prompt, the next session broke it 0/12 times vs 11/12 without memory, at no measurable token cost (+3%, within noise). Asking the agent at Stop (ADR 0075): 3/12 vs 10/12, +9% tokens. Limits: rules must be stated in a prompt to be heard; 4 pairs picked by a pilot where agents broke them; a reviewer approved everything; same author wrote rules, prompts and extractor. |

### Problems found in use, 2026-12-09

1. **No capture** (largely fixed, ADRs 0068, 0075, 0076). A rule stated once in a prompt
   is now saved and prevents the mistake next session (0/12 vs 11/12) at no token cost.
   Lessons the agent discovers itself (not stated by a person) still need the Stop ask.
2. **ADRs crowd out rules** (fixed in ADR 0066: ADRs take at most half the slots). On BitRoot's own tree, 36 imported ADRs filled the
   briefing's 8 rule slots ahead of a directly relevant constraint.
3. **No HTML** (fixed in ADR 0071): hand-built pages are indexed by heading.
4. **Dead code is pointed at.** An unused function (`next/pages.py::home`) was the
   first pointer. Demoting unreferenced code was measured and rejected (ADR 0089): on
   held-out commits it lowered precision, because framework-called code looks unused.
5. **Constants are not pointed at.** `PRICING` in `next/build_site.py` is now a
   searchable `constant` symbol (ADR 0089), but briefings leave constants out: as
   pointers they cost held-out tasks their only right file.
6. **Wrong rules are repeated faithfully.** This is by design: approval and staleness
   flags are the guard. Worth a reminder in onboarding that rules need checking.
7. **Cost above no rules.** BitRoot still adds about 40–50% input tokens on these
   tasks.

## Aim

The owner keeps the full vision (2026-12-09): the scorecard's weakest areas are the
product, not extras. Self-learning (capture) is the priority gap.

## Reaching 9 / 10

A 9 needs every area at 8 or more, with measured evidence. In order, following the
audit's path (`docs/ENGINEERING_MEMORY_AUDIT.md` section 10):

| Step | Fixes | Target evidence | Time |
|---|---|---|---|
| 1. ~~Finish the multi-session evaluation~~ (done, ADR 0065); release b10 | — | Report as measured | 1 day |
| 2. Testers, E1–E7 | Real-world data on all six areas | At least 5 testers for one week | 2–3 weeks (recruiting is the slow part) |
| 3. Capture that works (met for rules stated in a prompt, ADR 0076: 0/12 vs 11/12; lessons the agent finds itself still need the Stop ask) | Problem 1 | T1 captures the fact in ≥ 60% of runs; carry beats cold in ≥ 9 of 10 pairs | 1–2 weeks (design, then a new frozen evaluation) |
| 4. Briefing ranking (crowding done, ADR 0066; cue words tried in ADR 0067 and did not generalise: held-out 2/8) | Problem 2 | Oracle memory briefed in ≥ 90% of runs on trees with many ADRs | ~1 week |
| 5. Code pointers | Problems 3–5 | Pointer precision ≥ 50%, agents read ≥ 40% of named files | 2–3 weeks |
| 6. Net token saving | Problem 7 | Total input at or below no rules on paired tasks, with rules still kept | 2–4 weeks; uncertain, may need fewer pointers or a shorter briefing |

**Estimate: about 2–3 months** of steady work to reach 9/10, if each step's
evaluation succeeds the first time. Steps 3, 5 and 6 are research. Any of them can
fail and need a second design, which would add 2–4 weeks each. Tester recruiting
sets the pace of step 2.

## Weekly log

Newest first. Goal written Monday, result written Friday, as measured.

### Week of 14 Dec 2026

- **Goal:** run the CAPTURE5 pilot (scheduled 18 Dec, after Claude Code usage resets)
  and record its rows in `docs/benchmarks/`, pass or fail.
- **Result (Fri 18 Dec):** _to fill in._
