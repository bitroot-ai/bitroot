# ADR 0013: Continuous intelligence by polling with a stat-based fast path

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

The blueprint lists continuous intelligence as a Core subsystem: the index should follow
the working tree without anyone re-running `bitroot index`. Until now, three problems
stood in the way:

- **Full re-reads.** Every index run re-read and hashed every file, so the cost was
  the same whether or not anything changed.
- **Blocking.** Indexing over the API ran on the API's only database thread, so a
  large index blocked every other request (ADR 0011).
- **Nothing ran by itself.** There was no watcher, so the index went stale between
  manual runs (ADR 0012).

## Decision

**A stat-based fast path, as git uses.** The scanner takes the stored snapshot. A file
whose size, modification time and language match the stored row is not read again.
Edits that the fast path could miss are handled as git handles them:

- **Racy timestamps.** A file modified within 3 s of the scan's start is stored with
  `mtime_ns = 0`, meaning "untrusted", and is re-read on every scan until its
  timestamp is old enough to trust. A same-size edit in the same timestamp tick
  therefore cannot be missed.
- **`index --full`** re-reads everything for anyone who doubts the fast path.

**`refresh` records nothing when nothing changed.** `IndexService.refresh` scans with
the fast path and parses only files whose content or parser version changed.

- If the code changed, it commits a run exactly as `index` does.
- If not, it returns `None` and records no run.
- When the only difference is timestamps, it saves them without a run. This happens
  when a just-edited file's time becomes trustworthy, so the next check can skip it.

So an idle project costs only a scan of file metadata.

**One background indexer.** `BackgroundIndexer` owns one thread and its own SQLite
connection.

- *Explicit requests come first.* These are `POST /v1/projects/{id}/index`, which
  now returns `202` (pass `wait=true` to receive the run), and the UI's Re-index.
- *When watching, it polls.* Every registered project, or the selected ones, is
  refreshed every `interval` seconds (default 2).
- *Polling backs off.* The next check is at least `elapsed / 0.1` seconds away, so
  polling never takes more than about 10% of a core, even on a slow drive.
- *Failures are kept.* A failing project, such as an unmounted drive, is recorded
  in its activity and reported once. The thread keeps running and clears the error
  on the next success.
- *Readers keep working.* SQLite WAL lets the API's own connection keep reading
  while the indexer writes. `busy_timeout` is 30 s, so a writer waits for the other
  rather than failing.

**Polling, not OS file events.** It needs no new dependency, behaves the same on
macOS, Linux and Windows, and works on network and exFAT volumes, such as the
external SSD, where file-event APIs are unreliable or missing. The measurements below
show the cost is small. File events can later be added as a trigger for an earlier
check, without changing the model.

**Surfaces.**

- `bitroot watch [paths…] | --all [--interval N]` prints one line per real change.
- `bitroot serve --watch` runs the indexer inside the API server.
- `GET /v1/activity` reports per-project state (idle, queued or indexing), the last
  check, the last run and the last error.
- The UI shows "Watching · checked 2s ago", "Indexing" or "Not watching" next to
  Re-index. When the watcher records a run for the open project, the UI refreshes
  the overview and says what changed.

**Migrations are safe under concurrency.** The API worker and the indexer can open a
brand-new database at the same moment. Two changes make that safe:

- `migrate()` re-reads the schema version after taking the write lock, so each
  migration is applied once.
- Switching to WAL ignores `busy_timeout`, so that switch is retried briefly.

A regression test opens three connections at once, ten times over.

## Measurements

These are single runs on the development Mac. They are observations, not benchmarks.

| Measurement | Result |
| --- | --- |
| Plane (4,625 files): full re-read vs. fast-path index vs. no-change refresh | 184 ms / 109 ms / 86 ms |
| BitRoot (~100 files), same three | 12 ms / 10 ms / 9 ms |
| Saving a file to its run being recorded (BitRoot copy, 2 s interval, 6 edits) | median 1.65 s, range 1.14–1.65 s |
| Empty follow-up runs after those edits | 0 |
| Idle watching of Plane, 30 s window | 3.8% of one core |

## Consequences

- The index stays current within about two seconds of a save, with no manual step.
- The API no longer blocks during indexing.
- `IndexRun` history records only real changes. Watching does not flood it.
- A same-size edit that also keeps the file's timestamp, as with `touch -r` or some
  restores, is invisible to the fast path, as it is to git. `index --full` covers
  this case.
- One indexer runs per process. Two processes, such as `bitroot watch` alongside
  `bitroot serve --watch`, both poll. This is correct, because SQLite serialises
  writers and refresh is idempotent, but wasteful. A cross-process lock can come
  later if this is a problem in practice.
- The UI learns about changes by polling `/v1/activity` every 3 s (every 15 s when
  the tab is hidden). There are no server-sent events yet.
