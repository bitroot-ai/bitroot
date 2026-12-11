# Seventh held-out recall set (pre-registered)

Written on 2026-12-07 after ADR 0046, before any code for the change it measures.

P1.5's acceptance asks, on a new held-out set at ~300 rules:
- every rule about every change in the briefing of every task;
- no high-severity rule dropped;
- the target rule in at least 7 of 8 briefings.

On the fourth set, rules about changes in general lost their slots to rules about one
kind of change ("Docker image changes always pin the base image by digest"). Rules that
apply to a kind of change were missed when the task did not use their words ("Schema
changes always come with a migration" for "make the phone number required").

The planned change gives rules a **scope**: every change, a kind of change (database,
dependencies, the API, customer-facing text, and so on), or code (as now). The briefing
then picks rules by the kinds of change a task involves. This set measures it on a
project, rules and tasks no ranking has seen, frozen before that change is written.
Same author as the change, as for the earlier sets. The author had seen these tasks
when writing the change; its vocabulary must be general software-engineering
vocabulary, not words taken from these tasks, and the ADR says so.

## What it contains

- `fixture/`: **boxoffice**, ticket sales for small venues: events, seat maps, orders,
  card payments, refunds, e-tickets with QR codes, check-in, customer emails in more
  than one language, a partner API, numbered migrations, `pyproject.toml`,
  `docs/dependencies.md`, `locales/en.json`.
- `rules.json`: 40 hand-written rules.
  - **4 about every change** (`p-*`): tests, changelog, `make lint`/`make test`, type
    hints. They apply to all 8 tasks: 32 cases.
  - **4 about one kind of change** (`s-*`): a new migration for database changes,
    documenting new packages, API responses only gain fields, and customer-facing text
    through `t()`. 8 applicable cases.
  - **5 high severity** (`h-*`), 3 applicable cases.
  - 27 rules about modules.
- `tasks.json`: 8 change requests, written as a product person would ask. Each has
  one `expected` (target) rule. Four targets are about one kind of change (`s-*`),
  three are high severity, and one is a module rule.
- `scale.py`: 31 generated modules with 8 rules each (248), plus 9 generated rules about
  other kinds of change (infrastructure, containers, CI, mobile apps, dashboards, the
  data warehouse, the marketing site). Some of those use the same words as the tested
  kinds ("schema", "translated", "packages") on purpose; none applies. 297 rules.
- `measure.py`: the measures by group, below.

## Pre-registered method (fixed before the first run)

Runner: `scripts/recall_eval.py`, unchanged since the fifth set.

1. **Baseline:** both variants once at the commit that freezes this set, to
   `docs/benchmarks/recall-holdout7-{small,scale}-baseline.jsonl`.
2. **After the change:** both variants once at the commit that makes it, to
   `docs/benchmarks/recall-holdout7-{small,scale}.jsonl`.

**Bar, at the scale variant (297 rules):**

P1.5 acceptance:
1. Rules about every change: **32/32**.
2. High-severity rules: **3/3**.
3. Target rule in the briefing: **at least 7/8**.

For the change itself:
4. Rules about one kind of change: **at least 6/8**, and no lower than the baseline.
5. All applicable rules shown: no lower than the baseline.

False positives, the generated rules about other kinds of change that are shown, rules
shown and briefing length are reported with no bar. Results are recorded whatever they
show. If any of 1–3 fails, P1.5 stays open.

## Rules for using this set

- Do not tune the ranking on this set; after the post-change run it is a development
  set.
- Do not edit the fixture, rules, tasks, generator or this method after this commit.
- The six earlier sets are run again after the change, as regression checks.
