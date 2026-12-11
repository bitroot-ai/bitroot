# ADR 0021: Import instruction files and ADRs as memory

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

The product brief lists "conventions and developer instructions" and "architectural
decisions" as knowledge BitRoot should remember. Many repositories already write these
down for agents and people: `AGENTS.md`, `CLAUDE.md`, `.cursorrules`,
`.github/copilot-instructions.md`, and decision records under `docs/adr/`. Each agent
reads only its own file, so switching agents loses the others. Typing them in again
with `memory add` would duplicate them and drift.

## Decision

`bitroot memory import` (service `MemoryImportService`) reads those files and records
them as memories.

- **Sources:** fixed names only (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`,
  `.cursorrules`, `.windsurfrules`, `.github/copilot-instructions.md`,
  `.cursor/rules/*.md|mdc`) and `*.md` in `docs/adr`, `docs/adrs`, `docs/decisions`,
  `doc/adr`, `adr`, `architecture/decisions`. No guessing from content.
- **Shape:** an instruction file gives one `instruction` memory per `#`/`##` section
  (headings in code fences are ignored; text before the first heading is its own
  section). An ADR gives one `decision`. ADRs whose status line says superseded,
  deprecated or rejected are skipped and reported.
- **Trust:** source `system`, author `bitroot-import`, confidence `asserted` (the
  file states it; nobody verified it), tag `imported`, and
  `source_ref = import:<path>#<section>`. The memory is anchored to its file when the
  file is indexed, so editing the file flags the memory for review.
- **Re-import:** keyed by `source_ref`. Unchanged sections are left alone, changed ones
  supersede the previous memory, removed ones are retracted with the reason
  "no longer in <path>". History is kept in both cases. `--dry-run` shows the plan.
- **Safety:** read-only; files over 256 KiB, unreadable files and symlinks leading out
  of the project are skipped and reported. Bodies are clipped to 4000 characters.
- **Interfaces:** CLI `bitroot memory import [--dry-run]`; HTTP
  `POST /v1/projects/{id}/memory-import`, which previews unless the body says
  `{"dry_run": false}`; the browser UI's Memory view previews the plan and records it
  only when the user presses Import. MCP does not offer it: agents read the result.
- **Explicit:** import runs only when asked, not at index time, so a project owner
  decides when repository text becomes memory.

## Evidence

On BitRoot's own repository: 20 ADRs imported; a second run reported 20 unchanged;
a context query about where the database lives listed ADR 0002 first among memories.

## Consequences

- Imported memories reach search, context packages and MCP like any other memory,
  labelled so an agent can tell them from verified team knowledge.
- Only exact file names and folders are recognised; other locations need `memory add`.
- Sections are split on headings only; one long section stays one memory.
