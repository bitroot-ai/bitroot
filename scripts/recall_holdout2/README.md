# Second held-out recall set (pre-registered)

A fresh check of whether a Bitroot briefing contains the team rules a task needs. The
first held-out set (scripts/recall_holdout, ADR 0035) was looked at while the concern
matching of ADR 0036 was built, so it is now a development set. This set was written
after that change was committed (`7123af8`) and is frozen before its first run.

## What it contains

- `fixture/`: **newsdesk**, a small publishing system for a newsroom (articles,
  embargoes, photos, comments, push alerts, feeds). Its domain, code and vocabulary
  differ from both earlier fixtures (shopcore, clinicbook).
- `rules.json`: 38 hand-written team rules anchored to the files they cover. Eight are
  the rules the tasks test. The rest include near misses on the same topics, such as
  the weekly newsletter next to the push-alert cap, or image rendition widths next to
  image licences.
- `tasks.json`: 8 tasks written the way an editor or developer would ask, without the
  rule's words where that is natural. Each task lists:
  - `expected`: the rule the task would most likely break. This is the target.
  - `also`: other rules the task should also follow.
  - `relevant`: rules it is reasonable to show for this task, though not needed.
- `scale.py`: 256 generated rules for 32 generated newsroom modules, so the project has
  294 rules. They avoid the topics of the eight tested rules and use new wording,
  reusing neither earlier set's templates.

**Concerns outside the thesaurus.** Six of the eight targets are about concerns that
ADR 0036's concern list does not name: a CDN cache, embargoes, a rate limit on alerts,
image licences, cleaning reader-supplied text, and legal corrections. The other two
are closing a reader account (near its deletion and personal-data concerns) and a list
built from view counts. This was deliberate, so the set tests the ranking in general
and not only the thesaurus.

## Pre-registered method (fixed before the first run)

The runner is `scripts/recall_eval.py`, unchanged, offline and with no agent. See the
first set's README for the steps; they are the same here.

Measures, per task and in total:

- **Primary: target hit.** The `expected` rule appears in the briefing. Reported as
  X/8 on the **scale variant (294 rules)**. The M1 exit criterion is **at least 7/8**.
- Target hits on the small variant (38 rules).
- **All-applicable recall:** shown rules from `expected` + `also`, over all of them.
- **False positives:** shown rules that are in none of `expected`, `also` or
  `relevant`, per task and in total, with the number of rules shown.

Each variant is run once, at the commit that freezes this set. The raw output is kept
in `docs/benchmarks/recall-holdout2-{small,scale}.jsonl`, whatever it shows.

## Rules for using this set

- **Do not tune the ranking on this set.** A later ranking change is reported as a new
  run next to these results. Once this set has informed a change, it is no longer held
  out.
- Do not edit the files below after the first run. Their hashes are recorded so a
  change can be seen.
- 8 tasks is a small sample. A difference of one task is not evidence that one ranking
  is better than another.

## Limitations

- **The same author wrote the ranking, the concern thesaurus and this set**, and wrote
  this set knowing which kinds of task the ranking missed before. The tasks were
  written to be realistic and the labels fixed before any run, but this is still not an
  independent test. A set written by someone else would be stronger.
- The `relevant` labels are judgement calls, so the false-positive count depends on
  them.
- The generated rules are simpler and more uniform than a real team's rules.

## Frozen files (SHA-256)

- `rules.json`: `800d96bdcd07a983dbc7589f36cdec339f95320247d3fc8790190b027dda8aba`
- `tasks.json`: `9a47346494f05e86ad4ad0a1d725028a468a436accf7f45f6fb376378b7f5a87`
- `scale.py`: `fd65c0bc691bb3c40ce1b801effb4c6e3040b86dc30ff2ac6287d00b8933d8d0`
- `fixture/` (every file, sorted, hashed together): `03950e25ba98583cbe3255f503d0af1df394f41374c9c6769526386a6cca3123`

Check with `shasum -a 256 rules.json tasks.json scale.py` and
`find fixture -type f | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256`.
