# 0081 Squeeze noisy command output before the agent reads it

Date: 2026-12-10
Status: accepted, opt-in until measured (`BITROOT_SQUEEZE=on`)

## Context

Agents run tests, builds, installs and linters through their shell tool, and the whole
output goes into the context and is re-sent on every later turn. Most of it is noise:
passing tests, download progress, repeated warnings. Big tools trim this (Claude Code
truncates very long output; other products filter it). Trimming is deterministic and
needs no model, which fits BitRoot (no model in the core).

Two lessons from ADR 0080 shape this one: measure before turning anything on, and do not
hide what BitRoot does. A saving the user cannot see is one they cannot trust.

## Decision

1. **`bitroot squeeze -- CMD`** runs a command, with stdout and stderr together, and
   prints a shortened copy. It exits with the command's exit code. Short output (60
   lines or less, 6,000 characters or less) passes through unchanged. Longer output keeps:
   the first 10 and last 40 lines; every line that looks like a problem (error, fail,
   exception, traceback, assert, warning, panic, `file:line`) with 2 lines either side;
   whole Python tracebacks. Colour codes and progress-bar redraws are removed; runs of
   the same line are shown once with a count. Each gap says how many lines it hides.
2. **Nothing is lost.** The full output is saved under `~/.bitroot/outputs/` and the last
   line names the file, so the agent can read it when the summary is not enough. The last
   50 files are kept.
3. **Visible.** The output says it was shortened by BitRoot and by how much; the agent's
   transcript shows the rewritten command. `bitroot squeeze --stats` totals what was
   trimmed.
4. **Claude Code hook (opt-in).** With `BITROOT_SQUEEZE=on` and the tool hooks installed
   (`bitroot hook install --tools`), a `PreToolUse` hook on Bash rewrites noisy commands
   (tests, builds, installs, linters, type checkers) to run through `bitroot squeeze`.
   It leaves alone commands that already filter their output (`| head`, `| tail`,
   `| grep`, `> file`), background jobs and anything it does not recognise.

## Measurement

Before any default: an offline replay of real command outputs from recorded agent
sessions (how much would be trimmed), then a pre-registered agent run on tasks where the
agent runs tests (`scripts/real_eval/SQUEEZE_PLAN.md`): fewer input tokens, without
more failed tasks or broken rules.
