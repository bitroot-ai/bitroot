# 0076 Listen for rules the user states, with no model call

Date: 2026-12-10
Status: accepted (measured, see Results)

## Context

Asking the agent at Stop captures lessons (ADR 0068: 15/15) but each ask re-sends the
conversation: +75% first-session input tokens with a tool call, about +32% with a reply
(ADR 0075, exploratory trial on the ADR 0068 pairs). The cost bar is +15%. Many lessons
reach a session as a sentence the user typed: "every AI endpoint must count against the
daily quota". The prompt hook already sees that sentence, before the agent does.

## Decision

With `BITROOT_CAPTURE=listen`, the prompt hook files each sentence of the prompt that
states a standing rule as a pending suggestion, labelled as BitRoot's
(`SourceType.SYSTEM`, author `bitroot`), anchored to files the sentence names. A sentence
qualifies when it has a rule word (must, never, always, do not, should not, needs to, has
to) and a standing-rule word (every, all, any, each, always, never, no, our, we, "in this
project", rule, convention, remember); at most three per prompt. No model is called, so
the token cost is zero. A person still approves every suggestion (ADR 0034).

Expected limits: it only hears rules the user states in a prompt, not lessons the agent
discovers (a failing command, a cause found while debugging); those still need the ask.
Its words are the user's, so titles are the sentence's first clause, not a summary.

Frozen on 2026-12-10 before any held-out run. Offline, on the 20 T1 prompts of earlier
evaluations (written before this code), it picks a rule in 11 and nothing from any of
the 20 T2 prompts. On the new pairs it misses bb2-meta ("needs a layout.tsx"), kept as is.

## Results (CAPTURE2_PLAN.md, run 2026-12-10)

Four pairs on BlueBottleCap, 3 reps, pinned Claude Code (sonnet). Pairs were kept after a
cold-only pilot showed agents breaking the rule (`capture2-pilot.jsonl`); 5 of 9
candidates were dropped because agents followed the visible pattern.

| Arm | Captured | Briefed in carry | Broken: cold | Broken: carry | Broken: oracle | T1 input vs control |
|---|---|---|---|---|---|---|
| listen | 12/12 | 12/12 | 11/12 | **0/12** | 0/12 | +3% (median 78.4k vs 76.1k) |
| ask (reply, ADR 0075) | 9/12 | 12/12 | 10/12 | 3/12 | 0/12 | +9% (82.6k) |

Bars: 1 captured ≥ 50% met (both); 2 briefed ≥ 80% met; 3 carry < cold met (both);
4 tokens ≤ +15% met (both); 5 worth approving: listen 12/12 suggestions are the stated
rule; ask 17 suggestions, 12 state the pair's rule or a true project pattern by hand
review, the 3 bb2-sentry runs saved the auth/Firestore pattern instead of the Sentry
rule, so carry kept breaking it.

Listen adds no model call, so its +3% is run-to-run noise. Ask's extra reply cost less
here (+9%) than in ADR 0075's trial (+32%); these T1 sessions were longer.

Caveats: the rule was stated explicitly in T1, which is listen's best case; pairs were
selected by cold failure (regression to the mean makes cold look worse); a reviewer who
approves everything stands in for a person; one author wrote the rules, prompts and
extractor. A plain rules file containing the rule would also prevent these mistakes
(oracle 0/12): the gain is that nobody had to write it.
