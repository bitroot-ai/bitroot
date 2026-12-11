# 0080 Spend fewer tokens reading: symbol reads and a repeat-read guard

Date: 2026-12-10
Status: accepted, opt-in; pilot found nothing to save on one-prompt tasks (SAVE_PLAN.md)

## Context

BitRoot adds input tokens today: about 40% more than no rules (SCORECARD), and it saves
against a rules file only at about 300 rules (46%). "Cheaper agents" is part of the aim
and our weakest proven claim. A competitor in this space (CodeGraphTool, the tool's website)
leads on exactly this: it reports 33-80% lower cost from tracking what the agent already
read in a session and reading single functions instead of whole files. Those are
mechanisms, not secrets, and both fit BitRoot's design (local, no model in the core).

In our own recorded sessions (370 sessions, 1,641 Read calls), 11% of reads re-read a
file already read in the same session. Most reads are of whole files, though most
tasks need a function or two.

## Decision

1. **`read_symbol` MCP tool.** `read_symbol(path, name)` returns the source of one
   function, method or class from the file as it is on disk now (parsed on demand, so a
   stale index cannot return the wrong lines), with line numbers, plus the rules
   anchored to that file. A name may be bare (`handler`) or qualified (`Cls.method`);
   several matches are all returned, up to 3. It joins the core tool set, and the
   first briefing tells the agent it exists.

2. **Repeat-read guard (Claude Code, `PreToolUse` on `Read`).** A `PostToolUse` hook
   records each file read in the session (path, size, modification time, range). When
   the agent asks to read the same range of an unchanged file again, the hook denies it
   once with a reason: "You read PATH earlier in this session and it has not changed;
   use what you read, or read_symbol for one function." If the agent asks again, the
   read goes through: after a context compaction the earlier read may be gone, and the
   agent is the judge of that.

Both are opt-in with `BITROOT_SAVE=on` until a pre-registered evaluation
(`scripts/real_eval/SAVE_PLAN.md`) shows lower cost without more rules broken or tasks
failed. Then they become the default, as listening did (ADR 0077).

## Not in this ADR

- Rewriting or summarising file content (needs a model or loses detail).
- Limiting how much an agent may read per turn (blunt; can fail tasks).
- A savings dashboard: after the measurement, so it shows a measured number.
