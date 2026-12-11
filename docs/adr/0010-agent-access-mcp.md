# ADR 0010 — Agent access through a local MCP server

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

Build step 8 of the product architecture (v1) asks for MCP tools so AI agents can use
the Core. The initial tools it names are `search_code`, `get_project_structure`,
`get_architecture`, `retrieve_memory`, `retrieve_context`, `analyze_change_impact` and
`record_engineering_memory`. It also says to "begin with read-only tools" and to add
writes "only with validation, provenance and permission controls". The milestone is that
an agent can retrieve Core knowledge.

## Decision

**Transport and packaging.** `bitroot mcp -p <project>` serves the Core over stdio,
using the official `mcp` Python SDK (v2). The SDK is an optional dependency (the `mcp`
extra), so the Core and the CLI work without it, and `bitroot mcp` names the missing
extra if it is absent. Stdout carries only the protocol; logs go to stderr. Nothing
listens on a port and nothing leaves the machine.

**Read-only by default.** Nine read tools are always offered:

- `list_projects`
- `get_project_structure` (index status and directories with file counts)
- `get_architecture` (relationship statistics)
- `get_file_outline`
- `search_code`
- `retrieve_context` (the context package, as Markdown)
- `retrieve_memory`
- `get_relationships` (dependents, dependencies or tests of a file or symbol)
- `analyze_change_impact`

All are annotated `readOnlyHint`. Git is only read, as in ADR 0009.

**Writes are opt-in.** `record_engineering_memory` and `refresh_index` exist only when
the server starts with `--allow-writes`. They are annotated as not read-only and not
destructive. Neither can edit or delete anything: memories are append-only and can only
be superseded (ADR 0006), and indexing writes only to BitRoot's own database. A
recorded memory always has provenance `agent`, the agent's name and an optional source
reference. Its confidence is `asserted`, never `verified`. The name comes from the
`author` argument, or else the client's self-reported name. A memory with no name is
refused rather than stored anonymously. Anchors are validated against the index like
any other memory.

**Defaults that suit agents.**

- The server's project is the default for every tool. Paths may be relative to the
  project root or absolute.
- Symbols are written `PATH::Qualified.name`.
- Errors are MCP tool errors whose text starts with the stable `BitrootError` code
  (`file_not_indexed: …`).
- The server's instructions tell the agent to start a task with `retrieve_context`,
  to check `analyze_change_impact` around edits, that inferred links may be wrong,
  and that impact lists places to check, not failures.

**Compact output.** Tool results are JSON in the same shapes as the CLI's `--json`.
They leave out three things that cost an agent context without telling it anything:

- null fields
- per-symbol content hashes
- project ids

This made JSON responses 2–29% smaller in the measurements below (Markdown context packages are unchanged). The CLI output is
unchanged.

**One worker thread owns the Core.** The SQLite connection must stay on the thread
that opened it. Tools are async and submit work to a single-thread executor, which
opens the Core lazily and closes it when the session ends. Calls are therefore
serialised, which SQLite would do anyway, and the relationship graph stays cached
between calls.

## Consequences

The tests (`tests/test_mcp.py`) use a real MCP client, both in-process and over stdio
as a subprocess. They cover:

- the tool list with and without writes
- every read tool
- error codes
- path handling
- provenance, and the refusal without a name
- index refresh

Claude Code 2.1 was pointed at the server with `--mcp-config`. It connected and listed
the nine read tools. The model step could not run because the headless CLI is not
logged in on this machine, so no agent session has run end to end yet.

### Measurements

These are single runs on this machine over stdio, using the same calls an agent
would make. They are observations, not benchmarks. "Warm" is the median of three
repeats after the first call.

Server start, handshake and tool list took about 0.8 s.

| Call | BitRoot (84 files) | Plane (4,625 files) |
|---|---|---|
| `get_project_structure` | 23 ms first, 1 ms warm | 523 ms first, 26 ms warm |
| `get_architecture` | 11 / 6 ms | 342 / 204 ms; 12.6k chars |
| `search_code` | 7 / 2 ms | 59 / 6 ms |
| `retrieve_context` | 5 / 3 ms, 2.4k chars | 25 / 23 ms, 2.2k chars |
| `get_relationships` | 1 ms | 3 ms |
| `analyze_change_impact HEAD` | 121 / 115 ms; 43k chars for a commit adding 101 symbols | 446 / 198 ms; 8.5k chars |
| `get_file_outline` (large file) | 10.4k chars | 9.4k chars |

### Known limits

- There is no measurement yet of whether these tools help an agent finish tasks with
  fewer tokens or fewer mistakes. That needs agent sessions with and without BitRoot
  on the same tasks.
- Large changes produce large impact reports: every changed symbol is listed. `limit`
  caps the impact lists but not the changed-symbol list.
- The client name used for provenance is self-reported and unauthenticated. Over
  stdio, whoever launched the server already has the user's permissions. The name is
  attribution, not identity.
- Only one project's index is used per call. Cross-project questions need one call per
  project.
- No HTTP transport yet. Agents that cannot launch a local process cannot connect.
