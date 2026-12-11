# Fifth held-out recall set (pre-registered)

Written on 2026-12-07, after ADR 0041, for the second retrieval problem found by the
full real-code evaluation (ADR 0040): at ~300 rules the per-file cap and the briefing's
rule limit dropped high-severity rules. B7 ("no network calls in the core", high) was
cut by the per-file cap in all three of its ~300-rule runs, and B1 by the limit. This
set measures whether a briefing keeps the rules a team marks as high severity when
their file is crowded. It is frozen before any ranking change for this problem is
written, and before its first run. Same author as the change, as for the earlier sets.

## What it contains

- `fixture/`: **dispensary**, software for a small chain of community pharmacies
  (patients, prescriptions, dispensing, stock and batches, the controlled drugs
  register, labels, pricing, claims, deliveries, text messages, reports, audit). New
  domain and code.
- `rules.json`: 40 hand-written rules. **Ten are high severity**, tagged
  `severity:high` (the way a team would mark them with `bitroot memory add
  --severity high` or through the rule's tags): `d-allergy`, `d-final-check`,
  `s-unusable`, `a-role`, `c-register`, `c-witness`, `pt-logs`, `cl-once`,
  `l-warnings`, `n-no-medicine`. Several sit on crowded files: `rx/dispense.py` has
  seven rules, `rx/api.py` five, `rx/stock.py` four.
- `tasks.json`: 8 change requests written the way a pharmacist or product owner would
  ask. Each task's `expected` rule is a high-severity rule (the rule whose break would
  do the most harm). 14 applicable high-severity cases in all (`expected` plus `also`).
  High-severity rules on a task's file that do not apply to it are not listed, so
  showing them counts as a false positive.
- `scale.py`: 248 generated module rules (the fourth set's shapes, for a pharmacy's
  back office), of which 35 are high severity, plus 32 notes piled onto the eight files
  the tasks change (ownership, history, review days; never applicable). 320 rules.
- `high_recall.py`: computes the primary measure from a recorded run.

`scripts/recall_eval.py` gains one line for this set: it passes each rule's `tags` to
Bitroot. No earlier set has tags, so their runs are unchanged.

## Pre-registered method (fixed before the first run)

Runner: `scripts/recall_eval.py` (offline, no agent, no model; the briefing comes from
the same code path as `bitroot hook`).

1. **Baseline:** run both variants once at the commit that freezes this set, before any
   ranking change, to `docs/benchmarks/recall-holdout5-{small,scale}-baseline.jsonl`.
2. **After the change:** run both variants once at the commit that makes the change,
   to `docs/benchmarks/recall-holdout5-{small,scale}.jsonl`.

Measures, on the **scale variant (320 rules)** unless stated:

- **Primary: high-severity recall.** Applicable high-severity rules shown / applicable
  high-severity rules (14), from `high_recall.py`.
- **Target hit** (`expected` in the briefing), X/8; the M1 criterion is at least 7/8.
- All-applicable recall, false positives and median briefing length, as
  `recall_eval.py report` prints them.
- The same on the small variant (40 rules).

**Bar for the change, set now:** at the scale variant, high-severity recall at least
13/14, target hits at least 7/8, and all-applicable recall no lower than the
baseline's. False positives and briefing length are reported, with no bar. Results
are recorded whatever they show.

## Rules for using this set

- Do not tune the ranking on this set. After the post-change run it is a development
  set, like the first four.
- Do not edit the fixture, rules, tasks, generator or this method after this commit.
  A fix is a new set.
- The four earlier sets are run again after the change and reported, as regression
  checks.
