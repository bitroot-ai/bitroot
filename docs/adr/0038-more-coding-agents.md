# ADR 0038: Set up any coding agent, with the briefing where the agent allows it

- **Status:** Accepted (formats taken from the agents' documentation; not yet run
  against Cursor, Gemini CLI, Copilot, Windsurf or OpenCode, none of which is installed
  on the development machine)
- **Date:** 2026-12-05

## Context

BitRoot set up two agents, Claude Code and Codex (ADR 0028, 0033). Any MCP client
could use the server by hand (`bitroot setup --agent print`), but only those two got
the automatic briefing. The owner wants BitRoot to work with the agents a team
actually uses: Cursor, Gemini CLI, GitHub Copilot (VS Code and CLI), Windsurf,
OpenCode and others.

Agents differ in two ways that matter:

1. **Where MCP servers are configured.** Each keeps them in a JSON file in the user's
   home, with its own layout.
2. **Whether a hook can add context to a prompt.** The briefing (ADR 0030) needs a
   hook that runs when the user submits a task and whose output reaches the model.

What the documentation says (read 2026-12-05):

| Agent | MCP settings (user) | Hook that can add context |
|---|---|---|
| Claude Code | `claude mcp add` | `UserPromptSubmit`, every prompt |
| Codex | `codex mcp add` | `UserPromptSubmit`, every prompt (ADR 0033) |
| Gemini CLI | `~/.gemini/settings.json`, `mcpServers` | `BeforeAgent`, every turn: `hookSpecificOutput.additionalContext` |
| GitHub Copilot | `~/.copilot/mcp-config.json` (or `$COPILOT_HOME`), `mcpServers` | `sessionStart` only, once per session: top-level `additionalContext`, with the first prompt as `initialPrompt`. `userPromptSubmitted` output from a hook file is ignored |
| Cursor | `~/.cursor/mcp.json`, `mcpServers` | none confirmed: `beforeSubmitPrompt` can only allow or block. Cursor's docs now redirect to xAI's Grok Build docs, so details may change |
| Windsurf | `~/.codeium/windsurf/mcp_config.json`, `mcpServers` (from secondary sources: Windsurf's docs now redirect to Devin's) | none confirmed |
| OpenCode | `~/.config/opencode/opencode.json`, `mcp.servers` (`type: local`, `command` as an array, `environment`) | none confirmed; OpenCode does put a server's MCP `instructions` into the system prompt |

## Decision

**Three levels of support, by what each agent allows:**

1. **Per-prompt briefing:** Claude Code, Codex and Gemini CLI. `bitroot hook` reads
   the event and answers in the format of the agent that sent it (`hook_output`):
   Gemini gets `hookEventName: BeforeAgent`.
2. **Per-session briefing:** GitHub Copilot. The `sessionStart` hook briefs from the
   first prompt. Later tasks in the same session rely on the MCP tools.
3. **MCP only:** Cursor, Windsurf, OpenCode, and any other MCP client. The server's
   `instructions` (changed after the ADR 0037 pilot finished, so its runs are unaffected) tell the agent to call `retrieve_context` before a task unless
   a BitRoot briefing already came with it. `retrieve_context` returns the same team
   rules. Whether a client shows the instructions to the model is up to the client
   (confirmed for OpenCode only), so this level depends on the agent choosing to call
   the tool.

The owner chose the MCP instructions over writing each agent's rules file into the
repository (for example `.cursor/rules`). That would be more reliable for these
agents, but it would break "BitRoot never writes into your repository".

**One adapter for every JSON-configured agent** (`JsonConfigAgent` in
`interfaces/cli/agents.py`): the file, where the servers object sits, the entry's
shape, how to tell the agent is installed, and an optional hook. Same rules as the
existing adapters: show what will change and ask first; add or update only BitRoot's
own entry; keep a backup (`*.bitroot-backup`); never rewrite a file that does not
parse as plain JSON (JSON with comments, for example). In that case it shows the
entry to add by hand.

**One user-level entry for every project,** as for Codex. These agents may not start
MCP servers in the workspace folder, so the entry runs `bitroot mcp --all-projects`:
tools then take a `project` argument, and the agent can name the workspace when the
server's working directory is not a BitRoot project.

**The hook installer handles each layout:** grouped entries (Claude Code, Codex),
grouped with a matcher and a timeout in milliseconds (Gemini), or flat entries in
BitRoot's own versioned file (`~/.copilot/hooks/bitroot.json`).

`bitroot setup --agent` now takes `cursor`, `gemini`, `copilot`, `windsurf` and
`opencode`, plus the existing `claude`, `codex`, `print` and `none`.

## Verification

Automated (`tests/test_agents_json.py`, `tests/test_setup.py`): entries are added
beside other servers, kept on repeat, and backed up; nothing changes without a yes;
JSON with comments is left alone; OpenCode's nested layout; Gemini's and Copilot's
hook layouts, install, repeat and uninstall; and the hook's output for each agent's
event.

**Not verified:** none of these five agents has run with BitRoot. Before claiming
support for one, check with the real agent that it starts the server, that its tools
work with `--all-projects`, and, for Gemini and Copilot, that the briefing reaches the
model. Windsurf's file location comes from secondary sources and is marked unverified
in the adapter.

## Consequences

- A team using a mix of agents can share one memory: every agent reads the same rules.
- How reliably the rules reach the agent differs by level. Only levels 1 and 2 have a
  briefing that does not depend on the agent choosing to call a tool. The pilot in
  ADR 0037 measures level 1 only.
- Agents change their settings often (Cursor's and Windsurf's docs both moved this
  year). Each adapter is a few lines of data, so a change is a small edit.
