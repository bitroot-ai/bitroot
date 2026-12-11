# Eighth held-out recall set (pre-registered)

Written on 2026-12-09 after ADR 0065, before any code for the change it measures.

In the multi-session memory evaluation (ADR 0065), the hand-written rule "No network
calls and no AI models in the core" never reached the briefing for "Add `bitroot
version --check`, which tells the user whether a newer BitRoot release is available".
BitRoot's own tree has 36 imported ADRs, and they took all 8 rule slots, matching the
task on everyday words ("version", "check", "release"). The rule itself shares no words
with the task: the task implies the network without saying so. The agent broke the
rule in all three runs.

The planned change (ADR 0066) does two things: it widens the existing "calls to other
systems" concern so tasks about newer or published versions imply the network, and it
stops imported documents from taking every slot from a team's own rules. This set
measures both on a project, rules and tasks no ranking has seen, frozen before that
change is written. Same author as the change, as for the earlier sets. The author had
seen these tasks when writing the change; its vocabulary must be general
software-engineering vocabulary, not words taken from these tasks, and the ADR says so.

## What it contains

- `fixture/`: **nursery**, till and back-office software for a garden centre: plants,
  stock, the till, loyalty cards, van deliveries, labels, customer web forms, weekly
  reports.
- `rules.json`: 14 hand-written rules, loaded through CLAUDE.md as `bitroot setup`
  does (`--import named`).
  - **8 targets** (`t-*`), one per task. Each is about an engineering concern the task
    implies but does not name: the network, personal data, money, time, concurrent
    stock changes, errors, per-shop configuration, customer input.
  - 6 rules about modules (`m-*`).
- `tasks.json`: 8 change requests, written as a shop manager would ask.
- `scale.py`: 40 generated ADRs in `docs/adr`, imported as decisions. They use the
  shop's everyday words and none is needed by any task.
- The `small` variant has no ADRs: the same rules and tasks without the crowd.

## Pre-registered method (fixed before the first run)

Runner: `scripts/recall_eval.py`, unchanged.

1. **Baseline:** both variants with `--import named`, at the commit that freezes this
   set, to `docs/benchmarks/recall-holdout8-{small,scale}-import-named-baseline.jsonl`.
2. **After the change:** the same, at the commit that makes it, to
   `docs/benchmarks/recall-holdout8-{small,scale}-import-named.jsonl`.

**Bar, at the scale variant (40 ADRs):**

1. Target rule in the briefing: **at least 6 of 8**, and above the baseline.
2. Target rule in the briefing at scale no lower than in the small variant less one.

Regression checks, after the change: the seven earlier sets' scale variants, and the
import-named and import-bare scale variants of the first set, are run again. Their
target hits must be no lower than at their latest recorded result. ADRs shown, false
positives and briefing length are reported with no bar. Results are recorded whatever
they show.

## Rules for using this set

- Do not tune the ranking on this set; after the post-change run it is a development
  set.
- Do not edit the fixture, rules, tasks, generator or this method after this commit.
