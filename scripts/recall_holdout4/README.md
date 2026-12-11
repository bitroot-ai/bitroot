# Fourth held-out recall set (pre-registered)

Written on 2026-12-07 after the full real-repository evaluation (ADR 0040) found that
Bitroot's briefing misses rules about changes in general. There, "every feature gets
tests" reached the briefing in 3 of 48 runs, and agents briefed by Bitroot wrote tests
far less often than agents given a rules file. This set measures whether a briefing
carries such rules, on a project, rules and tasks no ranking has seen. It is frozen
before any ranking change for this problem is written, and before its first run.

## What it contains

- `fixture/`: **gymbook**, bookings for a chain of fitness studios (members,
  memberships, classes, waitlists, check-in, payments, trainers, reports, a member
  app API, numbered migrations, a changelog and a Makefile). New domain and code.
- `rules.json`: 38 hand-written rules.
  - **Six process rules** (`p-*`), about changes in general rather than one module,
    worded the way real CLAUDE.md and AGENTS.md files word them (several styles: "each",
    "always", "any", "no", and no quantifier at all):
    `p-tests` "New behaviour ships with a test that fails without it" (anchored to
    `tests/conftest.py`), `p-changelog` (anchored to `CHANGELOG.md`), `p-migration`
    (to `gym/migrations/__init__.py`), `p-check` (to `Makefile`), `p-docstring`
    (no anchor), `p-trailers` (commit messages; no anchor).
  - 32 module rules anchored to the files they cover, including near misses and rules
    that use "every" or "all" about one module (`a-api-owner`, `a-sql-in-db`,
    `a-reports-studio`).
- `tasks.json`: 8 change requests written the way a product owner would ask. Every
  task lists `p-tests`, `p-changelog`, `p-check` and `p-docstring` as applicable
  (`expected` or `also`), the two schema changes also `p-migration`. `p-trailers` is
  `relevant` everywhere (it matters at commit time). Five tasks have a process rule as
  `expected` (the rule most likely broken), three a module rule.
- `scale.py`: 248 generated module rules (the third set's shapes, reworded for a gym)
  plus 8 generated rules about changes in general for parts of the company the tasks
  never touch (Terraform, the mobile app, dashboards, the marketing site), worded with
  "every", "always", "never", "any". 294 rules in all.
- `process_recall.py`: computes the measure below from a recorded run.

## Pre-registered method (fixed before the first run)

Runner: `scripts/recall_eval.py`, unchanged (offline, no agent, no model; the briefing
comes from the same code path as `bitroot hook`).

1. **Baseline:** run both variants once at the commit that freezes this set, before any
   ranking change, to `docs/benchmarks/recall-holdout4-{small,scale}-baseline.jsonl`.
2. **After the change:** run both variants once at the commit that makes the change,
   to `docs/benchmarks/recall-holdout4-{small,scale}.jsonl`.

Measures, on the **scale variant (294 rules)** unless stated:

- **Primary: process-rule recall.** Over the 8 tasks, applicable process rules shown /
  applicable process rules (34 in all), from `process_recall.py`.
- **`p-tests` shown**, X/8 tasks (the rule type that failed in ADR 0040).
- **Target hit** (`expected` in the briefing), X/8, as in the earlier sets; the M1
  criterion is at least 7/8.
- All-applicable recall and false positives, as `recall_eval.py report` prints them.
- The same on the small variant (38 rules).

**Bar for the change, set now:** at the scale variant, `p-tests` shown in at least
7/8 tasks, process-rule recall at least 50% (17/34), and target hits no lower than the
baseline's. Results are recorded whatever they show.

## Rules for using this set

- Do not tune the ranking on this set. After the post-change run it is a development
  set, like the first three.
- Do not edit the fixture, rules, tasks, generator or this method after this commit.
  A fix is a new set.
- The three earlier sets are run again after the change and reported, as regression
  checks (they are development sets).
