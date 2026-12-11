# Technical debt

Audit of 2026-12-04. Ordered by risk within each section. "Fix" is a proposal, not
done work.

## Architecture

The layering holds where it matters (checked by searching imports):

- No module outside `interfaces/` imports Typer, FastAPI, Starlette, Uvicorn or the MCP
  SDK, and none imports `bitroot.interfaces`.
- Vendor names outside `interfaces/` appear only as data: file names to import in
  `services/memory_import.py` (`CLAUDE.md`, `.cursorrules`) and an example author in a
  comment (`domain/memory.py:62`). Claude Code and Codex logic lives only in
  `interfaces/cli/agents.py` and `interfaces/cli/hook.py`.
- `domain/` imports only other `domain/` modules.
- Interfaces never reach into Core private members.

Shortcuts found:

| # | Debt | Where | Risk | Fix |
|---|---|---|---|---|
| A1 | `MemoryFilter`, a query type, lives in storage, so all three interfaces import from `bitroot.storage` | `storage/memory.py`; imported by `interfaces/mcp/server.py:38`, `interfaces/cli/memory.py:24`, `interfaces/api/app.py:42` | Low: interfaces now depend on the storage layer's module layout | Move it to `domain/memory.py`; re-export for one release |
| A2 | A few raw SQL statements in services | `services/relationships.py:373` (graph fingerprint), `services/doctor.py:162–200` (integrity checks, counts) | Low: storage changes can break services silently; doctor is legitimately storage-aware | Move the fingerprint query into `storage/relationships.py`; leave doctor as a documented exception |
| A3 | Services hold the SQLite connection to run `transaction(...)` | `services/indexing.py`, `services/relationships.py` | Low and deliberate (one database, ADR 0001/0002) | Keep; document as the unit-of-work boundary |
| A4 | The hook's briefing composition is mixed with Claude Code's output format and the settings installer in one file | `interfaces/cli/hook.py` (331 lines) | Medium: blocks reuse for Codex hooks | **Done (2026-12-05):** `interfaces/briefing.py` (agent-neutral) + `cli/hook.py` (Claude Code's event format and installer) |
| A5 | Agent setup knowledge is one module with Claude Code special-cased | `interfaces/cli/setup.py` (`connect_claude`, `Agent` enum) | Medium: each new agent grows conditionals | **Done (2026-12-05):** `AgentAdapter` protocol in `cli/agents.py` (add command, connect, install hook); Claude Code and Codex (print only) adapters |
| A6 | Largest modules | `services/resolver.py` 1,141 lines; `services/changes.py` 676; `interfaces/cli/app.py` 637; `interfaces/mcp/server.py` 625 | Medium for resolver (language heuristics share one file) | Split the resolver per language when adding the next language, not before |

## Reliability

| # | Debt | Evidence | Risk | Fix |
|---|---|---|---|---|
| R1 | **Memory ranking does not scale.** Briefings take the top 8 memories by text match, then add memories anchored to relevant code only if slots remain. Generic task words ("edit", "add", "code") and path fragments ("shopcore", "py") match unrelated rules | `services/search.py` `context()` (lines ~175–195); `memory_bench.py recall`: target rule in the briefing 8/8 tasks with 20 rules, 4/8 with 300 | **High**: memory is BitRoot's measured differentiator | **Partly fixed (ADR 0031):** 6/8 at 300 rules, 8/8 at 20. Left: rules reachable only through imports that tie with other imported-module rules, and new modules with no matching code. Needs held-out tasks before more tuning |
| R2 | Two transient `bitroot index` failures (exit 1) during concurrent benchmark runs; both re-ran cleanly; stderr not captured | `scripts/memory_bench.py` and `scripts/agent_bench.py` call `subprocess.run(..., capture_output=True, check=True)` and drop stderr | Medium: an unexplained failure in the indexer. Likely cause (unconfirmed): `uv run` re-syncing the shared virtualenv during the runs | Benchmarks must log stderr on failure; then reproduce under concurrent load |
| R3 | No database backup before migrations; migration 0012 rebuilds a table | `storage/database.py`; `migrations/0012_hook_interface.sql` | Medium: migrations are transactional and tested, but a bug in a future migration would hit the only copy of hand-recorded memories | **Done (ADR 0032):** `VACUUM INTO` copy before any upgrade, last 3 kept; no upgrade without a copy |
| R4 | No export of memories | no command or endpoint | Medium: hand-recorded knowledge cannot be backed up, moved or shared except by copying the whole database | **Done (ADR 0032):** `bitroot memory export` / `load` (JSON, provenance kept, trust never raised); not yet in the API or UI |
| R5 | Relationship accuracy has no ground truth | ADR 0008: "there is no labelled ground truth yet" | Medium: impact reports can miss callers (dynamic dispatch, DI) without anyone knowing the rate | Label a sample (e.g. 200 call sites on Plane) and track precision and recall |
| R6 | Untested scale beyond ~5k files | largest run: Plane 4,625 files | Medium: monorepos are the target users of memory at scale | Benchmark indexing, refresh and briefing latency on 20k and 100k files |
| R7 | Benchmarks are small | one model (Sonnet), 18 tasks, 8 rule tasks × 2 repetitions | Medium: differences of one or two runs are noise (ADR 0027) | Repeat key conditions; add a second model; add tasks |
| R8 | CLI is the least-tested layer | coverage 66% `cli/history.py`, 78% `cli/app.py`, 79% `cli/changes.py` | Low | CLI smoke tests for every command's `--json` path |

## Security and privacy (no debt found that needs action now)

- The HTTP API listens on loopback, checks the Host header, needs a token in a private
  file, sends no CORS headers and serves no interactive docs (`interfaces/api/security.py`;
  `test_api.py`: token, foreign host, no CORS, token file mode, path escape refused).
- The UI is served with a strict content-security policy, and its code never builds HTML
  from strings (`test_api.py::test_ui_code_never_injects_html`).
- The MCP server is read-only unless started with `--allow-writes`. Even then an agent's
  memory is a suggestion until a person approves it (unless the project's policy records
  that kind directly), and no agent or system memory can enter as verified (ADR 0034;
  `test_memory_review.py`)
  (`test_mcp.py::test_tools_are_read_only_unless_writes_are_allowed`,
  `test_memory.py::test_non_human_memories_are_never_verified_by_default`).
- BitRoot never writes into analysed repositories. The hook writes Claude Code's *user*
  settings only after confirmation, keeps a backup and refuses unparseable files
  (`test_hook.py`).
- Tests isolate `BITROOT_HOME` and `CLAUDE_CONFIG_DIR` (`tests/conftest.py`), after an early
  version of the hook tests wrote to the developer's real `~/.claude/settings.json`
  (found and reverted the same day).

## Do not touch without a measured reason

These are stable, well tested and measured. Changing them risks regressions the
benchmarks would catch only late:

- `storage/database.py` migration runner and the existing migration files (never edit a
  shipped migration).
- `services/changes.py` change classification (20 tests, ADR 0009).
- Search ranking for code and files (`services/search.py` code paths, ADR 0015/0020/0025),
  as distinct from memory ranking (R1): tuned against recorded recall numbers.
- MCP tool definitions' size (ADR 0026: cut 47% to reduce per-turn cost); any new tool
  or parameter must be measured against `test_tool_definitions_stay_small`.
- Security behaviour of the API (`interfaces/api/security.py`).
