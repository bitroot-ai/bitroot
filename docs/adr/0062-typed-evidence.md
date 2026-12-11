# ADR 0062: Typed evidence on memories

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Step 4 of the engineering-memory roadmap (`docs/ENGINEERING_MEMORY_AUDIT.md`). A
memory's only evidence was one free-text `source_ref` plus its anchors, so nobody
could tell which commit, test or decision record backed it. "Evidence-backed
engineering memory" needs evidence a person and a tool can check.

## Decision

- A memory carries a list of evidence (at most 20 pieces). Each piece has a kind
  (`commit`, `file`, `test`, `adr`, `session`, `issue` or `url`), a reference, the
  file's SHA-256 when it was noted (`file`, `test` and `adr` only), and when it was
  noted.
- References are written `KIND:REF`, e.g. `commit:3f2a9c1` or
  `test:tests/test_a.py::test_b`, in `bitroot memory add --evidence/-e` and in the MCP
  tool's `evidence` list.
- Each piece is checked:
  - commits must be 7 to 40 hex digits;
  - URLs must be http(s);
  - paths must be relative and inside the project, and the file must exist;
  - no reference may contain a credential (ADR 0059).

  Repeats are kept once.
- Suggestions store kind and reference. Approval checks them again and hashes the
  files, so a file deleted since the suggestion blocks approval, as anchors do.
- Export and import carry evidence. Cited files the target project lacks are dropped
  and reported, like anchors.
- Storage: one migration (`0014`). It adds the `memory_evidence` table and an
  `evidence_json` column on suggestions. `source_ref` is kept for older memories.

## Consequences

- Evidence is recorded but not yet used. Its hashes allow a later check that cited
  evidence changed. Evidence coverage (audit section 11) can now be counted.
- The suggestion tool's definition grew only slightly. The tool-size budget still
  holds after shortening two descriptions.
