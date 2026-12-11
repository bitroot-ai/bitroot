# ADR 0017: Context queries, ratings and agent sessions

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

The blueprint names two entities that did not exist yet, the *Context Query* and the
*Agent Session*, and asks for "context quality evaluation". The acceptance test
(ADR 0014) measures retrieval against git history, which is a proxy. There was no way
to learn whether a context package actually helped the person or agent who asked.

## Decision

**Record every context package** produced by an interface (CLI, API, MCP, and the UI
through the API) in `context_queries` (migration 0009):

- the task text, interface, duration and the index run it was answered from;
- references to what was returned (`path::symbol` refs, file paths, memory ids), never
  file contents or snippets;
- the number of warnings.

`Core.brief` is the single place that records. The API's `record=false` skips it; the
UI uses that for "Copy as Markdown", so one briefing is logged once.

**Ratings.** `useful`, `partly` or `not_useful`, with the rater's name and an optional
note (max 2000 characters). Rating again replaces the rating. Ratings are opinions and
are reported as such ("useful share of rated"), not as accuracy.

- CLI: `bitroot history rate <id-prefix> <rating>`.
- API: `POST /v1/projects/{id}/context-queries/{qid}/rating`.
- MCP: `rate_context`. It is registered even in read-only mode: it writes only to
  BitRoot's own history, never to memory or the repository.
- UI: buttons under each briefing.

**Agent sessions.** An MCP server process starts a session on its first tool call,
records the client name and version the client reports, counts tool calls and ends
the session on shutdown. Context queries made in it carry its id.

**Quality summary.** `bitroot history quality` and `GET .../context-quality`: query
counts per interface, ratings, median time, sessions, and the tasks rated not useful.

**Privacy and size.**

- Local only, in the same database; nothing leaves the machine.
- `BITROOT_HISTORY=off` stops recording sessions and queries. Rating already-recorded
  queries still works.
- The newest 5000 unrated queries per project are kept; rated ones are always kept,
  because they are the evaluation data.
- Task text is stored as typed. It can contain what the person typed about their work,
  which is why recording can be switched off.

## Consequences

- Context quality can now be measured from real use, next to the git-history proxy.
- Ratings depend on people and agents bothering to rate; an unrated history still
  gives usage and latency.
- The stored references show what was returned at the time; they are not re-checked
  when the code changes.
- Rejected alternative: storing the full package. It would duplicate source code
  in the history and grow quickly; the references are enough to reproduce and judge
  a package against the commit recorded with its index run.
