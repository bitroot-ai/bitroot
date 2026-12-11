# Held-out recall set (pre-registered)

A second, independent check of whether a Bitroot briefing contains the team rules a
task needs (ADR 0035). The memory benchmark's recall tasks (scripts/memory_bench)
were used to tune the memory ranking (ADR 0031), so their 8/8 and 6/8 do not show how
the ranking does on rules and tasks it has never seen. This set is that test.

## What it contains

- `fixture/`: **clinicbook**, a small appointment-booking service for clinics
  (patients, appointments, reminders, invoices). It has a different domain, code and
  vocabulary from the tuning fixture (shopcore).
- `rules.json`: 38 hand-written team rules anchored to the files they cover (some to
  none). Eight are the rules the tasks test. The others include near misses on the
  same topics that do not apply to any task, such as email templates next to the SMS
  consent rule, or audit retention next to the audit rule.
- `tasks.json`: 8 tasks written the way a developer would ask, without the rule's
  words where that is natural. Each task lists:
  - `expected`: the rule the task would most likely break. This is the target.
  - `also`: other rules the task should also follow.
  - `relevant`: rules it is reasonable to show for this task, though not needed.
- `scale.py`: 256 generated rules for 32 generated clinic modules, so the project has
  294 rules. They avoid the topics of the eight tested rules and use new wording, not
  the tuning set's templates.

## Pre-registered method (fixed before the first run)

The runner is `scripts/recall_eval.py`, offline and with no agent. For each variant it:

1. copies the fixture (plus `scale.build` for the scale variant) and commits it to a
   new git repository;
2. registers and indexes it with its own `BITROOT_HOME`, and records every rule as a
   person's memory anchored to its files;
3. for each task, produces the first briefing `bitroot hook` would give, through the
   same code path (`interfaces/cli/hook.briefing_for`), for the prompt
   `scripts/agent_bench.PROMPT` with the task filled in;
4. reads the rule lines (`- kind: title`) from the briefing and maps titles to ids.

Measures, per task and in total:

- **Primary: target hit.** The `expected` rule appears in the briefing. Reported as
  X/8 on the **scale variant (294 rules)**. The M1 exit criterion is **at least 7/8**.
- Target hits on the small variant (38 rules).
- **All-applicable recall:** shown rules from `expected` + `also`, over all of them.
- **False positives:** shown rules that are in none of `expected`, `also` or
  `relevant`. Reported per task and in total, with the number of rules shown.

Each variant is run once. The raw output (the full briefing text for every task) is
kept in `docs/benchmarks/recall-holdout-{small,scale}.jsonl`, whatever it shows.

## Rules for using this set

- **Do not tune the ranking on this set.** If the ranking changes later, the old
  results stay as they are, and a new run is reported as a new run next to them. If
  this set has been looked at while changing the ranking, it is no longer held out,
  and a fresh set is needed for the next claim.
- Do not edit the files below after the first run. Their hashes are recorded so a
  change can be seen.
- 8 tasks is a small sample. A difference of one task is not evidence that one
  ranking is better than another.

## Limitations

- **The same author wrote the ranking and this set.** The tasks were written to be
  realistic, not to suit the ranking, and the labels were fixed before any run. Still,
  someone who knows how the ranking works may phrase tasks in ways it handles. A set
  written by someone else would be a stronger test.
- The `relevant` labels are judgement calls, so the false-positive count depends on
  them. The labels are in `tasks.json` for anyone to check.
- The generated rules are simpler and more uniform than a real team's rules.

## Frozen files (SHA-256)

- `rules.json`: `d55940b87e3cc8f4f0e0150aebea0fd25152b284a86927457d4c75201074e3e7`
- `tasks.json`: `ffc33f7e844cc64254af5352f72a50da453e729d31c495e215e49e89dffea7f1`
- `scale.py`: `32fece805cb057115a6606dee9b878c5823846be459f6b8c1f9a4c6e613e1502`
- `fixture/` (every file, sorted, hashed together): `3a642b099f85274e455aa31eadf07d2ecdda2feddf5444b993e32668928ccdef`

Check with `shasum -a 256 rules.json tasks.json scale.py` and
`find fixture -type f | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256`.
