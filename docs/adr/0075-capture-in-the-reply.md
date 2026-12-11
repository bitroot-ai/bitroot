# 0075 Capture in the agent's reply, not a tool call

Date: 2026-12-09
Status: accepted (cost to be measured)

## Context

The held-out evaluation of ADR 0068 met four of five bars but cost +75% first-session
input tokens (bar: at most +15%). Per run, the ask added two model calls: the agent
called `record_engineering_memory`, then made one more call after the tool's answer.
Each call re-sends the whole conversation (about 16k tokens in a short task), so the
round trip, not the question, is the cost. Claude Code (2.1.340) gives the Stop hook
the agent's final reply as `last_assistant_message`, with or without a transcript.

## Decision

With `BITROOT_CAPTURE=ask`, the Stop hook now asks the agent to reply, without tools,
with up to three lines `LESSON: kind | title | why | evidence file`, or `LESSON: none`.
On the stop that follows (`stop_hook_active`), the hook parses those lines and files each
as a pending suggestion (author `claude-code`), anchored to the evidence file when it
is in the project. A person still approves every one (ADR 0034). Lines with an unknown
kind or a title under 3 characters are dropped; at most three are filed, once per
session. `BITROOT_CAPTURE=ask-tool` keeps the ADR 0068 behaviour for comparison.

Expected: one extra model call instead of two, roughly halving the added tokens. That
may still exceed +15% on short sessions, since any ask re-sends the context once.

## Next

An exploratory trial on the ADR 0068 pairs measures the cost; then a new held-out set,
frozen before it runs, with pairs where agents break the rule without memory, so that
"carry beats cold" can be tested properly.
