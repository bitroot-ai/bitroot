# ADR 0034: Agents suggest memories; people approve them

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

Cross-agent memory (ADR 0033) means one agent's memory reaches every other agent
working on the project. The execution plan sets the policy:

> Agents can read existing memories. Agents can suggest new memories. Persisting,
> modifying, or deleting memories requires user approval by default. Design the
> architecture so automatic memory recording can later be configured per project and
> memory type. Preserve provenance, timestamps, confidence, and trust information.
> Never silently promote an agent-generated assumption into trusted engineering
> knowledge.

Before this change, an MCP server started with `--allow-writes` recorded an agent's
memory as an active memory at once (labelled as the agent's, confidence `asserted`).
It reached search, briefings and the hook on the next prompt, with no person
involved. Separately, the HTTP API took a `confidence` from the caller, so an agent
could record a memory as `verified`.

## Decision

**Suggestions are stored apart from memories** (`memory_suggestions`, migration
0013). An agent's `record_engineering_memory` call creates a suggestion when the
project's policy for that kind is `review`, which is the default. Search, briefings,
the hook, `retrieve_memory` and `retrieve_context` read only `memories`, so a
suggestion cannot reach an agent as knowledge. A separate table means no new memory
status for every reader to remember to filter out, and no rebuild of the `memories`
table (whose `CHECK` constraints SQLite cannot change in place).

A suggestion keeps the agent's provenance (source type, author, reference), its
kind, title, body, tags and anchors (path and symbol), what it would supersede, and
when it was suggested. The call's answer says `"outcome": "suggested"` with a note
that it is not a team memory yet. Re-suggesting the same kind, title and body returns
`already_suggested`. If an active memory already says it, the answer is
`already_known`.

**People decide**, from the CLI (`bitroot memory suggestions`,
`approve ID [--verify]`, `reject ID --reason`), the HTTP API
(`/memory-suggestions`, `.../approve`, `.../reject`) or the browser UI (Memory tab):

- **Approving** creates the memory in one transaction with marking the suggestion
  approved (if someone else decided it meanwhile, both roll back). The memory keeps
  the agent as its author and is `asserted`. Its `created` event records who approved
  it, the suggestion id and when it was suggested. Anchors are re-checked against the
  current code. If they no longer resolve, approval is refused and the suggestion
  stays pending. A suggested replacement supersedes its target only on approval.
- **`--verify`** (or "Approve and verify") is a separate, explicit step: the person
  vouches for it, and it becomes `verified` with a `verified` event. Approval alone
  never raises trust.
- **Rejecting** needs a reason. The suggestion is kept, with who rejected it and why.

**Policy per project and memory kind** (`memory_policies`): `review` (default) or
`record`, for the project's default (`*`) and per kind. `record` makes agents'
memories of that kind active at once, still labelled as theirs and `asserted`.
Only people change the policy, with `bitroot memory policy [review|record]
[--kind K]` or `PUT /memory-policy`. MCP has no tool for it. Each row keeps who set
it and when.

**Confidence is capped in the Core** (`capped_confidence`). A new memory gets its
source's default confidence unless it claims less. Only a person's memory can enter
as `verified`; agents and BitRoot can claim at most `asserted`. This closes the HTTP
API gap, and `memory load` now uses the same rule.

**People record directly.** `bitroot memory add`, the UI form and HTTP API calls
with `source_type: human` are unchanged. A person recording knowledge is the
approval.

## Scope of what agents can change

Agents have no MCP tool to verify, retract or delete memories. The only change an
agent can propose to an existing memory is a suggested replacement (`supersedes`),
which waits for approval like any other suggestion. Nothing in BitRoot hard-deletes
a memory or a suggestion.

## Consequences

- With `--allow-writes`, an agent's memory no longer helps another agent until a
  person acts on it. That is the policy's intent. `bitroot status` and the UI's Memory
  tab show how many suggestions are waiting, so they do not pile up unseen.
- The MCP tool keeps its name (`record_engineering_memory`) so existing agent
  configurations keep working. Its description now says it suggests.
- The HTTP API's `POST /memory` answers agents differently: `202` with a suggestion,
  or `201` with `{"outcome": "recorded", "memory"}` under a `record` policy. Human
  writes still get `201` with the memory.
- `bitroot setup` still connects agents read-only. An option to let setup connect
  them with `--allow-writes` can now be offered safely, since writes are suggestions.
  It is not built yet.
- Not built: notifications, bulk approval, editing a suggestion before approving it
  (reject it and record a corrected memory instead), and expiry of old suggestions.

## Verification

- `test_memory_review.py` (9 tests) covers: suggestions are invisible to listing,
  anchors, search and briefings until approved; approval keeps provenance and
  `asserted`, and records the approver; approve and verify; double approval refused;
  dedupe; policy per kind and default; rejection kept with reason; supersede only on
  approval; anchors re-checked, with the suggestion left pending; invalid suggestions
  refused; the CLI flow; `status` shows waiting suggestions.
- `test_mcp.py`: an agent's suggestion over MCP is invisible to `retrieve_memory`
  until approved. A `record` policy for one kind records only that kind. The
  two-process Claude Code→Codex test now passes through `bitroot memory approve`.
- `test_api.py`: an agent's `verified` claim is capped, and the policy, suggestion,
  approval and rejection endpoints work.
- Checked by hand in the browser UI: a pending suggestion is listed with its
  provenance, and "Approve" turns it into an `asserted` memory labelled `agent: codex`.
- Migration 0013 applied to a copy of an older scratch database (v9 to v13): backup
  written, memories unchanged, `integrity_check` and `foreign_key_check` clean.
