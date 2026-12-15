# ADR 0094: Brief every rule when a project has few

- **Status:** Accepted
- **Date:** 2026-12-15

## Context

Internal QA on an unfamiliar repository (`docs/QA_2026-12-15.md`, QA2-1): a team wrote six
rules in CLAUDE.md for the FastAPI full-stack template, and BitRoot imported them. For the
prompt "Let users archive an item: add an archived flag and the time it was archived to
items, an endpoint to archive one, …" the first briefing carried 4 of the 6. It left out
the two the task was most likely to break: "Every schema change gets an Alembic
migration" and "Database writes go through crud.py". The prompt says "flag" and "time",
not "field", "schema" or "database", so neither the word match nor the concern match
(ADR 0036) picked them. `bitroot context` with the words "add a field" did.

Adding cue words was tried before and did not generalise (ADR 0067, held-out 2/8). But
with six short rules there is nothing to choose: all of them fit in the briefing, which
is capped at 2,500 characters.

## Decision

- When a project has `SMALL_RULE_SET` (8) active memories or fewer, the first briefing of
  a session carries all of them: the matched ones first, in their ranked order, then the
  rest oldest first.
- Larger projects are unchanged: the ranking decides, as before.
- The existing budget still applies: rules that do not fit are given by title only
  (ADR 0031), so a long rule cannot crowd out pointers.
- Later prompts in the session do not repeat them (rules are sent once per session).

## Consequences

- On the QA task the briefing now carries all 6 rules.
- No frozen evaluation changes: they pin their wheels. Offline suites with more than 8
  rules are unaffected; any with 8 or fewer would now brief every rule.
- A team that starts with a few rules gets the same behaviour as a rules file (every
  rule, every session) until it grows past 8, where ranking takes over. The threshold
  is a judgement, not a measurement; it is the same as the briefing's memory limit
  (`max_memories=8`).
- Unmeasured: whether agents follow the extra rules. The live agent run of this task
  waits for the usage limit to reset.
