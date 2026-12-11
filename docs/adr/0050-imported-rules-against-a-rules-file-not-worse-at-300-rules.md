# ADR 0050: Imported rules against a rules file on real code: not worse at ~300 rules

- **Status:** Accepted (measurement; no product change)
- **Date:** 2026-12-08

## Context

ADR 0040 found that BitRoot's briefing did not keep an agent to a team's rules as well
as the same rules in `CLAUDE.md` (+19.7 points at ~300 rules, upper bound +25.0). It
listed the work that followed:
- rules about every change reach the briefing (ADRs 0041, 0047);
- caps never drop high-severity rules (ADRs 0043, 0044);
- the import path, which is how teams' rules arrive (ADR 0048).

All three shipped in 0.1.0b3. ADR 0040 required the comparison to be repeated only as a
new pre-registered evaluation with new tasks.

`scripts/real_eval/IMPORT_PLAN.md` is that evaluation:
- **Tasks:** 16 new tasks on Plane and BitRoot, with 70 checks.
- **Rules:** the rules are imported by `bitroot setup` from `CLAUDE.md`. Claude Code is
  told not to load the file (`claudeMdExcludes`).
- **Cells:** six cells (none, rulesfile, bitroot, both), at 10 and ~300 rules, with
  three repetitions. That is 288 runs.
- **Versions:** Claude Code 2.1.323, `claude-sonnet-5-5`, and BitRoot 0.1.0b3 from a
  hashed wheel.
- **Primary test:** large-arm bitroot against rulesfile. "Not worse" requires a
  one-sided 95% upper bound of at most +5 points.
- **Before any run:** the plan was frozen with file hashes (`27d451e`) and piloted with
  24 runs (`fa0923a`).

## Results

All 288 runs were scored (`docs/benchmarks/real-import.md`, `real-import.jsonl`,
`real-import/`). 11 further attempts were stopped by the plan's usage limit and rerun.
There were no amendments.

| Cell | Broken / applicable | Median input tokens |
|---|---|---|
| 10 rules, none | 44 / 170 (25.9%) | 104k |
| 10 rules, rules file | 10 / 168 (6.0%) | 162k |
| 10 rules, BitRoot | 14 / 165 (8.5%) | 147k |
| ~300 rules, rules file | 14 / 169 (8.3%) | 316k |
| ~300 rules, BitRoot | 12 / 166 (7.2%) | 171k |
| ~300 rules, both | 9 / 167 (5.4%) | 349k |

- **Primary: −1.1 points, upper bound +1.3. Not worse.**
  - 2 checks were broken only with BitRoot and 2 only with the rules file.
  - BitRoot used 46% fewer median input tokens, 62% fewer first-turn tokens and 39%
    less API-equivalent cost.
- **10 rules: +2.5 points, upper bound +6.0. Not shown.** All 5 checks broken only
  with BitRoot are here, mostly P4 (activity recording). BitRoot also saves no tokens
  at this size.
- **Both against the rules file: −2.9, upper bound −0.5. Not worse.** It used about 10%
  more input tokens.
- **The leak test passed.**
  - In 7 of 96 BitRoot-only runs, the agent saw some of `CLAUDE.md`'s text through its
    own tools, because the file stays in the clone and the briefing names it.
  - That check is post hoc. Without those runs, the primary is −1.3 points with an
    upper bound of +1.7.
- **Where the change came from:** B9 ("every feature gets tests") was broken in 3 of 23
  BitRoot runs per arm, as with the rules file. In ADR 0040 it accounted for 41 of the
  50 checks broken only with BitRoot. The MCP server was still almost never called (3
  times in 144 runs).

## Decision

1. **Publish the result as measured** on the website's benchmarks page, the README
   and the status documents:
   - the primary result and the token savings at ~300 rules;
   - the failed 10-rule result;
   - the `CLAUDE.md` access found after the runs;
   - the limitations.

   ADR 0040's result stays published beside it.
2. **The claim BitRoot may make is narrow.** On two real repositories, with rules
   imported from `CLAUDE.md` that name their files, Claude Code at ~300 rules broke no
   more of them with BitRoot's briefing than with the rules file, at about half the
   input tokens. It may not be stated:
   - for small rule sets;
   - for rules that name no file;
   - for other agents;
   - as "better than" a rules file.
3. **M1 exit criterion 2 is met for Claude Code** on this evaluation. Codex is
   untested (criterion 3).
4. **P1.5 and Phase 1 of `docs/ROADMAP_VALIDATION.md` are complete.**
5. **Known weak points**, recorded for later work and not tuned on these tasks:
   - the per-file cap still cuts P4 in every large-arm run;
   - a rule in the briefing is not always followed (P4, P9);
   - with few rules, BitRoot adds tokens and saves nothing.

## Consequences

- The README's setup advice to name files in rules sections is now backed by an agent
  measurement, not only by offline recall (ADR 0048). The no-file form is still
  untested with agents.
- The rules were the first evaluation's rules, and ADRs 0041–0048 were made after
  seeing failures on them. That bias was stated before the runs. A third evaluation on
  rules not seen during development would remove it.
- The result is for 0.1.0b3. 0.1.0b4, released after the runs, adds the
  `bitroot setup` MCP fix and ADR 0049. Neither changes briefings.
