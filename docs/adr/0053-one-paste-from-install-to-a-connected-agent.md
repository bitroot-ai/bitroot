# ADR 0053: One paste from install to a connected agent

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

The owner reported that installing BitRoot takes developers too long. Measured on
this Mac with 0.1.0b6, from an empty uv cache and with Python 3.12 downloaded:

- the installer itself took 7.6 s (1.8 s when reinstalling);
- `bitroot setup` on a 1,438-file repository (excalidraw) took 5.7 s.

So the machine time is small; the time goes to the steps between commands. A new
developer copied the command, opened a terminal, pasted it, and was then told that
`~/.local/bin` was not on their PATH: run `uv tool update-shell` and open a new
terminal. Only then could they `cd` to the project and type a second command.

## Decision

1. **The installer fixes PATH itself.** If the `bitroot` folder is not on PATH, it runs
   `uv tool update-shell` and says so. uv's own installer does the same by default.
   `BITROOT_NO_MODIFY_PATH=1` skips it. If the shell is already configured, it says so
   instead of telling the user to run the command.
2. **In a terminal, it sets up a project in the same window.**
   - It asks for the project folder. You drag it in from Finder, or press Return for
     the current folder when that is a git repository. A dragged path's quotes,
     backslash escapes and trailing space are removed, and `~` is expanded.
   - It lists the agents, those found on this machine first (CLIs on PATH, and the
     Cursor, VS Code and Windsurf apps). Return picks the first, Claude Code when none
     is found.
   - It runs `bitroot setup <folder> --agent <agent>`, which still asks before it
     changes the agent's settings (ADR 0028).
   - For Claude Code, when the `claude` CLI is present, it offers to start it in that
     folder (`bitroot claude`).
   - Otherwise it prints the next command with the full path to `bitroot`, so no new
     terminal is needed.
3. **Without a terminal, nothing is asked.** When the script is piped with no
   `/dev/tty` (CI, provisioning), it installs and prints the manual steps as before.
   `sh -s -- --no-setup` skips the project step in a terminal too.
4. **A web page cannot open a terminal.** The site's install box copies the command
   and then shows the steps for the visitor's system: how to open a terminal and
   paste, and to drag the folder in when asked. Opening a terminal from a page would
   need a signed app or a package such as Homebrew, which is a separate decision.

## Consequences

- One paste now goes from nothing to a connected agent. The questions are: install uv
  (only if it is missing), the folder, the agent, and the agent's own two consent
  questions.
- The installer edits the shell's startup file through uv. That is stated in the
  script's header, its output, the README and the setup page.
- `tests/test_installer_script.py` checks the path cleaning on Terminal and iTerm2
  drags, and that every question reads the terminal rather than the piped script.
- Checked in a scratch home through a pseudo-terminal: a dragged folder with a space,
  the current-folder default, declining the agent's changes, declining to start
  Claude Code, and running with no terminal.
- The script changed but the wheel did not, so this ships as a new `install.sh` for
  0.1.0b6 (same wheel checksum) and needs only a deploy.
