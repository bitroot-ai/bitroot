# Long-session evaluation (2026-12-11)

Plan, fixed before the run: `scripts/real_eval/SESSION_PLAN.md` (with Amendment 1).
Rows: `session.jsonl` (192). Report: `session-report.txt`. Decision: ADR 0084.

## Setup

- 4 sessions (2 on BitRoot's own repo, 2 on Plane), each 4 prompts in one Claude Code
  session, so context carries from prompt to prompt.
- 4 conditions: no rules, a rules file (CLAUDE.md), BitRoot, CodeGraphTool. 3 runs each:
  48 sessions, 192 prompts. Condition order shuffled per session and run (seed 20261211).
- Claude Code 2.1.323 (all 192 rows), model `claude-sonnet-5-5`.
- Run on two Claude accounts (Amendment 1); rows cut off by a usage limit were dropped
  and the whole session rerun.

## Results

| Condition | Median input tokens / session | Prompts that broke a rule | Cost |
|---|---|---|---|
| No rules | 1,229,864 | 27 / 48 | $18.89 |
| Rules file | 1,675,836 | 11 / 48 | $24.50 |
| BitRoot | 1,335,700 | 10 / 48 | $19.30 |
| CodeGraphTool | 4,129,944 | 7 / 48 | $46.02 |

Median paired session ratios (12 pairs each):

| Pair | Ratio |
|---|---|
| BitRoot / CodeGraphTool | 0.334 |
| BitRoot / rules file | 0.742 |
| BitRoot / no rules | 1.035 |
| CodeGraphTool / rules file | 2.440 |
| CodeGraphTool / no rules | 3.189 |

Prompts that broke a rule, by position in the session (1-4):

| Condition | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| No rules | 5 | 5 | 7 | 10 |
| Rules file | 3 | 2 | 6 | 0 |
| BitRoot | 3 | 4 | 3 | 0 |
| CodeGraphTool | 1 | 1 | 5 | 0 |

## Verdicts (as fixed in the plan)

- **CodeGraphTool saves tokens in long sessions: not supported.** Ratio against the rules
  file 2.44 (bar ≤ 0.90).
- **BitRoot keeps its lead: not met.** Token bars passed (0.33 vs CodeGraphTool, bar ≤ 0.80;
  0.74 vs rules file, bar ≤ 0.90) and BitRoot broke fewer rules than the rules file
  (10 vs 11), but it broke 3 more than CodeGraphTool (10 vs 7) where the bar allowed 2.
  No claim is made.

## Secondary, reported as measured

- Tests after prompt 4 were run on BitRoot's repo only (6 sessions per condition).
  Sessions ending with failing tests: no rules 4/6, rules file 1/6, BitRoot 5/6,
  CodeGraphTool 4/6. Too few to conclude; worth a look at what failed in the BitRoot rows.
- Over a session BitRoot cost about the same as no rules (1.03×) while breaking rules
  in 10 prompts instead of 27.

## Limits

- 4 sessions, 2 repositories, one model; rules, prompts and checks by the same author.
- Rule checks are automated and only cover rules that apply to each prompt.
- Two accounts were used (Amendment 1); the agent version and model were the same.

## Why BitRoot sessions ended with failing tests (looked into 2026-12-15)

Two patterns, from the test logs of the 6 sessions per condition on BitRoot's repo:

- **Session bitroot-b, all 3 BitRoot runs (4 tests each).** Prompt 3 asks to refuse
  memories anchored to files that do not exist. Four older tests add such anchors and
  must be updated with the change. The agent has no shell, so it cannot run them; it has
  to find them. Every run that edited `tests/test_mcp.py`, `tests/test_memory.py` and
  `tests/test_memory_review.py` passed (rules file r3, no rules r2). All three BitRoot
  runs wrote a new test file for the new rule and left the older tests alone. Likely
  cause: the briefing points at the code to change but not at the tests that depend
  on it, so the agent explores less and misses them. BitRoot already knows which tests
  cover a file (change impact); the briefing does not use it.
- **Session bitroot-a, prompt 1 (pin a memory).** The agent's own new test fails
  ("a pinned memory leads a briefing it does not match"). Seen with no rules (2/3),
  BitRoot (2/3) and CodeGraphTool (2/3), not with the rules file (0/3): a task-level miss,
  not specific to BitRoot.
