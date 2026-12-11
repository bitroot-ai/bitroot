# 0077 Listen for stated rules by default

Date: 2026-12-10
Status: accepted

## Context

ADR 0076's listen mode met every bar of its pre-registered evaluation: captured 12/12,
next session broke the rule 0/12 vs 11/12 without memory, +3% T1 tokens (noise; it adds
no model call). It writes only pending suggestions, which nothing reads until a person
approves them (ADR 0034). Off by default, nobody would get it.

## Decision

Listen is on unless `BITROOT_CAPTURE` says otherwise: `off` turns capture off, `ask`
(ADR 0075) and `ask-tool` (ADR 0068) select the Stop-hook ask instead. Evaluations set the
variable explicitly, so their conditions do not change.

## Consequences

Users see suggestions they did not ask for. The count in `memory list` and `doctor`
(ADR 0061) shows them. A rule said again in a later prompt is not filed again, whether
its suggestion is pending, approved or rejected; a reworded rule is a new suggestion.
