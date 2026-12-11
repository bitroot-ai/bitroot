# ADR 0033: Connect Codex through its own MCP command and prompt hook

- **Status:** Accepted (checked against Codex CLI 0.174.0 on 2026-12-05; see Verification)
- **Date:** 2026-12-05

## Context

The execution plan asks for one engineering memory shared by Claude Code and Codex,
CLI and MCP first, without assuming that Claude Code features exist in Codex
(CODEX_INTEGRATION_PLAN). From Codex's documentation:

- MCP servers are user-level: `codex mcp add NAME [--env K=V] -- CMD ARGS` writes
  `[mcp_servers.NAME]` into `$CODEX_HOME/config.toml` (default `~/.codex`). One entry
  serves every folder Codex is opened in; there is no per-folder scope like Claude
  Code's `--scope local`.
- Hooks live in `$CODEX_HOME/hooks.json`, in the same shape as Claude Code's
  (`{"hooks": {"UserPromptSubmit": [{"hooks": [{type, command, timeout}]}]}}`,
  timeout in seconds). `UserPromptSubmit` may return
  `hookSpecificOutput.additionalContext`. Codex runs a new or changed hook only after
  the user reviews it with `/hooks`.
- MCP roots, the protocol's way for a client to say which folder it works in, are
  deprecated in the 2026-07-28 specification, so BitRoot does not rely on them.

## Decision

- **Project by working directory.** `bitroot mcp` without `-p` serves the project
  that contains the directory the agent starts it in (it already searched upwards).
  `-p` stays for Claude Code's per-folder entry and for clients that start servers
  elsewhere. Codex's entry is `codex mcp add bitroot -- <bitroot> mcp`.
- **A `CodexCli` adapter** (`interfaces/cli/agents.py`) beside `ClaudeCode`:
  `bitroot setup --agent codex`. It is unavailable (with the command shown) if
  `codex` is not on PATH; already connected if `config.toml` has a `bitroot` entry
  with the same command, `["mcp"]` and environment; otherwise it shows the command and
  asks first, and to replace an old entry runs `codex mcp remove bitroot`, then
  `codex mcp add`. BitRoot reads Codex's `config.toml` but changes it only through
  `codex mcp`.
- **The same briefing hook.** `interfaces/cli/hook.py` has a `HookTarget` per agent
  (settings file, note). `bitroot hook install --agent codex` adds `bitroot hook` to
  `$CODEX_HOME/hooks.json` with the same ask-first, backup and idempotence as Claude
  Code, and tells the user to review it with `/hooks`. Both agents get the
  agent-neutral `prompt_briefing` (ADR 0030, 0031).
- **Read-only by default**, as for Claude Code. Recording memories needs
  `bitroot mcp --allow-writes`; what agents may persist is the next decision
  (execution plan step 5).

## Verification

Automated, no Codex needed:

- `test_setup.py`: setup with `--agent codex` against a fake `codex` that writes
  `config.toml` as the real one does: connects and installs the hook; is idempotent;
  asks first; a moved installation is replaced with `remove` then `add`; missing
  `codex` is reported with the command to run.
- `test_hook.py`: a Codex `UserPromptSubmit` event gets the same briefing; the hook
  goes into Codex's `hooks.json` only when asked for.
- `test_mcp.py::test_a_memory_one_agent_records_reaches_another_over_stdio`: two real
  `bitroot mcp` processes over stdio on one data folder. A client named `claude-code`
  (`-p`, writes on) records an anchored constraint; a client named `codex`, started
  without `-p` in a subfolder of the project, retrieves it with author `claude-code`
  and confidence `asserted`, and has no write tools. Started outside any project,
  the server answers `project_not_found`.

**Checked with the real Codex CLI** (0.174.0, signed in with ChatGPT, model
`gpt-5.6-terra`, 2026-12-05), on a copy of the shopcore fixture with its 20 rules and
a throwaway `BITROOT_HOME`:

- `bitroot setup --agent codex --yes` added `[mcp_servers.bitroot]` (command, `["mcp"]`,
  `BITROOT_HOME`) through `codex mcp add`, and a `UserPromptSubmit` entry to
  `~/.codex/hooks.json`. Nothing else in Codex's settings changed.
- **MCP:** `codex exec` in the project folder listed BitRoot's 11 tools and called
  `retrieve_memory`, which returned the timestamp rule. Codex starts the server in the
  workspace folder, so one user-level entry without `-p` finds the project.
- **Hook:** Codex ran the hook only after the user trusted **and** enabled it in
  `/hooks` (in that screen Enter toggles, so leaving with Enter switched it off once;
  the state is `[hooks.state."…:user_prompt_submit:0:0"] enabled` in `config.toml`).
  Once on, Codex quoted the BitRoot briefing's rule lines back, so it sends the input
  BitRoot reads and injects `additionalContext`.
- **One task end to end:** asked to "record when an order is cancelled" (workspace-write
  sandbox), Codex set `cancelled_at = clock.now()` and its new test used
  `clock.freeze()`, following the timestamp rule; the fixture's tests passed. This is
  one run of one task, not a benchmark: it shows the path works, not how often Codex
  follows the rules.

Seen along the way: `codex exec` waits for stdin unless it is closed (`< /dev/null`),
and a configured model the ChatGPT plan does not offer fails the turn.

## Consequences

- One Codex entry serves every project; a folder that is not a BitRoot project gets a
  clear `project_not_found` error from each tool, and the hook stays silent there.
- Agent-specific code is still only in `interfaces/cli/`; the Core and the MCP server
  have none.
- Benchmarks still drive only Claude Code; a Codex runner comes with the real-Codex
  evaluation.
