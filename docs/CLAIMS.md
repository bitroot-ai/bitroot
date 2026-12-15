# The claims BitRoot must win (2026-12-12)

BitRoot's aim (CLAUDE.md) is an engineering memory that keeps team rules, learns from
each task, shows what a change affects, and makes agents more accurate and cheaper.
A claim counts as won only when it beats the **strongest free alternative**, measured
with bars fixed before the run, and holds on a repository not used for tuning.

Since 2026-12-12 the baseline for rule-following and cost is **Claude Code's own
path-scoped rules** (`.claude/rules/*.md` with `paths`), not one CLAUDE.md: on Plane they
kept rules as well as BitRoot at 15% below a rules file (`scripts/real_eval/PATHS_PLAN.md`).
Every new agent evaluation includes that arm.

| # | Claim | Strongest alternative | Where it stands | Bar to call it won | Next build |
|---|---|---|---|---|---|
| 0 | Agents **don't lose past context**: a new session knows what earlier sessions decided, tried and left open | The agent's own transcript (gone at session end), Claude Code auto-memory notes | **Not built.** Rules and lessons persist; decisions, dead ends and unfinished work do not | A later session on the same work repeats ≤ half the exploration and dead ends of a cold session, with no more broken rules, pre-registered | Session handover memory: record decisions, failed approaches and open work at Stop, brief them next time |
| 1 | Agents follow team rules **better** | Path-scoped rules | **Tied.** Plane: path rules 6 broken prompts of 24, BitRoot 9 (earlier day). The same two rules (P4, P9) break in every setup | Fewer broken prompts than path rules on two repositories, pre-registered | Edit-time reminders failed their pilot (9 vs 9 P4+P9 breaks; P4 reminded and still broken in 5 of 7). Next: a check after the edit |
| 2 | It **learns** what nobody wrote down | Nothing built in (Claude Code's auto-memory saves notes when told) | **Half won.** A rule said once in a prompt: next session broke it 0/12 vs 11/12. Lessons the agent finds itself: 3/12 captured | Self-found lesson captured in ≥60% of runs; the next session avoids it in ≥9 of 10 pairs | Lessons from a team's own history: review comments on merged pull requests and fix-up commits (failed-then-fixed commands, ADR 0079, catch 4/4 when they happen but agents seldom hit them: 1 of 9 candidates) |
| 3 | It is **cheaper** | Path-scoped rules | **Not won.** BitRoot $1.78 a session vs path rules $1.89, on different days: a tie; BitRoot adds 40–50% over no rules | Cost at or below path rules with claim 1 held; then at or below no rules | Load only what the edit needs |
| 4 | Rules **stay true** as code changes | Nothing built in | **Built, unmeasured in use.** Anchored rules are flagged when their code changes | A changed anchor flags the rule in ≥90% of cases on real commits; a person fixes or retires it | Measure on real commit history |
| 5 | It shows **what a change affects** | grep, the agent's own search | **Weak.** ~27% of briefed files are ones the commit changed | Pointer precision ≥50%, agents read ≥40% of named files | Code pointers (SCORECARD step 5) |
| 6 | One memory for **every agent** | Separate files per agent | **Built and checked live** for seven agents; not measured for outcome | A rule learned in one agent is followed in another, measured | Cross-agent evaluation |

## Balance

Token cost is one claim of seven. Each round of work names which claim it moves; no
more than one round in three goes to cost alone, and claim 0 (context that survives
sessions) and claim 2 (learning) come first, as the aim says.

## Rules for winning

- Never claim a row above "won" status in the README, site or posts until its bar is met.
- A lost or tied result is published like a win (`docs/benchmarks/`), with the next build.
- Bars are written before the code where possible, and always before the run.
- Tuning data and confirmation data are different repositories.
