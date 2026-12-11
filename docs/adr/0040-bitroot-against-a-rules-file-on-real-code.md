# ADR 0040: BitRoot against a rules file on real code: the claim is not supported

- **Status:** Accepted (measurement; no product change)
- **Date:** 2026-12-07

## Context

M1 exit criterion 2 is the claim the product rests on: when a team's rules exist, an
agent briefed by BitRoot breaks no more of them than an agent given the same rules in
CLAUDE.md, at lower input tokens. Until now it had only been shown on a synthetic
project (ADR 0031). The real-repository pilot (ADR 0037) compared BitRoot only with an
agent told nothing.

`scripts/real_eval/FULL_PLAN.md` pre-registered a confirmatory test on real code and
was frozen with file hashes before the first agent run (`0e6cc6b`, 2026-12-05):

- Plane and BitRoot, 16 new tasks, 58 deterministic rule checks.
- Five cells: no rules (10 rules only), rules file and BitRoot, at 10 and about 300
  rules. Three repetitions, Claude Code 2.1.323, model `claude-sonnet-5-5`.
- Primary: broken over applicable checks, BitRoot against the rules file at ~300
  rules. "Not worse" only if the one-sided 95% upper bound of the difference (paired
  bootstrap over tasks) is at most +5 percentage points.
- Recorded before the runs: BitRoot's first briefing held 30 of 58 checked rules at
  10 rules and 11 of 58 at ~300.

Three amendments, all made before any result was looked at: two runner fixes during
the pilot, and a second Claude account of the same owner for the last 18 runs after the
first reached its weekly limit.

## Results

All 240 planned runs scored (`docs/benchmarks/real-full.md`, raw rows
`real-full.jsonl`, outputs and transcripts in `real-full/`).

| Cell | Broken / applicable | Median input tokens |
|---|---|---|
| ~10 rules, none | 29 / 136 (21.3%) | 88.7k |
| ~10 rules, rules file | 5 / 142 (3.5%) | 127.8k |
| ~10 rules, BitRoot | 27 / 138 (19.6%) | 109.8k |
| ~300 rules, rules file | 4 / 144 (2.8%) | 232.0k |
| ~300 rules, BitRoot | 31 / 138 (22.5%) | 118.7k |

- **Primary:** +19.7 points, upper bound +25.0. **Not supported.** 27 checks broken
  only with BitRoot, 0 only with the rules file.
- **10 rules:** +16.0 points, upper bound +22.1. Not supported.
- **Why:** 41 of the 50 BitRoot-only breaks are B9 ("every feature gets tests"): the
  BitRoot runs added no test, and B9 reached the briefing in 3 of 48 runs. Four are B7
  (network calls in the core; cut by the per-file cap at ~300 rules). Two are P3 on
  Plane, which a reading of the code shows to be a check artefact (Plane's default
  manager already filters soft-deleted rows); they are still counted, as the frozen
  check says.
- The agent called BitRoot's MCP server 3 times in 96 runs, so rules missing from the
  first briefing were never recovered.
- BitRoot used 49% fewer median input tokens than the 300-rule CLAUDE.md and 38% less
  API-equivalent cost, at a much higher rate of broken rules.

## Decision

1. **Publish the result as measured**, on the website's benchmarks page and in the
   README, including the negative primary result. Remove or reword anything that says
   or implies BitRoot keeps an agent to a team's rules as well as a rules file does.
   The synthetic-project result (ADR 0031) stays, labelled as synthetic.
2. **Do not claim token or cost savings** from this evaluation. The savings exist only
   alongside more broken rules.
3. **M1 exit criterion 2 is not met.** M1 stays open.
4. **Next work on retrieval** (FULL_PLAN stage 5), in this order of measured impact:
   rules that apply to every change (such as "every feature gets tests") must reach
   the briefing without depending on a file or text match; the per-file cap and
   truncation must not drop high-severity rules; and the agent's failure to ask for
   more means the first briefing has to carry them. Each change is measured on a new
   held-out set, **never on these 16 tasks**, and a re-run of this comparison would be
   a new pre-registered evaluation with new tasks.
5. Fix the P3 check's false positive for Plane's soft-deleting default manager before
   any future use of these checks, and record it there. This evaluation keeps the
   frozen check.

## Consequences

- The product's main claim has no support on real code. The roadmap's P1 work
  (reliability, merges) is unaffected, but outreach and the beta must describe BitRoot
  by what holds (indexing, change impact, cross-agent memory, a smaller briefing), not
  by rule adherence.
- The problem interviews (`docs/beta/interviews/`) become more important: they test
  whether the problem is worth solving at all, independently of this result.
- Codex has not been run on this evaluation.
