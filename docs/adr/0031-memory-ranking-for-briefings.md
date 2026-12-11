# ADR 0031: Rank memories for briefings by text and by anchors

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

Briefings took the top 8 memories by text match and added memories anchored to the
task's code only if slots were left (TECHNICAL_DEBT R1). With 20 rules this worked:
in `memory_bench.py recall` the rule each task needs reached the hook's first
briefing in 8/8 tasks. With 300 rules (the scale variant: 35 generated modules,
280 generated rules that resemble real ones) it reached it in 4/8. Reading the
failing briefings showed four causes:

1. Generic working words in the prompt ("You are working in this repository.
   Complete this task by editing the code") matched rules at random. They also used
   up the 16-term query cap, so words that mattered ("schema") were dropped. At 20
   rules the migrations rule reached its briefing only because "editing" matched
   "Never edit a committed migration".
2. The search's "matched k of n words" factor buried rules that match one
   distinctive word: "Timestamps come from shopcore.clock.now()" for a task that adds
   a timestamp.
3. Rules anchored to the task's code only filled leftover slots, and rules on
   modules that code imports were never considered.
4. Weak matches filled every free slot.

## Decision

`SearchService._briefing_memories` replaces the memory part of `context()`. Code and
file results, and every other part of the briefing, are unchanged.

- **Text.** Memories are matched with `memory_query(task)`: the task without file
  paths and without generic working words (`_TASK_WORDS` in `domain/search.py`:
  add, edit, change, fix, code, file, repository, ...). Code search still uses the
  whole task. The coverage factor is undone for memories, because BM25's IDF already
  weighs a single rare word. The text score is relative to the best memory match
  (0..1).
- **Look-alike rules.** Rules anchored away from the task's code that match the same
  words share their text score. When twenty modules each have "X quantities are
  whole numbers between 0 and N", text alone cannot tell which one applies.
- **Anchors.** A file's weight (0..1) is its score relative to the best hit, from the
  briefing's code and file hits and from symbol and file searches with the cleaned
  query (8 each). Files named in the task (`shopcore/orders.py`, or `api.py` when
  only one file has that name) weigh 1. Modules that the top 5 files import directly
  (resolved links only, no tests) weigh 0.4 × the importer's weight. A memory's anchor
  score is the best weight among the files it is anchored to.
- **Score** = text + 0.8 × anchor. Memories under 0.3 are left out instead of
  filling slots. Ties go to the better text match, then by title, so briefings do
  not depend on random memory ids.
- **At most 3 memories anchored to any one file**, so one module's rules cannot
  crowd out the rest.
- The reason shown is "matched the task" when text contributes more than the
  anchor, otherwise "anchored to X" or "anchored to X, which Y uses".

The hook's first briefing now budgets its 2,500 characters. Code pointers are always
kept, and a rule whose full line would leave too little room for the rules after it is
given by title only. Before, the clip cut the last rules and every code pointer
whenever 8 rules had long bodies.

The weights (0.8, 0.4, 0.3, 3 per file) were chosen while measuring against the 8
benchmark tasks below. They are not validated on held-out tasks.

## Results

`memory_bench.py recall` (deterministic, no agent; the hook's real code path):

| Rules | Before | After |
|---|---|---|
| 20 (base) | 8/8 (migrations only through "editing") | 8/8 |
| 300 (scale) | 4/8 | 6/8 |

At 300 rules, clock and migrations now reach the briefing. Still missing:

- **coupons → ids.** The task creates a new module. The code hits for "create a
  coupon ... stores it in the db" are thirty identical `create_x()` functions in the
  generated modules. The first of these alphabetically (addresses.py) takes three
  slots with its own rules, and the ids rule ranks 10th.
- **limits → errors.** The errors rule shares no words with the task and is reached
  only through `orders.py`'s imports. It ties with three other rules on imported
  modules (ids, log ×2) and ranks 9th.

Tried and rejected:

- **Discounting every text match anchored away from the task's code** also removed
  the clock rule: no code search finds clock.py for its task.
- **Splitting a file's weight among files tied on score** lost the migrations rule
  (5/8).
- **Following dependencies from the matched function instead of its file** changed
  nothing, and the ids rule ranked lower.

Briefing latency, with the extra memory, symbol and file searches and up to five
dependency queries (`search.context`, 6 tasks × 3, warm):

| Repository | Before | After |
|---|---|---|
| This repository | 6.6 ms median | 14.0 ms median |
| Plane (4,625 files) | 47 ms median, 56 ms max | 81 ms median, 252 ms max |

## Agents on the 300-rule project

Measured 2026-12-05 with `memory_bench.py run --variant scale --conditions
none,claude_md,hook --reps 2`: 8 tasks × 2 repetitions, Claude Code (Sonnet), the
same fixture and checks as ADR 0027. `claude_md` puts all 300 rules in CLAUDE.md.
No run errored; every run's tests passed. Raw rows and transcripts:
`mb-scale/results.jsonl` and `mb-scale/transcripts/` in the benchmark work
directory.

| condition | target rule broken | any rule broken (runs) | median cost | median input tokens |
|---|---|---|---|---|
| none | 7/16 | 8/16 | $0.036 | 31.2k |
| claude_md (300 rules) | 0/16 | 0/16 | $0.102 | 93.0k |
| **hook** | **0/16** | 1/16 | **$0.038** | **33.1k** |

- **Repetitions agree:** target breaks per repetition were none 4 and 3,
  claude_md 0 and 0, hook 0 and 0. Median hook cost was $0.0385 and $0.0375.
- **Briefing contents:** the hook's first briefing reached the agent in 16 of 16
  runs (median 1,497 characters, max 1,822). It contained the target rule in 12
  of 16, matching the offline recall of 6/8.
- **Missing rules mostly did not matter:** ids and errors were absent from their
  tasks' briefings, yet those targets were kept in all 4 runs, because the
  fixture's code shows the convention (orders.py uses `new_id` and raises
  `InvalidOrder`).
- **The one break:** a hook run on coupons broke the errors rule (not the task's
  target, and not in its briefing). `none` broke it on the same task once.
- **Measured:** on this fixture, the hook kept the target rules as often as a
  300-rule CLAUDE.md, with about 64% lower median input tokens and cost, against
  one non-target break in 16 runs (CLAUDE.md: none).
- **Not shown:** that this holds on real repositories or rule sets, or with
  other models. 16 runs per condition cannot separate 0/16 from 1/16; the
  claim is "no difference seen", not "equal".
- **Against M1 exit criterion 2** ("breaks no more rules than a 300-rule CLAUDE.md,
  at lower input tokens"): target rules, met. All rules, 1 against 0, which is
  within noise at this sample size but not strictly met.

## Consequences

- M1's first exit criterion (≥7/8 at 300 rules) is **not met**: 6/8. The two
  remaining cases need either a signal for "modules like the one being created"
  (what similar modules import) or more briefing slots. Both need held-out tasks
  first, so that the weights are not fitted to these eight.
- Agents on the 300-rule project (above) kept every target rule with 6/8 recall,
  because the two missing rules were visible in the code. A rule set whose rules
  are not visible in the code would depend on recall directly. The held-out
  evaluation should include such rules.
- Code-search ranking is unchanged (`search()` and the code and file parts of
  `context()`); 332 tests pass.
