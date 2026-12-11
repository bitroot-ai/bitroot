# ADR 0056: Per-prompt briefings for Cursor and the Copilot CLI

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

ADR 0038 gave Gemini CLI a per-prompt briefing hook, GitHub Copilot a once-per-session
one (its prompt hook could not add context), and Cursor, Windsurf and OpenCode the MCP
server only. Checking each agent for real (`docs/CROSS_AGENT_VALIDATION.md`) showed
the agents had moved on:

- **Copilot CLI 1.0.123:** a `userPromptSubmitted` hook that prints
  `{"additionalContext": …}` reaches the model. A test hook passed a secret word, and
  the model repeated it. The event carries `sessionId`, `timestamp`, `cwd` and
  `prompt`, with no event name.
- **Cursor 3.33** (installed as "Grok Build"): `~/.cursor/hooks.json` hooks, where
  `beforeSubmitPrompt` (also `sessionStart`, `preToolUse` and `postToolUse`) may return
  `additional_context`. Read from the app's code, which also accepts Claude Code's
  `hookSpecificOutput.additionalContext`. The event names the project in
  `workspace_roots`, not `cwd`.
- **Windsurf 3.14** (installed as "Devin"): its `pre_user_prompt` hook can only block.
  The language server has no field for added context.
- **OpenCode 1.19:** accepted BitRoot's `mcp.servers.bitroot` through compatibility,
  but documents `mcp.<name>`.

## Decision

- **Copilot:** the hook moves to `userPromptSubmitted`, so every prompt is briefed.
  Installing removes BitRoot's old `sessionStart` entry and leaves other tools'
  entries alone. Uninstalling removes both.
- **Cursor:** setup adds a `beforeSubmitPrompt` hook to `~/.cursor/hooks.json`. The
  hook answers `{"continue": true, "additional_context": …}` and takes the project
  from the first workspace root.
- **Windsurf:** stays on MCP tools until its hooks can add context.
- **OpenCode:** setup writes `mcp.bitroot` and removes an entry an older BitRoot wrote
  at `mcp.servers.bitroot`.
- **Tests:** they now run with `HOME` and `COPILOT_HOME` in temporary folders. One test
  run wrote the Cursor hook to the real home before this.

## Consequences

Five agents are now briefed on every prompt: Claude Code, Codex, Gemini CLI, the
Copilot CLI and Cursor. Windsurf and OpenCode reach BitRoot only when the model calls
its tools. The Copilot change was checked live: a `copilot -p` run quoted the briefing
from the new hook. The Cursor hook was checked by feeding the hook a
`beforeSubmitPrompt` event; whether the Cursor app passes the briefing to the model
is recorded separately in `docs/CROSS_AGENT_VALIDATION.md`.
