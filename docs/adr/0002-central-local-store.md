# ADR 0002 — Central local store in a single SQLite database

- **Status:** Accepted; confirmed by the product owner on 2026-12-04
- **Date:** 2026-12-03

## Context

BitRoot needs to remember many projects ("One brain. Every agent. Every project."),
must treat source code as sensitive, and must not silently modify user data.

Options considered:

1. **Per-repo `.bitroot/` directory** — travels with the repo, but writes into user
   repositories, risks being committed (leaking indexed code/memories), and makes a
   desktop "all my projects" view require scanning the disk.
2. **Central home, one DB per project** — strong isolation, but cross-project queries
   (shared memories, conventions) need multi-DB attach logic.
3. **Central home, one SQLite DB for all projects** — every row scoped by `project_id`.

## Decision

Option 3. State lives in `$BITROOT_HOME/bitroot.db` (default `~/.bitroot`). Projects
are located by resolving the working path to the registered root that contains it.
Nested projects are rejected so every file has exactly one owner.

Schema changes use numbered SQL migrations tracked by `PRAGMA user_version`; each runs
in one transaction with its version bump. A database newer than the running code is
refused rather than downgraded.

## Consequences

- BitRoot writes nothing into analysed repositories.
- `BITROOT_HOME` can point at the external SSD without code changes.
- Moving a repository on disk breaks the path link; a later "relink" command or a
  git-based project identity can address this.
- If a single file becomes a bottleneck (unlikely for local use), splitting to
  per-project databases is a storage-layer change only.

## Confirmation (2026-12-04)

The blueprint asks for one SQLite database per indexed project. The product owner
confirmed this departure: BitRoot keeps one database for all projects, for
cross-project knowledge and the "all projects" view. Splitting it remains a
storage-layer change if it is ever needed.
