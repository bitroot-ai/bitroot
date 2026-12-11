# 0086 Plain failure messages in the CLI, and no credentials in the history

Date: 2026-12-11
Status: accepted (internal QA before external testers, `docs/QA_2026-12.md`)

## Context

Internal QA of 0.1.0b17 found three ways a new tester would meet a raw Python
traceback or a misleading message, and one way a credential could be kept on disk:

- Any unexpected exception in a command printed Typer's full traceback (seen on
  `bitroot setup` in a Django checkout, QA-1).
- A damaged `bitroot.db` ("file is not a database", "malformed") and a read-only data
  folder both surfaced as tracebacks. Neither is a bug in BitRoot, and both have a
  clear way out.
- The history (`context_queries.task`) stored each task as typed. A prompt that pasted
  a token kept it in plain text in `~/.bitroot`, shown again by `bitroot history`.
  Memories already refuse credentials (ADR 0059); the history did not.

## Decision

1. `main()` catches any exception a command did not handle and prints one line naming
   the error, says it is a bug, and points to `bitroot feedback`. `BITROOT_DEBUG=1`
   re-raises it for the full traceback. Exit code 1.
2. `open_core` turns SQLite errors that mean "the file is damaged" or "the file cannot
   be written" into a `StorageError` with the database path and the recovery step
   (move the file aside and run `bitroot setup` again; or make the folder writable or
   set `BITROOT_HOME`). Other SQLite errors still count as bugs.
3. Task text is passed through `redact_secrets` before it is stored in the history:
   credentials of the formats ADR 0059 recognises become `[redacted <kind>]`. The
   briefing itself still uses the prompt as typed; only what is kept is masked.

## Consequences

- Testers see a short, actionable message instead of a traceback; reports still carry
  the exception type and message.
- The history keeps the rest of the task, so ratings and `bitroot report` are
  unchanged. Only known token formats are masked, as for memories; a password typed
  in free text is still kept.
- The hook and the MCP server already caught their own errors and are unchanged.
