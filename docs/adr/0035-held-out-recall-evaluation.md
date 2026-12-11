# ADR 0035: A held-out recall evaluation, and what it found

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

The memory ranking for briefings (ADR 0031) was tuned on the memory benchmark's eight
recall tasks (shopcore): 8/8 with 20 rules and 6/8 with 300. A score on the same tasks
used for tuning says little about other projects. The M1 exit criterion asks for
recall of at least 7/8 on an evaluation set not used for tuning, with false positives
recorded as well as misses.

## Decision

**A held-out set, frozen before it was run** (`scripts/recall_holdout`, commit
`eda41fa`):

- **clinicbook**, a new fixture in a different domain (clinic appointments) with its
  own code.
- 38 hand-written rules. Eight are tested; the rest include near misses on the same
  topics.
- 8 tasks, each labelled with `expected` (the target), `also` (other rules that
  apply) and `relevant` (fine to show).
- A generator for 256 distractor rules in new wording, for 294 rules in all.

The README records the criterion, the scoring and the SHA-256 of every file. The hashes
were checked again just before the runs.

**A generic offline runner** (`scripts/recall_eval.py`). For each task it produces the
first briefing `bitroot hook` would give, through the same code path, and matches the
rule lines by title. It writes every briefing in full, refuses to overwrite a recorded
result, and is tested on a made-up suite (`tests/test_recall_eval.py`).

**Each variant was run once.** Raw output: `docs/benchmarks/recall-holdout-small.jsonl`
and `recall-holdout-scale.jsonl`. The ranking was not changed after the runs. Changing
it on the strength of this set would use up the set: the next claim would then need a
new one.

## Results (measured 2026-12-05, ranking as of `267b655`)

| Variant | Target rule in briefing | Applicable rules shown | False positives | Median briefing |
|---|---|---|---|---|
| small (38 rules) | **6/8** | 16/21 | 39 of 64 shown | 1,601 chars |
| scale (294 rules) | **6/8** | 16/21 | 39 of 64 shown | 1,668 chars |

**The M1 criterion (at least 7/8) is not met.**

Misses, the same two in both variants:

- **no-show** ("Mark an appointment as a no-show and remember when that happened").
  Missed: the time-zone rule, anchored to `clinic/tz.py`. `appointments.py`, which the
  briefing points to, imports `tz`. Yet all eight slots went to rules anchored to
  `appointments.py` and `api.py`, or matching "appointment" or "invoice". Nothing in
  the task's words matches the rule, and the dependency signal did not outrank
  same-file rules.
- **lab-webhook** ("…the URL comes from LAB_WEBHOOK_URL"). Missed: "read
  configuration with settings.get, never os.environ". No word connects an
  upper-case environment-variable name to the rule. In the scale variant, "lab" also
  pulled in three generated rules about the `labs` module.

False positives: every briefing showed 8 rules, the most allowed, and 39 of the 64
did not apply to their task. That is 61%, so over half of what the briefing shows is
noise. Most were rules anchored to the same files as the code pointers (for example
double booking, working hours and status values on every appointment task), plus
near misses such as the email-template rule on the SMS task. Slots are filled by
whatever scores above the floor, and the floor rarely cuts anything.

Reading the results:

- 8 tasks is a small sample. 6/8 against a 7/8 target is one task short. That shows
  the target is not met here; it does not measure the ranking precisely.
- Growing from 38 to 294 rules did not cost a hit on this set, unlike the tuning set
  (8/8 to 6/8). The generated distractors are uniform and easy to rank below
  hand-written rules, so this says little about real rule sets of that size.
- The same person wrote the ranking and this set (see the set's README). The two
  misses are the kind of task where the ranking's design is weakest: rules a task needs
  through meaning rather than words, and rules on imported modules competing with
  rules on the files themselves.

## Consequences

- M1's recall criterion stays open. Candidate changes, not yet built:
  - Stop filling every slot. Show fewer rules when only weak ones match; this would cut
    false positives directly.
  - Weight rules on imported modules against rules that are only on the same file.
  - Give memories a few searchable aliases written by people, such as "env var" for
    the settings rule. This stays deterministic, with no model in the core.
- Any such change must be measured on the tuning set and then on a **new** held-out
  set. This one has now been looked at; using it again would report a tuned number.
- The runner works for any suite in this format, so a held-out set written by someone
  other than the ranking's author can be added without new code.
