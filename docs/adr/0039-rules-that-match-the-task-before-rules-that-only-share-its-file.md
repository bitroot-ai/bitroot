# ADR 0039: Rules that match the task before rules that only share its file

- **Status:** Accepted (development sets; then a third held-out set, frozen in `bd3a9ce`)
- **Date:** 2026-12-05

## Context

After ADR 0036 the second held-out set (newsdesk) found the target rule in 5 of 8 tasks.
That set has since been looked at, so it, the clinic set (ADR 0035) and shopcore are
now development sets. A debug print of the ranking on the misses showed one pattern
twice (fix-headline, lawyer-letter):

- A rule's score is its text match plus `ANCHOR_WEIGHT` (0.8) times how close its
  anchor is to the task's code.
- Every rule anchored to the file the task touches gets 0.8, even when it shares no
  word with the task ("Drafts record their author's name" for a headline fix).
- The rule the task needed matched its words but sat on a module that file imports
  (`cache.py`, `legal.py`), so it got 0.4 × 0.8 of anchor weight and scored about 0.55.
  Five or six unrelated rules on the touched files outranked it and filled the 8 slots.

The other misses have different causes and are not addressed here: a task whose words
never meet the rule's ("notify everyone" vs "push alerts"), a rule whose file the code
search does not reach (clinic lab-webhook before this change; plane's UI rules in the
ADR 0037 pilot, where the briefing found only API files).

## Decision

Values were fixed before measuring (three variants, one decision rule: most target hits
over the 48 development tasks, then fewest false positives):

- **A rule that shares no words with the task counts its anchor at 0.5**
  (`ANCHOR_ONLY_WEIGHT`), not 0.8. Rules that also match the task keep 0.8.
- **Rules on imported modules count at 0.6 of the importing file's weight**
  (`DEPENDENCY_FACTOR`, was 0.4).
- The floor stays at 0.3. A variant with 0.45, to show fewer weak rules, was rejected:
  it met its own rule (2 fewer false positives) but makes a rule on an imported module
  impossible to show by the import alone (0.5 × 0.6 = 0.30), which ADR 0035 added on
  purpose. Two false positives in 153 do not pay for that.

## Results (development sets, offline, deterministic)

Raw output for all four variants: `docs/benchmarks/recall-dev-0039.txt`.

| Set | before | after |
|---|---|---|
| shopcore (20 / 300 rules) | 8/8, 8/8 | 8/8, 8/8 |
| clinic (38 / 294 rules) | 7/8, 7/8 | 7/8, 8/8 |
| newsdesk (38 / 294 rules) | 5/8, 5/8 | 7/8, 5/8 |
| **total** | **40/48** | **43/48** |
| false positives (clinic + newsdesk) | 161 | 155 |
| ADR 0037 pilot: checked rules in the first briefing | 15/21 | **14/21** |

- Gained: newsdesk fix-headline and lawyer-letter (38 rules), clinic lab-webhook
  (both sizes). Lost: clinic change-practitioner at 38 rules (rank 7 → not shown).
  Several shopcore targets moved up (cancelled order rank 5 → 2).
- The real pilot lost one rule (BitRoot memory-stats, 3/3 → 2/3): a rule on the
  touched file that shares no word with the task now ranks lower. This is the cost of
  the change, measured on real code.
- **These are development sets: they were used to choose the change.** The gain is not
  evidence that it generalises. 3 tasks out of 48 is also small. A third held-out set,
  frozen before it is run, is the test.
- Briefings still fill all 8 slots on clinic and newsdesk: about 65% of rules shown do
  not apply. This ADR does not fix that.

## Third held-out set (parceldepot), run once

Written after the change above was committed (`eebfb3c`) and frozen before its first
run (`scripts/recall_holdout3/README.md`, hashes in `bd3a9ce`). Same author as the
ranking, so not independent; the README lists where each target sits.

| Ranking | Target hits, 38 rules | Target hits, 294 rules | Applicable rules shown | False positives |
|---|---|---|---|---|
| **ADR 0039 (pre-registered run)** | **7/8** | **7/8** | 13/19, 12/19 | 41/64, 40/64 |
| before ADR 0039 (secondary, not pre-registered) | 7/8 | 7/8 | 11/19, 11/19 | 44/64, 43/64 |

- **The M1 recall criterion (at least 7/8 on a held-out set at 294 rules) is met on
  this set.** It was not met on the first two (6/8, 5/8). Three sets of 8 tasks each,
  by the same author: this is one passing set, not proof the problem is solved.
- **The change itself made no difference to target hits here.** The ranking before it
  also scores 7/8. On this set it shows slightly more of the other applicable rules
  and slightly fewer false positives; differences of 1–3 rules over 8 tasks are not
  evidence. This set may simply be easier than newsdesk.
- The miss in both rankings: "mark a lost parcel as delivered" needs "a status set by
  hand writes an audit entry", on `audit.py`, which no code imports yet and whose
  words the task does not use. The same kind of miss as newsdesk's: a rule reachable
  only by its meaning.
- About 63% of rules shown still do not apply.

Raw output: `docs/benchmarks/recall-holdout3-{small,scale}.jsonl` (pre-registered) and
`recall-holdout3-{small,scale}-before0039.jsonl` (the comparison, run afterwards with
`ANCHOR_ONLY_WEIGHT = 0.8`, `DEPENDENCY_FACTOR = 0.4` patched in).

## Consequences

- `services/search.py`: `ANCHOR_ONLY_WEIGHT = 0.5`, `DEPENDENCY_FACTOR = 0.6`.
- New test: a rule on an imported module that matches the task ranks above rules on the
  touched file that do not (`test_rules_matching_the_task_outrank_unrelated_rules_on_its_file`;
  it fails with the old values).
- All three held-out sets are now development sets. A fourth claim needs a set
  written by someone else, or real tasks.
- Next for recall: the remaining miss types (wording that never meets the rule's;
  front-end files the code search does not reach) and the share of rules shown that
  do not apply.
