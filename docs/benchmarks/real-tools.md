# Core-tools evaluation (ADR 0057)

Pre-registered in `scripts/real_eval/TOOLS_PLAN.md` (commit 7622fad). Claude Code 2.1.323,
Bitroot 0.1.0b9 from the pinned wheel, 10-rule set, 16 tasks × 3 conditions × 3 reps.
144 runs scored; one run stopped by the usage limit was rerun and kept with `limit_hit`.
Full report: `real-tools-report.txt`.

## Result

| Condition | Runs | Broken / applicable | Median input | Median first turn | Median turns | Mean cost |
|---|---|---|---|---|---|---|
| none | 48 | 41 / 170 (24.1%) | 115k | 7.1k | 15 | $0.148 |
| full | 48 | 7 / 165 (4.2%) | 164k | 10.6k | 17 | $0.161 |
| core | 48 | 9 / 171 (5.3%) | 169k | 9.7k | 19.5 | $0.168 |

- **Primary (input tokens, core vs full): not supported.** Core was lower in 7 of 16
  tasks and higher in 9 (sign test p = 0.80); total median input +8.4%, cost +3.7%.
- **Secondary (first-turn tokens): supported.** Core was lower in all 16 tasks
  (p < 0.001), 8.8% less. The smaller tool list saves tokens on each turn as intended.
- **Why the total did not fall:** core runs took more turns (median 19.5 against 17).
  The per-turn saving is smaller than the variation in how long the agent works, so
  this design cannot show it in total tokens.
- **Guard (rules broken):** 9/171 with core against 7/165 with full. Not powered; not
  clearly worse.
- **Context:** both Bitroot conditions still use about 50–55k more median input tokens
  than no rules, while breaking far fewer rules (about 5% against 24%).

## Excluded and rerun

Two copies of the runner briefly shared the same working folders on 2026-12-09
(06:06–06:11 UTC), so a tree could be edited by two agents before scoring. The six
rows recorded in that window were moved to `real-tools-excluded.jsonl` and rerun with
one runner:

- plane-blocked-open core r3 (attempt 2), plane-blocked-open full r3
- plane-label-merge none r3, core r3, full r3
- plane-comment-pin core r3

All other rows were recorded with a single runner.
