# Third held-out recall set (pre-registered)

A fresh check of whether a Bitroot briefing contains the team rules a task needs. The
first two held-out sets (scripts/recall_holdout, scripts/recall_holdout2) were looked
at while the ranking of ADR 0036 and ADR 0039 was built, so they are now development
sets. This set was written after the ADR 0039 change was committed (`eebfb3c`) and is
frozen before its first run.

## What it contains

- `fixture/`: **parceldepot**, software for a parcel depot (parcels, courier labels,
  customs papers, dangerous goods, driver routes, returns, messages to recipients).
  Its domain, code and vocabulary differ from the earlier fixtures (shopcore,
  clinicbook, newsdesk).
- `rules.json`: 38 hand-written team rules anchored to the files they cover. Eight are
  the rules the tasks test. The rest include near misses on the same topics, such as
  the courier timeout next to the idempotency key, or the return window next to when a
  return is paid back.
- `tasks.json`: 8 tasks written the way a product owner or developer would ask, without
  the rule's words where that is natural. Each task lists:
  - `expected`: the rule the task would most likely break. This is the target.
  - `also`: other rules the task should also follow.
  - `relevant`: rules it is reasonable to show for this task, though not needed.
- `scale.py`: 256 generated rules for 32 generated depot modules, so the project has
  294 rules. They avoid the topics of the eight tested rules. Their shapes follow the
  second set's generator (create through a factory, hidden or retired rows, owning
  team, batch size, …) with new wording.

**Where the targets sit.** Written to be a realistic mix, not to suit ADR 0039:

- In the module the task's code calls directly or imports: customs (parcels imports
  customs), hazmat (labels imports hazmat), carriers (labels imports carriers).
- In a module the task would add a call to, not yet imported by the code it starts
  from: audit (nothing imports it yet), notify (nothing calls it on loading).
- In the module the task changes: routes (driving time), drivers (licence numbers),
  returns (paying back).
- Concerns in ADR 0036's thesaurus: few. Money (refunds) and time (quiet hours)
  touch it; customs, dangerous goods, driving time, audit trails, private data in logs
  and repeat-safe calls are not named there.

## Pre-registered method (fixed before the first run)

The runner is `scripts/recall_eval.py`, unchanged, offline and with no agent, at the
ranking of commit `eebfb3c` (ADR 0039). The steps are the first set's.

Measures, per task and in total:

- **Primary: target hit.** The `expected` rule appears in the briefing. Reported as
  X/8 on the **scale variant (294 rules)**. The M1 exit criterion is **at least 7/8**.
- Target hits on the small variant (38 rules).
- **All-applicable recall:** shown rules from `expected` + `also`, over all of them.
- **False positives:** shown rules that are in none of `expected`, `also` or
  `relevant`, per task and in total, with the number of rules shown.

Each variant is run once, at the commit that freezes this set. The raw output is kept
in `docs/benchmarks/recall-holdout3-{small,scale}.jsonl`, whatever it shows.

## Rules for using this set

- **Do not tune the ranking on this set.** A later ranking change is reported as a new
  run next to these results. Once this set has informed a change, it is no longer held
  out.
- Do not edit the files below after the first run. Their hashes are recorded so a
  change can be seen.
- 8 tasks is a small sample. A difference of one task is not evidence that one ranking
  is better than another.

## Limitations

- **The same author wrote the ranking and this set,** right after a change aimed at
  one kind of miss (rules that share only the task's file crowding out rules that
  match it). The targets were placed to be realistic, as listed above, and the labels
  fixed before any run, but this is still not an independent test. A set written by
  someone else would be stronger.
- The `relevant` labels are judgement calls, so the false-positive count depends on
  them.
- The generated rules are simpler and more uniform than a real team's rules.

## Frozen files (SHA-256)

- `rules.json`: `1caf88d5543514957c5f6e0c5136d82d736c7fd0f13a58c32c3e01c4f3e45b73`
- `tasks.json`: `62ea869e435a35f0b419b41699591647a9b2d063d0b883b392e458651eed9cf7`
- `scale.py`: `80cdf2203b2d2bba355e506e29259f24483f2b190b8f3d6549a601677fce08bc`
- `fixture/` (every file, sorted, hashed together): `97243c3bf19b30ae77e0b03b5bc853ec813adc4a76f7fbf1d75a7451fe81b72d`

Check with `shasum -a 256 rules.json tasks.json scale.py` and
`find fixture -type f | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256`.
