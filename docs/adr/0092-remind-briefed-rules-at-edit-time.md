# 0092 Remind the agent of briefed rules right before it edits a file

Date: 2026-12-12
Status: accepted, opt-in (`BITROOT_REMIND=on`) until measured (REMIND_PLAN.md)

## Context

Agents break rules they were given. In the session evaluation (ADR 0084) the two
most-broken Plane rules, P4 (views that change an issue call `issue_activity.delay`) and
P9 (UI primitives come from `@makeplane/propel`), were in the briefing and still broken
6 and 3 times in 24 prompts. Pinning them so every briefing carries them (pilot,
PINNED_PLAN.md) changed nothing: 9 breaks either way, at 29% more tokens. Retrieval is
not the problem; the rule is far from the moment of writing. A reader of the dev.to
article (Agentic Affairs) predicted exactly this: compliance decays with distance from
the instruction, and the fix is a check at the point of the edit.

A rules file and Claude Code's path-scoped rules cannot do this: they load at the start
or when a file is first read, not before each edit.

## Decision

1. **A reminder at `PreToolUse` on Edit, Write and MultiEdit (Claude Code).** Before an
   edit, the hook returns `additionalContext` naming the rules that this session's
   briefings gave and that apply to the file about to change. Nothing is denied or
   rewritten.
2. **Which rules apply to a file.** Two sources: rules found by searching the edit
   itself (the file's folder and name and the 30 most frequent identifiers written; 10
   hits), then rules this session's briefings gave. A rule with code anchors needs one
   in the edited file's language family (Python; JavaScript and TypeScript together;
   otherwise the language `detect_language` gives, else the suffix); a rule with none
   (about every change) needs a match with the edit's text. Matched rules keep search
   order; briefed rules follow, nearest anchor first. At most 3 rules, 1,200 characters.
   (Amended after the smoke check: briefed rules alone never reached P4, which the
   briefing does not choose; REMIND_PLAN.md.)
3. **Once per rule per prompt.** A rule is reminded at most once between two user
   prompts; the next prompt starts a new round. This bounds the cost to a few hundred
   tokens a prompt.
4. **Opt-in until measured.** `BITROOT_REMIND=on` turns it on; `bitroot hook install
   --tools` adds the PreToolUse matcher for edits. Default off, like the read guard
   (ADR 0080) and capture notices (ADR 0079), until REMIND_PLAN.md's bars are met.

## Consequences

- Matching on the code written finds rules the prompt never matched, and also generic
  rules that share common words with it; the cap of 3 bounds the noise.
- Language family is coarse: a Python rule about API views is also reminded on a Python
  migration. The once-per-prompt limit keeps the noise small.
- Claude Code only; other agents have no pre-edit hook that adds context to the model.
