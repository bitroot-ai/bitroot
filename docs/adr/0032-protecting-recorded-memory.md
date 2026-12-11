# ADR 0032: Back up before migrations; export and load memories

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

Everything in BitRoot's database can be rebuilt from the repository except what
people and agents recorded: memories, their history, ratings. The audit
(TECHNICAL_DEBT R3, R4) found two gaps:

- Migrations are transactional and tested, but a faulty future migration would hit
  the only copy of that data. Migration 0012 already rebuilds a table.
- There was no way to back memories up, move them to another machine or share them
  with a teammate, short of copying the whole database.

## Decision

**Backup before upgrade.** When `connect()` finds an existing database at an older
schema version, it first writes a copy with `VACUUM INTO` to
`backups/bitroot-v<old version>-<time>-<random>.db` beside the database, then
migrates. The last 3 copies are kept. If the copy cannot be written (disk full, a
file where the folder should be), the upgrade is refused with a message saying why,
and the database is left as it was: an error the user can fix is better than
migrating the only copy. A new database, or one already current, is not copied. Two
processes upgrading at once each write their own copy (the random part keeps them
apart), and the extra copies are pruned.

**Memory export and load** (`services/memory_transfer.py`):

- `bitroot memory export [-o FILE] [--all]` writes a versioned JSON document
  (`"format": "bitroot-memories", "version": 1`): kind, title, body, status,
  confidence, provenance (source type, author, reference), tags, anchors (path and
  symbol), timestamps. By default only active memories; `--all` adds superseded and
  retracted ones for reading. The file is created readable by its owner only, and
  an existing file is not overwritten without `--force`.
- `bitroot memory load FILE [--dry-run]` adds the active memories the project does
  not have yet:
  - **Idempotent.** A memory whose kind, title and body match an active one is
    skipped, so loading the same file twice adds nothing.
  - **Trust is never raised.** Provenance is kept, but confidence is at most what
    the source would get if it recorded the memory directly. An agent's memory
    loads as `asserted`, even if the file says `verified`, so a hand-edited file
    cannot turn an agent's claim into a verified fact.
  - **Anchors are re-checked** against this project's index. Anchors to files or
    symbols this checkout lacks are dropped and listed. Anchor paths that are
    absolute or leave the project (`..`) make the entry invalid.
  - **Invalid entries are skipped and listed**; the rest load.
- Loaded memories get new ids and new created times, and their history starts at
  the load; the original times are in the export file.

## Consequences

- An upgrade costs one database copy on disk (three kept). For large indexes this is
  the size of the index, most of which could be rebuilt. Copying only the memory
  tables would be smaller, but then a restore would need its own tooling. A whole
  copy can simply replace the database file.
- Export and load are the first way for a team to share memories. They are not
  sync: changes made on two machines are not merged, and retracting a memory in one
  place does not retract it elsewhere.
- Not built yet: the same operations over the HTTP API and in the browser UI.
