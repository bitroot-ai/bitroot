# ADR 0024: Measuring what BitRoot adds to a coding agent

- **Status:** Accepted (measurement; no product change)
- **Date:** 2026-12-04

## Context

BitRoot's purpose is to make AI coding agents cheaper and more accurate on real
repositories. Retrieval benchmarks (ADR 0015, 0020) show that BitRoot's briefings
contain the files a past commit changed more often than grep does, but that does not
show an agent does better with them. Before building more on top (setup command,
desktop app), the brief requires a measurement, not a claim.

## Decision

Keep a paired benchmark harness, `scripts/agent_bench.py`, and record its first
results here. No product behaviour changes because of this ADR.

How it works:

- **Tasks** are real past commits from the owner's repositories: non-merge commits
  changing 3–8 parsed code files whose subject has at least four words (bumps,
  reverts, formatting and lint commits skipped). The task text is the commit message.
- Each task runs in a fresh git worktree at the commit's **parent**, so the answer is
  not in the tree. The agent gets only file tools (Read, Edit, Write, Glob, Grep): no
  shell, so it cannot read later history. BitRoot reads git history from HEAD only.
- **Conditions**, same model (Claude Sonnet via Claude Code, headless), same prompt:
  - `baseline` — no MCP servers.
  - `bitroot` — BitRoot's MCP server on a fresh index of the parent commit, plus one
    sentence saying what it offers and "use it when it helps".
  - `forced` — as `bitroot`, but told to call `retrieve_context` before reading or
    searching any file. Measures what the briefing adds when it is actually used.
- **Measured** per run: cost (API-equivalent USD reported by Claude Code), input and
  output tokens, turns, wall time, tool calls, and which files were edited, compared
  with the files the real commit changed (recall, precision, "touched any").
- Runs alternate condition order per task; failed or timed-out runs drop their pair.

## Evidence (2026-12-04)

18 tasks (6 BlueBottleCap, 12 Plane), 54 runs, $5.16 API-equivalent in total. No
pair was dropped. Paired comparison against `baseline`; "lower/higher" count tasks;
p is a two-sided sign test on those counts (ties excluded).

| metric | `bitroot` lower / higher | total vs baseline | `forced` lower / higher | total vs baseline |
|---|---|---|---|---|
| cost | 9 / 9 (p=1.0) | −5% | 9 / 9 (p=1.0) | +1% |
| input tokens | 3 / 15 (p=0.01) | **+26%** | 2 / 16 (p<0.01) | **+43%** |
| turns | 10 / 5 (p=0.30) | −8% | 11 / 7 (p=0.48) | −8% |
| wall time | 11 / 7 (p=0.48) | −6% | 9 / 9 (p=1.0) | −1% |
| recall of changed files | 5 lower, 1 higher (p=0.22) | −11% | 4 lower, 2 higher (p=0.69) | −5% |
| precision | 3 lower, 2 higher | −3% | 2 lower, 3 higher | +8% |

- Edited at least one file the real commit changed: baseline 16/18, `bitroot` 16/18,
  `forced` 17/18.
- Unprompted, the agent used BitRoot in 5 of 18 runs, always `retrieve_context`, once
  each. Graph, impact and history tools were never called.
- Tasks were small for the agent: median baseline run $0.086, 12 turns, 25 seconds.

## Interpretation

- **No measurable benefit on these tasks.** Cost, turns and time differences are
  within run-to-run noise; none is close to significance with 18 pairs.
- **A measurable overhead:** more input tokens (tool definitions and the briefing).
  Most are cached prompt tokens, which is why cost did not rise with them.
- **Agents do not reach for it.** With grep and file reads available, Claude Code
  mostly ignored the server. Value that depends on being called is lost by default.
- The distinctive parts of BitRoot were not exercised: these repositories had no
  recorded engineering memory, and no task needed change impact.

## Limits

18 tasks from two repositories, one model, one run per condition per task; the
commit's own files are a proxy for a correct change (the agent may solve the task
differently, and correctness was not tested); commit messages are terse task
descriptions. A small or noisy effect would not show up at this size.

## Consequences

- Do not claim token or cost savings for agents. The website and README make none.
- Next steps worth measuring, in order: briefing quality on tasks where search is
  hard (larger repositories, vaguer tasks); a run with recorded memories present;
  trimming the MCP tool surface to reduce the fixed token overhead.
- Rerun: `python scripts/agent_bench.py select REPO --n N --min-files 3 --work DIR`,
  then `run --work DIR [--conditions baseline,bitroot,forced]`, then `report`.
