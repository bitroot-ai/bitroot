# ADR 0059: Offer the suggestion tool by default and refuse memories that contain credentials

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

The engineering-memory audit (`docs/ENGINEERING_MEMORY_AUDIT.md`) found that the
learning loop rarely starts: agents could only suggest a memory when the server ran
with `--allow-writes`, which setup never passed. So agents never proposed what they
learned, and every new session rediscovered it.

Suggestions are safe to offer: a suggestion is stored as pending and needs a human's
approval before any agent is briefed with it (ADR 0034). Index refreshes are a
different kind of write and stay opt-in.

## Decision

- `bitroot mcp` offers `record_engineering_memory` by default. `--no-suggest` turns it
  off. `refresh_index` still needs `--allow-writes`.
- Every way into memory (`add`, suggestion `submit`, rules import) refuses text that
  looks like a credential: AWS keys, private keys, GitHub, Slack, OpenAI/Anthropic and
  Google keys, and JWTs. Import skips such sections and reports them.

## Consequences

- Tool definitions grow by about 346 tokens per turn (core set: 926 → 1,272), which
  gives back part of ADR 0057's saving. `--no-suggest` removes it.
- Measured live (2026-12-09): the Copilot CLI, unprompted about memory, called
  `record_engineering_memory`; the suggestion appeared as pending in
  `bitroot memory suggestions` and was not used in briefings until approved.
- The secret patterns are a floor, not a scanner; unusual secrets can still pass.
- Ships in the release after 0.1.0b9; the b9 wheel under evaluation is unchanged.
