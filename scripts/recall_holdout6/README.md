# Sixth held-out recall set (pre-registered)

Written on 2026-12-07 after ADR 0043. That change kept relevant high-severity rules
ahead of the per-file cap and the limit, but at most four. On the fifth set three
applicable high-severity rules were still missing. They were candidates, but lost to
other high-severity rules on code the task reaches that did not apply. The planned
change lists the titles of the remaining high-severity rules on code the task reaches,
after the main rules. This set measures it on a project, rules and tasks no ranking has
seen. It is frozen before that change is written, and before its first run. Same author
as the change, as for the earlier sets.

## What it contains

- `fixture/`: **paydesk**, payroll for small and medium employers (employees, tax and
  NI, pensions, timesheets, leave, expenses, the payroll run, payslips, bank files,
  the ledger, year-end, emails, an HTTP API). `pay/payroll_run.py` imports eight
  modules, so tasks that touch it reach many rules. New domain and code.
- `rules.json`: 40 hand-written rules. **Eleven are high severity** (`severity:high`):
  `r-rerun`, `e-bank-logs`, `e-salary-approval`, `t-code`, `pn-optout`, `b-once`,
  `ps-own`, `ts-approved`, `lv-ssp`, `n-no-amounts`, `a-scope`.
- `tasks.json`: 8 change requests. Seven have a high-severity `expected` rule; one
  (`bonus`) has none applicable, so high-severity rules shown there are all false
  positives. 12 applicable high-severity cases in all (`expected` plus `also`).
- `scale.py`: the fifth set's generator, for a payroll company's back office. That is
  248 module rules, 40 of them high severity, plus 32 notes on the eight files the
  tasks change. 320 rules in all.
- `high_recall.py`: the primary measure, as in the fifth set.

## Pre-registered method (fixed before the first run)

Runner: `scripts/recall_eval.py`, unchanged since the fifth set.

1. **Baseline:** both variants once at the commit that freezes this set, to
   `docs/benchmarks/recall-holdout6-{small,scale}-baseline.jsonl`.
2. **After the change:** both variants once at the commit that makes it, to
   `docs/benchmarks/recall-holdout6-{small,scale}.jsonl`.

Measures, on the **scale variant (320 rules)** unless stated:

- **Primary: high-severity recall**, applicable high-severity rules shown / 12.
- **Target hit**, X/8.
- All-applicable recall, false positives, rules shown and median briefing length.
- The same on the small variant (40 rules).

**Bar for the change, set now:** at the scale variant, high-severity recall at least
11/12, target hits no lower than the baseline's, and all-applicable recall no lower
than the baseline's. False positives, rules shown and briefing length are reported,
with no bar; the change is expected to raise all three. Results are recorded whatever
they show.

## Rules for using this set

- Do not tune the ranking on this set; after the post-change run it is a development
  set.
- Do not edit the fixture, rules, tasks, generator or this method after this commit.
- The five earlier sets are run again after the change, as regression checks.
