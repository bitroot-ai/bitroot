# ADR 0060: Ask agents to suggest what a task taught them

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Step 2 of the engineering-memory roadmap (`docs/ENGINEERING_MEMORY_AUDIT.md`). With
the suggestion tool offered by default (ADR 0059), agents still need a reason to use it.

## Decision

One line, in two places:

- the MCP server instructions, only when `record_engineering_memory` is offered;
- the end of the first briefing of a session: "If you find a non-obvious cause,
  constraint or workflow, suggest it with record_engineering_memory, citing the evidence."

## Consequences

- About 30 tokens more per turn, because the first briefing is resent with each turn.
- Not yet measured: suggestion rate and quality go to E1 and the multi-session
  evaluation. If suggestions are rare or noisy, the line is reworded or removed.
