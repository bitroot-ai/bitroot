# 0083 `bitroot savings`: a running total of how small the briefings were

Date: 2026-12-10
Status: accepted

## Context

ADR 0082 shows one line per Claude Code session. Users have no running total, and other
agents' users see nothing. A competitor shows a token counter across sessions.

## Decision

- Every session's first briefing, for any agent, appends one row to
  `~/.bitroot/briefing-sizes.jsonl`: time, project, session, rules briefed, rules in the
  project, and estimated tokens (4 characters a token) for the briefing and for all the
  rules. Nothing leaves the machine.
- `bitroot savings` (`--project`, `--json`) reports first briefings, median rules briefed,
  median sizes and the tokens kept out of context on first prompts.
- The report says what it is: an estimate of context size on first prompts, not a
  measured whole-session saving, and it links to the measured benchmarks. Agents resend
  context every turn and BitRoot's tools add their own tokens, so the real effect can be
  larger or smaller; the long-session evaluation (SESSION_PLAN.md) is measuring it.
- The ADR 0082 note is built from the same row, so the two never disagree.
