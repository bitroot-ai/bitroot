# BitRoot Core — Architecture

BitRoot's Core is a **modular monolith** in Python with strict, one-directional layers.
Every user-facing surface (CLI, HTTP API, MCP server, desktop/web/mobile apps) is an
*interface* that calls the same application services. No business logic lives in an
interface.

```
 interfaces/  cli (Typer) · api (FastAPI, later) · mcp (later)      ← thin adapters
      │
      ▼
 core.py      Core facade: wires settings + storage + services       ← single entry point
      │
      ▼
 services/    use cases: Project, Index, Structure, Memory services (Context… next)
      │
      ▼
 storage/     SQLite repositories + versioned SQL migrations         ← only place SQL lives
 scanner/     read-only file listing + fingerprinting (no storage)
 parser/      pure (path, bytes) → symbols + imports, via Tree-sitter
      │
      ▼
 domain/      immutable models, error codes, serialization           ← pure, no I/O
```

**Dependency rule:** a layer may import only the layers below it. `domain` imports nothing
from BitRoot. Interfaces never import `storage` directly.

## Module map (current and planned)

| Brief module               | Package                          | Status        |
|----------------------------|----------------------------------|---------------|
| Project Structure Store    | `storage/`, `services/projects`  | projects, files, runs, symbols, imports |
| Repository Scanner         | `scanner/` + `services/indexing` | done (ADR 0004); Go packages in build-named folders (ADR 0023) |
| Code Parser (Tree-sitter)  | `parser/` + `services/structure` | Python, TS/JS (ADR 0005), Go (ADR 0022) |
| Git history                | `vcs`, `services/git_history`, `storage/git_history` | commits, file history, co-change (ADR 0019) |
| HTTP routes                | `parser/routes`, `services/structure` | FastAPI/Flask, Django, Express-style, Next.js (ADR 0018); Go net/http and router styles (ADR 0022) |
| Relationship Graph         | `services/resolver`, `services/relationships`, `storage/relationships` | done (ADR 0008) |
| Engineering Memory Engine  | `domain/memory`, `services/memory`, `services/memory_import`, `services/memory_transfer`, `storage/memory` | done (ADR 0006); import of instruction files and ADRs (ADR 0021); export and load, backup before migrations (ADR 0032); agents suggest, people approve, policy per project and kind (`services/memory_review`, ADR 0034) |
| Context Retrieval Engine   | `services/search`, `services/search_index`, `storage/search` | done (ADR 0007, 0015); recent git activity boost (ADR 0020); file words scored by rarity (ADR 0025); memories ranked by text and anchors, including imported modules (ADR 0031) |
| Change Impact Engine       | `vcs`, `services/changes`, `domain/changes` | done (ADR 0009) |
| Continuous intelligence    | `continuous`, `services/indexing` | polling + stat fast path (ADR 0013) |
| Consistency checks         | `services/doctor`                | doctor, interrupted-run recovery (ADR 0016) |
| Context history            | `services/history`, `storage/history` | context queries, ratings, agent sessions (ADR 0017) |
| Acceptance test            | `acceptance`                     | 7 blueprint steps on real repos (ADR 0014) |
| Agent benchmark            | `scripts/agent_bench.py`         | Claude Code with vs without BitRoot on past commits (ADR 0024) |
| Memory benchmark           | `scripts/memory_bench.py`        | do agents keep team rules: none, docs, CLAUDE.md, BitRoot, hook (ADR 0027, 0030); `recall` at 20 and 300 rules (ADR 0031) |
| Agent access (MCP)         | `interfaces/mcp`                 | stdio, read-only by default (ADR 0010); small tool definitions (ADR 0026) |
| Setup                      | `interfaces/cli/setup`, `install.sh` | one-step install and project setup; agent settings stay in the CLI (ADR 0028); hosted installer (ADR 0029); briefing hook, rules on MCP results (ADR 0030); adapters for Claude Code and Codex, one prompt hook for both (ADR 0033) |
| HTTP API                   | `interfaces/api`                 | v1, loopback + token (ADR 0011) |
| Browser UI                 | `interfaces/api/ui`              | static, served by `bitroot serve` (ADR 0012) |
| Desktop app (Tauri)        | —                                | not started; would wrap the browser UI |

Audit of 2026-12-04: [implementation status](IMPLEMENTATION_STATUS.md),
[technical debt](TECHNICAL_DEBT.md), [product gaps](PRODUCT_GAPS.md),
[Codex integration plan](CODEX_INTEGRATION_PLAN.md), [next milestones](NEXT_MILESTONES.md).

## Contracts every interface relies on

- **Errors** derive from `BitrootError` and carry a stable `code` (`project_not_found`,
  `invalid_path`, …). Interfaces map codes to exit codes / HTTP statuses / MCP errors.
- **Serialization** goes through `domain.serialization.to_jsonable`, so CLI `--json`,
  the HTTP API and MCP tools emit the same shapes (MCP drops nulls and internal hashes/ids to save
  agent context; ADR 0010).
- **Timestamps** are timezone-aware UTC, ISO-8601 on the wire. **IDs** are opaque hex
  UUIDs (globally unique, so future sync between machines does not need re-keying).
- **Paths** are stored absolute and symlink-resolved.

## Data location

All state lives under `BITROOT_HOME` (default `~/.bitroot`) in a single SQLite database,
`bitroot.db`. BitRoot never writes into analysed repositories. See ADR 0002.

## Differences from Product Architecture v1

The PDF blueprint asks that departures be recorded rather than drift silently:

- **Build order.** Context intelligence (search, context packages) was built before
  relationship intelligence; the blueprint orders them the other way. Relationships
  now exist and feed context packages, so the order no longer affects the result.
- **One database for all projects** (ADR 0002) instead of one per project. Chosen for
  cross-project knowledge and an "all projects" view; splitting is a storage-layer
  change. Confirmed by the product owner (2026-12-04).
- **Package layout** is `domain/storage/services/interfaces` rather than
  `domain/application/intelligence/infrastructure`; the dependency rule is the same.
- **Not yet built from the data model:** Evidence as a separate entity, persisted Git
  change records (impact reports are computed on demand from git and the index),
  persisted context queries/packages, agent sessions; memory kinds lack
  `fact`/`observation` (`note` covers them).

## Decision records

See [`docs/adr/`](adr/).
