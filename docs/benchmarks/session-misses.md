# Were BitRoot's broken rules in the briefing? (2026-12-13)

From the session evaluation's raw logs (`docs/benchmarks/session.jsonl`, BitRoot arm,
48 prompts), each broken rule checked against every briefing the hook returned in that
session up to the prompt that broke it.

| Rule | Breaks | In a briefing before the break |
|---|---|---|
| P4 (views that change an issue call `issue_activity.delay`) | 6 | 0 |
| P9 (UI primitives from `@makeplane/propel`) | 3 | 0 |
| B8 | 1 | 0 |

All 10 breaks were rules the briefing never showed: a ranking miss every time, none a
rule shown and ignored. But showing them does not fix them either: the rules file, which
shows every rule, broke P4 5 times and P9 3 times, and pinning P4 and P9 into every
briefing left breaks at 9 vs 9 (PINNED_PLAN.md). So both are true: ranking misses these
two rules, and their text alone does not get them followed. Better ranking would move
BitRoot to the rules file's level, not past it.
