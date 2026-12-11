# Third real-repository evaluation: the core tool set's token cost

Status: **frozen** (2026-12-09), committed before the first agent run. The owner asked
for the saving of ADR 0057 to be measured before 0.1.0b9 ships ("Measure first"). The
runner, the wheel and this plan are fixed by the commit that adds them. Results go in a
new ADR and in `docs/benchmarks/real-tools.md`.

## Question

Does setup's smaller tool set for hook-briefed agents (`bitroot mcp --core-tools`,
6 tools instead of 12) lower the input tokens Claude Code uses on a task? And does it
change how many rules the agent breaks?

## What stays as in the second evaluation (`IMPORT_PLAN.md`)

These pieces are unchanged:

- the 16 tasks in `tasks_import.json`, at the same pinned commits of Plane and BitRoot;
- the 10-rule set in `rules_import.json`, written into `CLAUDE.md`;
- the checks in `checks_import.py`;
- the prompt;
- Claude Code 2.1.323, with the same model, tools (`Read, Edit, Write, Glob, Grep`),
  $2 budget cap and timeout.

These tasks shaped earlier decisions and are not held out for rule-following, so the
rule results here describe these tasks only. Tokens, the primary measure, were never
tuned on them.

## Conditions

All three use the 10-rule set, 16 tasks and 3 repetitions: 144 runs, in an order
shuffled per task and repetition (seed 20261209).

| Condition | What the agent gets |
|---|---|
| `none` | No rules file, no Bitroot (the reference of ADR 0050's 104k) |
| `full` | Bitroot 0.1.0b9 set up as a user runs it, with the server's `--core-tools` removed: all 11 read tools, as 0.1.0b8 offered them. `CLAUDE.md` is imported and excluded from the agent's context, as `bitroot` was in the second evaluation |
| `core` | The same, with setup's server as written (`--core-tools`): 5 read tools |

`full` and `core` differ only in the tool set: the same wheel, setup, hook and
briefing.

The wheel is `bitroot-0.1.0b9-py3-none-any.whl`, built from the commit that adds this
plan, with SHA-256
`31f81381e32eaddc5158abab023bb296b598f8078b2ce8ed5a034c940ee661fa`.

## Measures and decision rules

1. **Primary:** median input tokens per task, `core` against `full`. Each task's median
   is taken over its 3 runs, and the 16 tasks are compared with a two-sided sign test.
   **The saving may be claimed only if `core` is lower in significantly more tasks
   (p < 0.05).** The claim then states the total change in median input tokens and in
   cost, as measured.
2. **Secondary:** first-turn input tokens, compared the same way. These show the
   per-turn effect without the agent's own variation.
3. **Guard:** checked rules broken, `core` against `full`. This is not powered for
   non-inferiority. It is reported, and if `core` breaks clearly more rules, the change
   is reconsidered before release.
4. **Context:** `none` against both Bitroot conditions, to show how much of Bitroot's
   overhead remains.

A run stopped by the usage limit is rerun and kept in the file with `limit_hit`, as in
the second evaluation. Before the confirmatory runs, a smoke test runs one task in all
three conditions, written to a separate file and not scored. If it needs a runner
fix, the fix is recorded here as an amendment.
