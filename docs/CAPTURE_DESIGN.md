# Capture design: getting what agents learn into memory

Status: design, 2026-12-09. Not built. The decision goes in an ADR (0068) when the
first part is implemented; each part is measured before it ships.

## The problem, as measured

In the multi-session evaluation (ADR 0065), Claude Code finished 30 task-1 runs and
suggested a memory in **none**. This was not a setup fault: the run logs show
`record_engineering_memory` loaded and allowed in every run, and the first briefing
ended with the capture line ("If you find a non-obvious cause, constraint or workflow,
suggest it with record_engineering_memory…"). In `br-offline`, the task prompt itself
stated the fact ("BitRoot must keep working with no network connection"); the agent
used it, wrote its summary, and stopped.

What this says:

1. **A line at the start of a session is forgotten by the end.** The agent learns the
   fact while working; the reminder came 25 turns earlier.
2. **Saving is never part of "done".** Agents stop when the task is done. A memory
   tool is an optional extra they do not reach for.
3. **Waiting for the agent alone is a weak design.** It depends on each agent's habits,
   and agents without BitRoot's MCP tools (or with a different model) never capture.

## Design: three parts, cheapest first

### Part A: ask at the end, once (the agent writes the memory)

When an agent is about to finish, BitRoot's **stop hook** asks it once to suggest what
it learned. Claude Code's `Stop` hook can return `{"decision": "block", "reason": …}`,
which makes the agent continue with `reason` as its next instruction; the input's
`stop_hook_active` flag prevents a loop.

- **When:** only if the session edited files and has not suggested a memory yet. A
  question-only session is never asked.
- **Once per session:** BitRoot's per-session state (already kept for briefings) records
  that it asked.
- **What it says** (draft, about 60 words): "Before you finish: did this task show
  anything a teammate or another agent would need next time and could not see from the
  code: a constraint, a cause, a workflow, a command? If so, suggest up to 3 with
  record_engineering_memory, each with evidence (file or commit). If not, reply
  'nothing to record'. A person reviews every suggestion."
- **Trust is unchanged:** suggestions wait for a person (ADR 0034); secrets are
  refused (ADR 0059).
- **Cost:** one extra turn per editing session, about 1–3k input tokens with prompt
  caching. Measured, not assumed.
- **Other agents:** Codex, Gemini CLI and Cursor have end-of-turn hooks of their own;
  each is checked against its documentation and a live run before BitRoot installs one
  (as for the briefing hook, ADR 0038). Agents without one keep the current line.

### Part B: notice what happened (BitRoot proposes, no model)

Made concrete in ADR 0079 (failed, then fixed commands, recorded by a PostToolUse hook);
measured by `scripts/real_eval/CAPTURE3_PLAN.md`.

At the end of a session, BitRoot reads the session's transcript, which the hook input
names (`transcript_path`), locally and deterministically, and proposes **observed**
memories, labelled as BitRoot's (`SourceType.SYSTEM`) and waiting for review, as
`memory observe` does for git and build files (ADR 0063):

- **A command that failed and then worked in another form**, for example `pytest`
  failing and `uv run pytest` passing: "Run tests with `uv run pytest`".
- **A file the agent read before every edit of another file** across several sessions:
  a candidate "X follows Y" note. Proposed only after it repeats.
- **A test that failed, then passed after an edit**: a "fix" note citing both files.

Nothing is sent anywhere and no model is used. Each pattern ships only with a test
that its suggestions are mostly worth approving.

### Part C: make review cheap

Capture is only useful if someone approves. Already built: the count in `memory list`
and `doctor` (ADR 0061). Added: the next session's first briefing says "3 suggestions
from earlier sessions wait for review (`bitroot memory suggestions`)" once per day,
and `bitroot memory suggestions` accepts `--approve-all-evidence` for suggestions that
cite a file or commit that still exists.

## Order and measurement

Part A first: it is small, uses the hook BitRoot already installs, and tests the main
question (will an agent save what it learned when asked at the right moment?).

**Capture evaluation**, a new pre-registered plan (`scripts/real_eval/CAPTURE_PLAN.md`),
reusing the multi-session harness (pinned Claude Code, sonnet, same tools):

- **Development pairs:** the ten pairs from ADR 0065 (baseline: captured 0 of 30).
- **Held-out pairs:** five new pairs written and frozen before Part A's code, on a
  third repository.
- **Runs:** T1 with the stop hook; then T2 cold, carry and oracle as before.

Bars, on the held-out pairs:

1. T1 suggests the pair's fact in **at least 50%** of runs (baseline 0%).
2. The carried memory is in the T2-carry briefing in **at least 80%** of the runs
   where it was captured.
3. The checked rule is broken less often in carry than in cold.
4. T1's input tokens rise by **at most 15%**.
5. At least half of all T1 suggestions would be worth approving (judged by the
   pair's capture keywords, plus a hand review of the rest, reported with examples).

If bar 1 fails, Part A's wording is not tuned on the held-out pairs; a second design is
written and frozen first.

## Not in this design

- An AI model in BitRoot's core to summarise sessions: ruled out (local,
  deterministic; ADR 0002). The agent itself is the model that writes memories.
- Approving without a person. Every captured memory waits for review.
- Capturing from chat outside coding sessions.

## Open questions for the owner

1. Is one extra turn per editing session acceptable (the cost bar is 15% of T1
   input)?
2. Should Part A also run in sessions that only read code (for example, a long
   investigation)? Proposed: no, until Part A is measured.
