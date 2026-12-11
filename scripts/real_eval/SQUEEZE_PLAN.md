# Squeeze command output (ADR 0081): offline replay before any agent run

Date: 2026-12-10

## Replay result

Real Bash outputs were replayed through `squeeze_text` (counts only, no content kept).

- Benchmark transcripts (1,398 logs): 230 Bash calls in all, none a wrapped noisy
  command. Agents on these tasks barely use the shell.
- The owner's own Claude Code sessions (191 sessions, 26,968 Bash calls, 27.5M chars):
  22,473 calls (83%) already filter their own output (`| tail`, `| head`, `| grep`).
  Wrapping only noisy commands (tests, builds, installs, linters) would save **0.0%**:
  5 such calls were unfiltered and none was long.
- Squeezing every long output, whatever the command, would cut 16.8% of Bash output, but
  most of it comes from `sed -n`/`cat` file reads (49% of long output), which the agent asked
  for on purpose. Trimming those would hide code the agent wants to read.

## Decision

No agent run: the replay shows nothing to save on the commands this feature targets,
because current agents already trim their own output. The feature stays opt-in
(`BITROOT_SQUEEZE=on`) for users whose agents do dump raw test or build logs. Re-run this
replay on tester sessions before reconsidering a default.
