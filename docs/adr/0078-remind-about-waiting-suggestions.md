# 0078 Remind the user, once a day, that suggestions wait

Date: 2026-12-10
Status: accepted

## Context

Since ADR 0077 BitRoot files rules the user states as suggestions, quietly. Nothing
uses a suggestion until a person approves it (ADR 0034), and only `memory list` and
`doctor` show the count (ADR 0061). A user who never runs those never benefits.

## Decision

The first briefing of a session ends with one line when suggestions wait, at most once a
day per project: "For the user, mention once: N suggested memories wait for their
review … `bitroot memory suggestions`". It goes to the agent, which usually relays it.

## Consequences

About 50 tokens, once a day, only while something waits. Evaluations are unaffected:
their harness approves every suggestion before the next session. Whether agents relay
the line, and whether users then review, is for tester reports to show.
