# ADR 0028: One-step install and setup

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

Using BitRoot took six manual steps: clone, `uv sync --extra mcp`, `bitroot init`,
`bitroot index`, optionally `bitroot memory import`, then hand-writing an MCP entry
with the absolute path of the virtualenv's `bitroot`. Each step was a place to stop.
Competing tools install with one line and connect the agent for you.

The brief adds limits: nothing vendor-specific in the Core, never write into the
analysed repository, never silently change user data or settings.

## Decision

- **`./install.sh`** installs the `bitroot` command for the user with
  `uv tool install` (with the `mcp` and `api` extras) and says if uv's bin folder is
  not on `PATH`. It needs uv and installs nothing else; `--remove` uninstalls the
  command and keeps the data. It is run from a checkout, not piped from the internet.
- **`bitroot setup [PATH]`** registers the project, indexes it, imports
  `CLAUDE.md`/`AGENTS.md`-style rules and ADRs (ADR 0021), and connects an agent.
  Re-running is safe: indexing is incremental and imports follow the files.
- **Agents are connected through their own command.** For Claude Code that is
  `claude mcp add --scope local bitroot -- <this bitroot> mcp -p <project>`, run in
  the project, so the setting applies to that folder and lives in Claude Code's own
  configuration, not in the repository. Setup shows the exact command and asks first;
  without a terminal it only prints it; `--yes` skips the question. An existing entry
  that points at the same `bitroot` and project is left alone; one that points
  elsewhere is replaced only after the same confirmation.
- **Other agents get their settings printed** (`--agent print`): a `codex mcp add`
  command and the `mcpServers` JSON used by Cursor and other MCP clients. BitRoot does
  not edit their configuration files, because their formats and locations are not
  tested here.
- A custom `BITROOT_HOME` is passed to the agent's server, which does not inherit the
  user's shell.
- **`bitroot claude`** runs the same setup and then replaces itself with `claude` in
  the project root, passing any other arguments on (`bitroot claude --continue`). It
  asks before connecting the first time, like `setup`; if the connection is declined it
  still starts Claude Code and says BitRoot is not connected. The project is chosen
  with `--project`, not a positional argument or `-p`, so claude's own arguments
  (including `-p`) pass through untouched.
- Setup and the launcher work from any folder inside a repository: they use the
  registered project containing it, or else the git root, never a subfolder.
- Agent knowledge lives in `interfaces/cli/setup.py`; the Core is unchanged.

## Consequences

- Setup goes from six steps to two: install (ADR 0029), then `bitroot setup` or
  `bitroot claude`.
- The installed command runs a copy of the code: after pulling changes, run
  `./install.sh` again.
- Not yet done: installation without a clone (needs a published package), and
  automatic configuration for agents other than Claude Code.
