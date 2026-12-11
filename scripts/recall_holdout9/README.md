# Ninth held-out recall set (pre-registered)

Written on 2026-12-09 after ADR 0066, before any code for the change it measures.

On the eighth set, three target rules were missed with or without imported ADRs:
"whole pence, never floats" for "10% off on Tuesdays", the stock-ledger rule for "two
tills cannot both sell the last pot", and the customer-input rule for "enter their
postcode on the website". Each task implies an engineering concern (money, concurrent
changes, input from people) without the words BitRoot's concern table (ADR 0036)
looks for.

The planned change (ADR 0067) widens how tasks are matched to concerns: more cues,
patterns such as "50%", and concerns the table lacks. It is tuned on the eighth set,
which is now a development set. This set measures it on a project, rules and tasks no
ranking has seen, frozen before that change is written. Same author as the change.
The author had seen these tasks when writing the change; its vocabulary must be
general software-engineering vocabulary, not words taken from these tasks, and the ADR
says so.

## What it contains

- `fixture/`: **bikes**, a city bike-share: docks, rides, fares, members, passes,
  repairs, the rider app's API, input checks, notifications, an audit trail.
- `rules.json`: 14 hand-written rules, loaded through CLAUDE.md (`--import named`).
  - **8 targets** (`t-*`), one per task, each about a concern the task implies but
    does not name: money, concurrent changes, input from the app, staff actions and
    the audit trail, quiet hours for messages, deleting data, time, personal data.
  - 6 rules about modules (`m-*`).
- `tasks.json`: 8 change requests, written as an operations manager would ask.
- `scale.py`: 40 generated ADRs in `docs/adr`, as in the eighth set (new seed and
  topics). The `small` variant has none.

## Pre-registered method (fixed before the first run)

Runner: `scripts/recall_eval.py`, unchanged.

1. **Baseline:** both variants with `--import named` at the commit that freezes this
   set, to `docs/benchmarks/recall-holdout9-{small,scale}-import-named-baseline.jsonl`.
2. **After the change:** the same at the commit that makes it, to
   `docs/benchmarks/recall-holdout9-{small,scale}-import-named.jsonl`.

**Bar, at the scale variant:**

1. Target rule in the briefing: **at least 6 of 8**, and at least 2 more than the
   baseline.
2. False positives among rules shown: no more than the baseline plus 25%.

Regression checks after the change: sets 1–8 at their recorded variants (1–7 scale;
7 import named and bare at scale; 8 small and scale import named). Target hits must
be no lower than at their latest recorded result. Results are recorded whatever they
show.

## Rules for using this set

- Do not tune the ranking on this set; after the post-change run it is a development
  set.
- Do not edit the fixture, rules, tasks, generator or this method after this commit.
