# Codex integration plan

Status: steps 1–5 of "Effort and order" built 2026-12-05 (ADR 0033), tested
without a real Codex; steps 6 and the real-agent validations are open. The
analysis below is the original audit of 2026-12-04.

Goal from the brief: one engineering brain shared by every agent. Codex and Claude
Code should read the same BitRoot index and memories for a project, and a rule one
agent records should reach the other.

## What can be reused as it is

| Piece | Why it carries over | Evidence |
|---|---|---|
| MCP server | Standard MCP over stdio, no Claude-specific behaviour; tool results, errors and instructions are agent-neutral | `interfaces/mcp/server.py`; `test_mcp.py::test_stdio_server_speaks_only_protocol_on_stdout` |
| Agent identity and provenance | The server reads the client's name from the MCP handshake (`_client_info`, `server.py:184`) and labels sessions and recorded memories with it. Codex would appear under its own name without code changes | `test_mcp.py::test_recorded_memories_carry_agent_provenance`, `test_briefings_can_be_rated_and_sessions_are_recorded` |
| Core services | No agent-specific code below `interfaces/` (see TECHNICAL_DEBT, Architecture) | import checks in this audit |
| Codex's instruction files | `AGENTS.md` is already imported as instruction memories | `services/memory_import.py`; `test_memory_import.py` |
| One data store | Both agents' servers open the same `~/.bitroot` database (WAL, multiple readers, one writer at a time) | `storage/database.py`; `test_storage.py::test_concurrent_first_opens_migrate_once` |

## What has to change

1. **Project resolution under a global configuration.** Claude Code's MCP entry is
   per folder (`claude mcp add --scope local`), so `bitroot mcp -p <root>` is fixed per
   project. Codex keeps MCP servers in a user-level configuration, so one entry serves
   every folder. Options, in order of preference:
   - use MCP *roots* (the client states its workspace folders) when the client sends
     them;
   - else use the server's working directory (`bitroot mcp` already defaults to `.`),
     if Codex starts servers in the workspace (to verify);
   - else `--all-projects`, which costs context on every turn (ADR 0026), as a last
     resort.
   Work: `interfaces/mcp/server.py` (`base()`), with tests that simulate a client
   sending roots.
2. **A Codex agent adapter in setup.** Today `bitroot setup --agent print` only prints
   `codex mcp add bitroot -- <exe> mcp -p <root>` (`CodexCli` in `interfaces/cli/agents.py`). It
   needs detection (`codex` on PATH), the same ask-first, idempotent connection as
   Claude Code (`connect_claude`), and update-on-move behaviour. Prerequisite refactor:
   TECHNICAL_DEBT A5 (an adapter per agent).
3. **Automatic briefing for Codex.** The benchmarks showed agents rarely ask BitRoot
   unprompted; the Claude Code hook fixed that (0/16 rules broken, ADR 0030). The
   installed Codex has a `~/.codex/hooks.json`, which suggests Codex supports hooks;
   the event names, input and output format must be confirmed against Codex's
   documentation before building. Work: split `interfaces/cli/hook.py` into an
   agent-neutral briefing plus a Codex adapter and installer (TECHNICAL_DEBT A4). If
   Codex has no suitable hook, fall back to MCP server instructions plus rules on
   tool results (already built), and measure how often Codex calls BitRoot.
4. **Write access for shared memory.** Setup connects agents read-only, so neither
   agent can record a memory today. Cross-agent memory needs an explicit, asked-for
   option (`bitroot setup --allow-writes`), passed through to `bitroot mcp`. Memories
   recorded this way stay labelled as the agent's and unverified until a person verifies
   them (already enforced by the Core).
5. **A runner for Codex in the benchmarks.** `scripts/agent_bench.py` and
   `scripts/memory_bench.py` drive `claude -p`. They need a runner abstraction with a
   Codex runner (non-interactive `codex exec`, its own cost and token accounting), so
   the same tasks and checks run on both agents.
6. **Docs and UI.** README agent section, the site, and the UI's agents tab (which still
   shows a hand-written Claude command) should show both agents.

## How to validate cross-agent memory sharing

1. **Automated, no agents (CI).** Start two MCP sessions over stdio against one
   `BITROOT_HOME`, with client names `claude-code` and `codex`, writes allowed.
   Session A records a constraint anchored to a file; session B's `retrieve_context`
   and `retrieve_memory` return it with author `claude-code` and confidence
   `asserted`; then the reverse. Also: concurrent use of both sessions does not
   corrupt the database (`bitroot doctor` clean).
2. **Real agents, scripted.** In a fixture repository, Claude Code (writes on) is told a
   rule and asked to record it; a fresh Codex session then gets a task that would break
   it. Check the diff deterministically, as `memory_bench.py` does.
3. **Benchmark parity.** Run the memory benchmark with Codex: `none`, `claude_md` (or
   `AGENTS.md`), `hook` (if Codex hooks exist), `forced`. Success means Codex keeps rules
   at the rate Claude Code does with the same BitRoot store.
4. **Provenance check.** In the UI and `bitroot memory list`, every memory shows which
   agent recorded it, and agent memories are not verified until a person verifies them.

## Effort and order

1. Refactors A4 and A5 (no behaviour change; tests must stay green). **Done
   2026-12-05:** `interfaces/briefing.py`, `interfaces/cli/agents.py`.
2. Project resolution by roots or working directory, with tests. **Done:** working
   directory (`bitroot mcp` without `-p`); roots are deprecated in the 2026-07-28 MCP
   specification, so they are not used.
3. Codex adapter in setup, plus the `--allow-writes` option for both agents.
   **Done:** `bitroot setup --agent codex` (`CodexCli`). `--allow-writes` in setup waits
   for the memory-writing policy (execution plan step 5).
4. Cross-agent memory test (validation step 1). **Done:**
   `test_mcp.py::test_a_memory_one_agent_records_reaches_another_over_stdio` (one
   direction; the server code is agent-neutral, so the reverse is the same path).
5. Codex hook adapter, if Codex supports one. **Done:** Codex documents
   `UserPromptSubmit` in `$CODEX_HOME/hooks.json`; `bitroot hook install --agent codex`.
6. Codex runner in the benchmarks; run validation steps 2 and 3. **Open:** needs the
   Codex CLI installed (product-owner decision) and a Codex account.

Product-owner decisions (execution plan, 2026-12-05): CLI and MCP first; agents suggest
memories and people approve them by default (ADR 0034).
