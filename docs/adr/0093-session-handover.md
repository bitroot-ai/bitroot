# 0093 Session handover: the next session knows what the last one decided, tried and left open

Date: 2026-12-13
Status: accepted, opt-in (`BITROOT_HANDOVER=on`) until HANDOVER_PLAN.md's bars are met

## Context

BitRoot's first claim (docs/CLAIMS.md, claim 0) is that agents don't lose past context.
Today what survives a session is team rules, approved lessons and the code index. What
the session itself worked out does not: which approach was chosen and why, what was
tried and failed, which files matter for this piece of work, what is still unfinished.
The next session explores the same code again and can repeat the same dead ends. That
is the context loss users describe, and the largest avoidable token cost in multi-session
work.

Claude Code keeps a transcript per session and can resume one (`--resume`), but a new
session starts empty; its auto-memory saves notes only when asked. A developer can ask
the agent to keep a `HANDOFF.md`; that is the strongest free alternative and the plan
measures against it.

## Decision

1. **A handover is written at the end of a session that worked on the code** (edited
   files, or ran at least 10 tool calls). Two parts:
   - **Recorded, no model call:** the files the session read and edited (top 8 by use),
     commands that failed and the form that then worked (ADR 0079's pattern), the git
     branch and the last commit. Taken from the tool hooks BitRoot already runs.
   - **Written by the agent, one reply without tools** at Stop (the ADR 0075 mechanism):
     up to 6 lines, each `HANDOVER: decided | tried | open | note — text — file`.
     "tried" is for an approach that failed and why. The reply is parsed on the second
     stop; nothing is filed if the agent answers `HANDOVER: none`.
2. **Stored apart from team memory.** Handovers live in their own table: project,
   branch, session id, time, the two parts. They are perishable: the last 5 per branch
   are kept, and any older than 14 days are dropped. They never enter the team rules or
   the review queue by themselves; a person can promote a line to a memory suggestion
   (`bitroot handover promote`). `bitroot handover list` / `clear` show and remove them.
3. **Briefed to the next session, marked as such.** The first briefing of a new session
   gets a section "From the last session on this branch (unverified notes)" with the most
   recent handover on the same branch if it is under 7 days old, plus older ones on the
   branch whose files or words match the prompt. At most 800 characters; open items and
   failed approaches first, then decisions, then files.
4. **No approval step for handovers.** They are the same developer's own working notes,
   read only by that project's next sessions, labelled unverified, and short-lived. Team
   knowledge still needs a person (ADR 0034). Secrets are refused as everywhere else.
5. **Opt-in until measured** (`BITROOT_HANDOVER=on`). Claude Code first (Stop and tool
   hooks); other agents get the recorded part where their hooks allow.

## As built (2026-12-13)

- Stored as one small JSON-lines file per project and branch under
  `~/.bitroot/handovers/`, not a database table: perishable notes need no migration.
- `HANDOVER: none` still keeps the recorded part (files and failed commands) when the
  session worked in files; nothing is stored only when both parts are empty.
- Only the latest handover on the branch is briefed (under 7 days old); matching older
  ones by files or words is left for after the evaluation.
- `bitroot handover list` and `clear` are built; `promote` (a line to a memory
  suggestion) is left for after the evaluation.
- The question is asked when the session edited a file or made at least 10 tool calls,
  as seen by the PostToolUse hook (needs `bitroot hook install --tools`).

## Consequences

- One extra model call per working session, as with ADR 0075 (measured there at +9%
  tokens on short sessions). The plan bounds it.
- A wrong note can mislead the next session; labelling, expiry and the 800-character
  cap limit the harm, and the evaluation counts broken rules and failed tests.
- Branch scoping keeps unrelated work apart; work spread across branches gets less.
