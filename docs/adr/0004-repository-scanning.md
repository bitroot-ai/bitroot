# ADR 0004 — Repository scanning and the file index

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

Phase 2 needs a deterministic, local way to decide which files make up a project,
fingerprint them, and notice what changed between runs. The result must be identical
across machines and must never index secrets the developer has excluded.

## Decision

**Listing.** If the root is inside a git work tree, list files with
`git ls-files -z --cached --others --exclude-standard` (tracked + untracked,
honouring every `.gitignore`, `.git/info/exclude` and the global excludes file
exactly as git does). Otherwise walk the filesystem with `os.walk` and apply nested
`.gitignore` files using `pathspec`, with git's precedence (deeper files override
shallower ones, last match wins). The run records which `source` was used.

**Built-in rules** (both modes): dependency, build-output and cache directories
(`node_modules`, `.venv`, `dist`, `build`, `target`, `__pycache__`, …) are excluded
silently; lockfiles, minified bundles and compiled artefacts are skipped as
`generated`; files over 1 MiB as `too_large`; files with a NUL byte in their first
8 KiB as `binary`. Symlinks are never followed (they may point outside the project).

**Fingerprint.** SHA-256 of the file's bytes, plus size, mtime and a language id from
a fixed filename/extension table. Content identity is the hash — mtime-only changes
(e.g. `git checkout`) do not count as modifications.

**Storage.** `files` holds the current snapshot per project; `index_runs` records
every run (status, source, scanner version, added/modified/deleted/unchanged counts,
skip counts, error). A run row is written *before* scanning, so crashes are visible;
the snapshot update and run completion commit in one transaction. Each file records
`first_seen_run_id` and `last_changed_run_id` for provenance and future staleness
detection.

**Safety.** If a project's root is missing (unmounted SSD, moved repo), indexing
fails with `invalid_path` instead of recording every file as deleted.

## Consequences

- Git mode and filesystem mode produce the same file list for the same tree
  (covered by tests).
- Directory names like `build/` or `vendor/` are excluded even if a project keeps
  real source there; per-project configuration of rules is a likely follow-up.
- Every file is re-read and re-hashed on each run. Measured on an M4 MacBook
  (one run each, warm disk cache): Flutter SDK, 15.3k files — 2.9 s first index,
  0.7 s re-index. A size+mtime shortcut can be added if real usage needs it.
- `SCANNER_VERSION` must be bumped whenever listing, exclusion, language or
  fingerprint rules change, so stored runs say which rules produced them.
- Deleted files are removed from `files`; historical file state will come from git
  integration (Phase 7) rather than being duplicated here.
