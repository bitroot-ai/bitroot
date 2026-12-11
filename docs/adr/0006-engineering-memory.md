# ADR 0006 — Engineering memory with provenance and code-anchored freshness

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

BitRoot must remember decisions, constraints, conventions, bugs and fixes across
sessions and agents — and must never present stale or inferred knowledge as fact.
The hard problem is not storage but *trust*: knowing who said something, how sure we
are, and whether the code it describes has since changed.

## Decision

**Kinds:** `decision`, `constraint`, `convention`, `bug`, `fix`, `instruction`, `note`.

**Provenance on every memory:** source type (`human` / `agent` / `system`), author,
optional reference (commit, PR, issue, session), created/updated/last-verified
timestamps, and an append-only event log (`created`, `verified`, `superseded`,
`retracted`, each with actor and time).

**Confidence is an ordered level, not a probability:** `verified` (a human confirmed
it), `asserted` (stated by its source, unchecked), `inferred` (derived
automatically). Defaults follow the source — human → verified, agent → asserted,
system → inferred — so inferred knowledge can never enter as confirmed. Only a
human verification promotes a memory to `verified`; an agent may re-check a memory
(re-baselining its anchors) without raising its confidence.

**Never silently changed or deleted.** There is no edit and no delete. Corrections
are recorded as a new memory that *supersedes* the old one (one transaction);
mistakes are *retracted* with a mandatory reason. Both stay readable with history.

**Anchors tie memories to code.** A memory may anchor to files or to symbols
(`path::Qualified.name`). Each anchor stores the content hash of what it points at:
the file hash, and for symbols the hash of the symbol's own source span (added to
the parsers as extractor version 2). Anchors must point at indexed code at creation.
They are deliberately not foreign keys: if the code disappears, the memory survives
and is flagged.

**Freshness is derived on read, never stored** (so it cannot itself go stale):

| Finding          | When                                                         |
|------------------|--------------------------------------------------------------|
| `anchor_changed` | anchored symbol's (or file's) hash differs from its baseline |
| `anchor_missing` | anchored file left the index, or the symbol no longer exists |
| `aged`           | not verified for more than 180 days                          |

Symbol anchors ignore edits elsewhere in the file and line-number shifts. When a
file changed after its last parse, symbol facts are untrustworthy and the check
falls back to the file hash (and says so). `verify` re-baselines anchors to the
current code and refuses if an anchor no longer resolves — the memory must then be
superseded or retracted, never silently re-pointed.

## Consequences

- An agent can ask "what do we know about `PaymentService.charge`, and is it still
  true?" with a deterministic, explainable answer — no models involved.
- Freshness reflects the last `bitroot index`; it is as current as the index.
- Memories are scoped to one project. Cross-project ("organisation") memories need a
  nullable `project_id` or a separate scope table — a future, additive migration.
- No text search over memories yet; that arrives with the Context Retrieval Engine
  (Phase 5), which will rank memories by relevance, confidence and freshness.
- Typo fixes require superseding. If that proves too heavy, a narrowly scoped
  `amend` (logged with the previous text) can be added without breaking the model.
