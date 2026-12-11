# ADR 0063: Observed knowledge from build files and fix commits

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Step 5 of the engineering-memory roadmap (`docs/ENGINEERING_MEMORY_AUDIT.md`). Agents
suggest what they learn (ADRs 0059 and 0060), but some knowledge is already in the
repository, written down by nobody: how to check a change, and what was fixed. The
core has no AI, so finding it must be deterministic.

## Decision

`bitroot memory observe [--dry-run]` suggests:

- **Check commands** found in indexed `package.json`, `pyproject.toml` and `Makefile`
  files. Each file gives one `instruction` suggestion anchored to that file, with the
  file as evidence:
  - for `package.json`, the test, lint, typecheck, check, format and build scripts, run
    with pnpm, yarn, bun or npm depending on the lock file;
  - for `pyproject.toml`, pytest, ruff, mypy and pyright, with `uv run` when uv is used;
  - for a `Makefile`, the matching targets.
- **Fix commits.** Among the last 300 commits that touched 1 to 5 files, those whose
  subject says they fix something (it starts with "fix", "hotfix" or "revert", or
  names a bug, crash, regression, race or leak). Each becomes a `fix` suggestion,
  anchored to the indexed files it changed, with the commit as evidence.

Everything is `SourceType.SYSTEM` by "bitroot", tagged `observed`. It always waits for
a person, even where the project's policy records that kind directly. Running it again
does not suggest anything a person already saw, including what they rejected.

## Consequences

- It runs only when asked. Running it on every index is a later choice, after testers
  say whether the suggestions are worth reviewing.
- CI files are not read yet, because YAML would need a new dependency.
- The fix filter is conservative. On BitRoot's own history it found 1 fix in 300
  commits, because most subjects here do not start with "Fix". Missed fixes cost
  nothing; noisy ones cost review time.
