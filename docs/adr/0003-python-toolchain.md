# ADR 0003 — Python 3.13 with uv, pytest, ruff and strict mypy

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

The development machine has Python 3.10–3.15 available. The default `python3` is
3.15, which is very new; native-extension wheels (notably Tree-sitter and its language
grammars, needed in Phase 2) may lag behind new Python releases.

## Decision

- Develop on **Python 3.13** (`.python-version`), support `>=3.12` in `pyproject.toml`.
- Use **uv** for environments and locking (`uv.lock` is committed for reproducibility).
- **pytest** (+ pytest-cov) for tests, **ruff** for lint/format, **mypy --strict** for types.
- Build backend: hatchling, `src/` layout so tests run against the installed package.

## Consequences

- Revisit the 3.13 pin once Tree-sitter wheels are confirmed on 3.14/3.15.
- Quality gate for every change: `uv run ruff check . && uv run mypy && uv run pytest`.
