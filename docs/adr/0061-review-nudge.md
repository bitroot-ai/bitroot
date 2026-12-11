# ADR 0061: Tell the person when agent suggestions wait for review

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Step 3 of the engineering-memory roadmap (`docs/ENGINEERING_MEMORY_AUDIT.md`). Since
ADRs 0059 and 0060, agents suggest memories by default, but a suggestion reaches no
agent until a person approves it (ADR 0034). If the person never notices them, the
loop stalls at review.

## Decision

`bitroot memory list` and `bitroot doctor` end with "N suggested by agents, waiting for
your review (`bitroot memory suggestions`)" when any are pending; `bitroot status`
already said so. Only the human-readable output changes; `--json` output is unchanged.
The hook does not carry the nudge: its output goes to the agent, not the person.

## Consequences

- No token cost for agents.
- A doctor note, not a warning: pending suggestions do not make the index unhealthy.
