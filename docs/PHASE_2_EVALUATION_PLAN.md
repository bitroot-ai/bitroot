# Phase 2 evaluation plan

Reproducible evaluations for Phase 2. Baselines follow `docs/CLAIMS.md`: since
2026-12-12 the comparison arm is **Claude Code path-scoped rules**, alongside no rules
and a CLAUDE.md rules file. Existing frozen evaluations keep their tasks, commits and
agent versions unless the owner approves a change, which is then written here.

Common rules for every experiment:
- Pre-register bars in the plan file before the first run; pilots are labelled pilots.
- Report n, medians, paired ratios and a bootstrap 95% interval; n < 30 pairs is
  "suggestive", never "shown".
- Token figures always split **first turn** and **whole session** (input, cached,
  output, cost).
- Raw rows in `docs/benchmarks/<name>.jsonl`, listed in its README; negative results
  recorded the same way.
- Held-out tasks are never used for tuning.

## E1. Rule adherence

- **Hypothesis:** BitRoot's briefing keeps rule violations at or below path-scoped rules.
- **Baseline:** none / CLAUDE.md / path-scoped rules / BitRoot.
- **Conditions:** the 16 real-tools tasks (frozen), plus the QA FastAPI tasks
  (archive item; archive button) as new held-out tasks.
- **Sample:** 16 tasks × 4 arms × 3 repeats = 192 runs.
- **Metric:** checked rules broken / checked rules applying (`diagnose.py`).
- **Failure:** BitRoot's rate exceeds path-scoped rules by more than 2 points (upper bound).
- **Report:** table per arm with interval; per-task rows.

## E2. Persistent memory (learning)

- **Hypothesis:** a rule stated once is kept in later sessions.
- **Baseline:** no memory (fresh session).
- **Conditions:** ADR 0076's protocol, with **new** rule pairs written by someone other
  than the extractor's author (fixes the scorecard's caveat), plus one review-comment
  source case (ADR 0098) as a pilot.
- **Sample:** ≥ 8 rule pairs × 3 = 24 carry/cold pairs.
- **Metric:** next-session violation rate; capture rate (rule saved as a suggestion).
- **Failure:** carry beats cold in fewer than 6 of 8 pairs.

## E3. Retrieval relevance (memories)

- **Hypothesis:** the rules a task needs are in the first briefing.
- **Baseline:** current ranker (b22).
- **Conditions:** offline; tasks with a labelled "needed" rule set (oracle), trees with
  many ADRs and trees with ≤ 8 rules (ADR 0094 path).
- **Sample:** ≥ 40 labelled tasks across ≥ 4 repos.
- **Metrics:** rule recall@briefing, rule precision, characters used.
- **Failure:** oracle rule briefed in < 90% (scorecard step 4 bar).

## E4. Code pointer accuracy

- **Hypothesis:** a change to pointer ranking raises precision on held-out commits.
- **Baseline:** b22 ranker; 27% of briefed files changed by the commit, 68% of briefings
  name ≥ 1 (ADR 0089).
- **Conditions:** 120 held-out commits across repos (existing set) + a new 60-commit set
  from repos not used before, including a full-stack repo (QA2-2 class).
- **Metrics:** pointer precision (briefed ∩ changed / briefed), recall (changed ∩ briefed
  / changed), hit@1, split by layer (frontend/backend/config).
- **Failure:** precision not above baseline on the new set, or recall falls.
- **Live follow-up:** fraction of named files agents read or edit (today 16% / 12%).
  **Useful** context = named files the agent then read *and* edited, or that appear in
  the final diff; mentions alone don't count.

## E5. Briefing precision

- **Hypothesis:** most of the briefing is used.
- **Metric:** share of briefed rules that apply to the task (rule precision) and share of
  pointers useful (E4 live); characters per useful item.
- **Sample:** from E1 runs (no extra runs).
- **Failure:** < 50% of briefed items useful — then shorten the briefing before tuning.

## E6. Complete-session token consumption

- **Hypothesis:** BitRoot's whole-session input is at or below no rules on paired tasks,
  with rules still kept.
- **Baseline:** none, path-scoped rules, CLAUDE.md.
- **Conditions:** 4-prompt sessions (ADR 0084 harness) on 6 tasks × 3 repeats per arm.
- **Metrics:** first-turn input; whole-session input, cached, output, cost; turns; tool
  calls; exploration calls before first edit; tests failing at the end.
- **Failure:** session ratio vs none > 1.0 with the interval above 1. Today's value is
  1.03×; state it plainly if unchanged.

## E7. Agent integration reliability

- **Hypothesis:** each supported agent receives the briefing and can call the tools.
- **Conditions:** scripted smoke per agent (hook event → briefing text present; MCP
  `tools/list` and one call), on macOS and Linux (WSL for Windows), in a scratch HOME.
- **Sample:** 7 agents × 3 runs per release.
- **Metric:** pass/fail per step; time to first briefing.
- **Failure:** any agent fails a step it is advertised for → remove the claim or fix.

## External testers (Phase 2 bar)

Defined in `EXTERNAL_VALIDATION_PROGRAM.md`; these are field observations, reported as
counts and quotes, not as effect sizes.

## Schedule constraints

Claude Code live runs from 2026-12-18; Codex from 2027-01-04. Offline (E3, E4 offline,
E7 hook/MCP parts) can run now.
