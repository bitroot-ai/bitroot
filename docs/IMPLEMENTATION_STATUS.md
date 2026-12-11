# Implementation status

Audit of 2026-12-04, at commit `a18165e` plus uncommitted work (compact hook briefing,
memory-benchmark scale variant). Every status below rests on source, tests or a
recorded measurement; "complete" means implemented, tested and exercised on real
repositories, not only that a module exists.

**Evidence base.** 325 tests pass (`.venv/bin/python -m pytest`, 19.5 s); line
coverage 94% overall (lowest: `interfaces/cli/history.py` 66%,
`interfaces/cli/app.py` 78%, `interfaces/cli/changes.py` 79%; all of `domain/` and
most of `storage/` 100%). ruff and mypy `--strict` are clean. Measurements come from
the ADRs and benchmark runs on Plane (open source, 4,625 files), four private
repositories and this repository.

Legend: **Complete** · **Partial** (works, with a named gap) · **Missing** ·
**Unreliable** (works in tests, known to fail or underperform in practice).

## Intelligence Core

| Component | Status | Evidence | Known limits |
|---|---|---|---|
| Foundations (layered monolith, Core facade, config) | Complete | `core.py`, `config.py`, ADR 0001–0003; `tests/test_storage.py`, `tests/test_project_service.py` (15) | — |
| Project registry | Partial | `services/projects.py`; nested/containing projects refused, symlinks resolved (`test_project_service.py`) | No way to unregister or move a project (no command, API or service method) |
| Repository scanning | Complete | `scanner/`, `services/indexing.py`, ADR 0004; `test_scanner.py` (15), `test_indexing.py` (13) | Git-aware and walk modes; binary/generated files skipped |
| Parsing (tree-sitter) | Complete for Python, TS/JS, Go | `parser/python.py`, `typescript.py`, `go.py`, ADR 0005/0022/0023; `test_parser_*.py`, `test_go.py`; acceptance: <2% of parseable files fail (ADR 0014) | Other languages are tracked and searchable by path only |
| HTTP routes | Complete for listed frameworks | `parser/routes.py`, ADR 0018/0022; `test_routes.py` (9) | Framework dispatch beyond FastAPI/Flask/Django/Express/Next.js/Go routers is invisible |
| Local storage and migrations | Complete | `storage/database.py` (WAL, versioned, refuses newer schema), 12 migrations; `test_storage.py` incl. failed migration rolls back, concurrent first open, upgrade paths | Backup before each upgrade, last 3 kept (ADR 0032) |
| Agent memory suggestions and approval | Complete | `services/memory_review.py`, `storage/suggestions.py`, migration 0013, ADR 0034; `test_memory_review.py` (9), MCP and API tests | No bulk approval, notifications or editing a suggestion before approval |
| Engineering memory and provenance | Complete | `domain/memory.py`, `services/memory.py`, `storage/memory.py`, ADR 0006/0016; `test_memory.py` (19): provenance, agent memories never verified by default, supersede atomic, retract keeps record, overlaps | Export and load as JSON from the CLI (ADR 0032); no sync, not in the API or UI |
| Memory freshness | Complete | anchors re-checked against symbol/file hashes (`test_memory.py`: symbol vs file anchors, renamed/deleted, ageing, verify re-baselines) | — |
| Memory import (CLAUDE.md, AGENTS.md, ADRs) | Complete | `services/memory_import.py`, ADR 0021/0048; `test_memory_import.py` (9), API preview-then-record test | Imported sections are anchored to the project files they name (ADR 0048). Briefings from imported rules, seven recall sets at ~300 rules: target 40/56 when sections name their files, 39/56 when none do (27/56 before 0.1.0b3; 51/56 for rules added directly); a high-severity section that names no file is found less often (19/29, was 24/29) |
| Relationship intelligence | Partial | `services/resolver.py` (1,141 lines), `services/relationships.py`, ADR 0008; `test_relationships.py` (18); acceptance samples 40 resolved links per kind whose source text names the target (ADR 0014); 0.2% callee/target name disagreement on Plane (ADR 0008) | **No labelled ground truth**: precision/recall unmeasured; dynamic dispatch, DI and signals not followed |
| Context retrieval and briefings | Partial | `services/search.py`, `search_index.py`, `storage/search.py`, ADR 0007/0015/0020/0025/0031/0036/0039/0041/0043/0044/0046/0047; `test_search.py` (46). Plane: changed file in top 5 for 65% of past commits; briefing 63 ms median (ADR 0015/0025) | **Memory ranking at scale is partial**: with 300 rules the rule a task needs reaches the briefing in 6/8 tasks (was 4/8; 8/8 with 20 rules), `memory_bench.py recall`, ADR 0031. **Held-out set (not used for tuning): 6/8 at 38 and at 294 rules, below the 7/8 target; 39 of 64 rules shown did not apply** (`recall_eval.py`, ADR 0035). Concern matching (ADR 0036) brought the development sets to 8/8 and 7/8, but **a second held-out set scored 5/8 at 38 and 294 rules, with 70% of rules shown not applying**. ADR 0039 (rules sharing only the task's file rank lower): development sets 43/48 (was 40/48); the real pilot's first briefing lost one checked rule (14/21); **third held-out set: 7/8 at 38 and 294 rules** (the earlier ranking also 7/8; 63% of rules shown do not apply). ADR 0041 (rules about changes in general, such as "every feature gets tests", appended in up to 4 slots): **fourth held-out set, 294 rules: process-rule recall 22/34 (was 1/34), the tests rule in 7/8 briefings (was 0/8), target 6/8 (was 3/8)**; more false positives (54 of 96 shown) and longer briefings; earlier sets unchanged or better. ADR 0043 (rules tagged `severity:high` taken before the per-file cap and limit, up to half the limit; set with `memory add --severity high` or from emphasis in rules files): **fifth held-out set, 320 rules: high-severity recall 11/14 (was 9/14; bar 13/14 not met), target 8/8 (was 7/8)**; the remaining misses lose to other high-severity rules that do not apply. ADR 0044 (the other high-severity rules on code the task reaches listed by title, up to 8): **sixth held-out set, 320 rules: high-severity recall 10/12 (was 9/12; bar 11/12 not met), target 8/8, false positives 57 of 95 shown (was 43 of 79)**. More than half of the rules shown do not apply on every set. ADR 0046: local embedding similarity (`bge-small`) added to the ranking in 20 ways on the six development sets improved none (target 42/48 at best, the same as now); not adopted. ADR 0047 (rule scope: every change, or kinds of change such as database, API, user-facing text; `memory add --scope`): **seventh held-out set, 297 rules: every-change rules 32/32 (was 17/32), high-severity 3/3, target 7/8 (was 5/8); rules about one kind of change 5/8 (bar 6/8 not met)**; development sets 44/48. P1.5's offline acceptance is met on one held-out set, for rules added directly; ADR 0048 measured and fixed the import path (see Memory import); the agent comparison on the import path (ADR 0050, 288 runs) found BitRoot not worse than a rules file at ~300 rules, not shown at 10 |
| Change-impact analysis | Complete | `services/changes.py`, `vcs.py`, ADRs 0009, 0049; `test_changes.py` (23): moved code, renames, staged/committed/untracked, import-only edits, related tests, memories to review | Reports candidates, never predicted failures (by design) |
| Git history | Complete | `services/git_history.py`, ADR 0019/0020; `test_git_history.py` (9) | — |
| Continuous indexing and freshness | Complete | `continuous.py` (polling with back-off, coalesced requests), ADR 0013; `test_continuous.py` (12), racy-edit test in `test_indexing.py` | Polling, not OS file events (deliberate) |
| Interrupted-run recovery and consistency | Complete | `services/doctor.py`, ADR 0016; `test_doctor.py`: interrupted runs recovered, derived data repaired; `test_indexing.py`: failure mid-write rolls back, unmounted root never wipes the index | Two unexplained transient `bitroot index` failures during concurrent benchmark runs (2026-12-04); stderr was not captured, both re-ran cleanly |
| Context history and ratings | Complete | `services/history.py`, ADR 0017; `test_history.py` (7) | Ratings are rarely given in practice; no UI for them |

## Interfaces

| Component | Status | Evidence | Known limits |
|---|---|---|---|
| CLI | Complete | `interfaces/cli/` (setup, claude, hook, memory, graph, changes, history, doctor, acceptance, serve, watch, mcp); `test_cli.py`, `test_setup.py` (11), `test_hook.py` | Lowest-covered layer (66–79% in three files) |
| MCP server | Complete | `interfaces/mcp/server.py`, ADR 0010/0026/0030; `test_mcp.py` (14): read-only by default, stdout is protocol only, agent provenance, stable error codes, rules on results | Tested with Claude Code only |
| Claude Code integration | Complete | `interfaces/cli/setup.py` (asks, idempotent, `--scope local`), `interfaces/cli/hook.py` (prompt hook, installer); ADR 0028/0030; memory benchmark 0/16 rules broken with the hook | Agents are connected read-only; to let them suggest memories, `--allow-writes` is added by hand (setup has no option yet) |
| Codex integration | Complete, checked once with Codex CLI 0.174.0 | `CodexCli` in `interfaces/cli/agents.py`; `CODEX_HOOK` in `interfaces/cli/hook.py`; ADR 0033 | Real Codex used BitRoot's MCP tools and received the briefing hook after the user trusted and enabled it in `/hooks`; one task followed the timestamp rule. No Codex benchmark yet |
| Other agents (Cursor, Gemini CLI, Copilot, Windsurf, OpenCode) | Built, each checked with the real agent | `JsonConfigAgent` in `interfaces/cli/agents.py`; `GEMINI_HOOK`, `COPILOT_HOOK`, `CURSOR_HOOK` in `interfaces/cli/hook.py`; ADR 0038, 0056; `test_agents_json.py` | Gemini, Copilot CLI, Cursor: per-prompt briefing; Windsurf, OpenCode: MCP only (their prompt hooks cannot add context). Results in `docs/CROSS_AGENT_VALIDATION.md` |
| HTTP API (v1) | Complete | `interfaces/api/app.py`, `security.py`, ADR 0011; `test_api.py` (18): token, host check, no CORS, path escape refused, memory lifecycle | No OpenAPI document published for clients (interactive docs are off by design) |
| Browser UI | Partial | `interfaces/api/ui/app.js` (1,128 lines): overview, ask, code, memory, changes, agents; `test_api.py` checks strict CSP and no HTML injection | No doctor, ratings, sessions or dependency-path views; no relationship graph; agents tab out of date (see PRODUCT_GAPS) |
| Installer and setup | Complete (macOS, Linux) | `scripts/build_installer.py`, `scripts/installer/install.sh.in`, ADR 0029; verified by installing from the live URL into scratch folders | No Windows installer; not on PyPI |
| Desktop app | Missing (deferred by the brief) | — | — |

## Validation

| Item | Status | Evidence |
|---|---|---|
| Acceptance test (brief §12) | Complete | `acceptance.py`, `bitroot acceptance`, ADR 0014; `test_acceptance.py` (5); 5 real repositories |
| Agent benchmark (cost) | Complete | `scripts/agent_bench.py`, ADR 0024/0026/0030: 18 past commits; no cost change with BitRoot in any condition |
| Memory benchmark (rules kept) | Synthetic: complete. Real code: **not supported with rules added directly** (ADR 0040); **not worse at ~300 imported rules** (ADR 0050) | `scripts/memory_bench.py`, ADR 0027/0030: 0/16 broken with the hook, as with CLAUDE.md (20 rules). ADR 0031, `memory-mb-scale.jsonl`: at 300 rules the targeted rule was broken 0/16 with CLAUDE.md and 0/16 with the hook (any checked rule 0/16 and 1/16), median input tokens 93.0k vs 33.1k. **Real repositories (ADR 0040, `real-full.md`, 240 runs, pre-registered): claim not supported.** At ~300 rules BitRoot 31/138 broken vs a rules file 4/144 (+19.7 points, upper bound +25.0, limit +5); at 10 rules 27/138 vs 5/142. Mostly B9 (no tests added; B9 rarely briefed) and rules cut by the per-file cap; the agent called MCP 3 times in 96 runs. BitRoot used 49% fewer median input tokens. **Second evaluation (ADR 0050, `real-import.md`, 288 runs, pre-registered, rules imported by `bitroot setup`, 0.1.0b3): at ~300 rules BitRoot 12/166 broken vs a rules file 14/169 (−1.1 points, upper bound +1.3): not worse, at 46% fewer median input tokens; at 10 rules 14/165 vs 10/168 (upper bound +6.0): not shown.** New tasks, but the same rules as ADR 0040; Claude Code only |
| Larger repositories | Missing | Largest measured: Plane, 4,625 files (index 4.4 s, briefing 63 ms). Nothing above ~5k files |
