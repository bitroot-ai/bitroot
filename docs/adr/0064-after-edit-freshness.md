# ADR 0064: Name the rules whose code changed during the session

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Step 6 of the engineering-memory roadmap (`docs/ENGINEERING_MEMORY_AUDIT.md`). When an
agent edits code a memory is anchored to, the memory becomes `needs review`
(`anchor_changed` or `anchor_missing`). That showed in `analyze_change_impact` and in
`bitroot memory list --review`. Agents seldom call the first, and the second is for
people. So the agent that just made a rule out of date was not told.

## Decision

On a later prompt of a session, the hook's briefing names, once, each active memory
whose anchored code changed or disappeared since the session's earlier prompts, at
most 5 of them. They follow a short header asking the agent to check each still
holds and, if not, to suggest a replacement with `record_engineering_memory`
(`supersedes=ID`).

- The first prompt records which memories are already stale. Those are not blamed on
  the session, and memories that are only old (`aged`) are never named.
- Sessions that began before this change record that baseline on their next prompt
  instead of reporting.
- Session state gains a `stale` list next to `rules`.

## Consequences

- No cost unless anchored code changed. Each such prompt then costs about 40 tokens
  plus one line per rule.
- The replacement still goes through review (ADR 0034). The agent proposes; a person
  decides.
- Edits made outside the agent within the session are reported too, because the hook
  cannot tell who changed the file.
