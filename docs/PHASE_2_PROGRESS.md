# Phase 2 progress

States: **not started · in progress · blocked · completed** (code/doc done, tests
pass) **· verified** (checked against the acceptance criterion in
`PHASE_2_EXECUTION_PLAN.md`).

Last updated 2026-12-16.

| Item | State | Note |
|---|---|---|
| Stage 1 audit and six planning docs | completed | `7c21e7c` |
| README installer version (b20 → b22) | verified | doc fix |
| ADR 0094 small-project briefing | completed | 3 regression tests pass; live check P5 pending |
| P1 QA2-5 MCP argument validation | verified | `e4be1fc`; regression test fails without the fix, full suite 568 pass |
| P2 b22 on PyPI + server.json | blocked | owner 2FA |
| P3 tester quickstart + limitations | completed | `docs/beta/TESTER_QUICKSTART.md`; fresh-machine walkthrough not yet done |
| P4 recruitment | not started | 0 tester reports; feedback repo has 1 closed self-test |
| P5 live QA task | blocked | Claude usage until 2026-12-18 |
| P6 covering tests in briefing | completed | ADR 0101; offline tests pass (570); live measurement waits for usage (E6) |
| P7 pointer experiment (QA2-2) | in progress | path-word boost and confidence cutoff both missed held-out bars (LAYERS_PLAN.md, GATE_PLAN.md); ranking unchanged |
| P8 session token eval | blocked | after P6/P7; live |
| P9 b23 release | not started | |
| ADR 0098 review-comment learning | completed | built before Phase 2; opt-in, unmeasured |
| Doc-only fix commits no longer suggested (audit risk 5) | verified | failing-first test; on this repo 9 → 4 observed suggestions |
| Testers page: limitations and week outline | completed | `site/testers.html`; checked in local preview; not deployed |
| Empty change impact says nothing was analysed (trust risk 1) | verified | MCP test; full suite 572 pass |
| Browser UI MCP note matches suggest-by-default (ADR 0059) | completed | text only; script parses |
| Intermittent hang in test_changes (git cat-file) under parallel suite runs | completed | blob reads now give up after 20 s and raise GitError instead of hanging (stuck-reader test); root cause of git stalling not found |
| Browser UI shows a suggestion's evidence (ADR 0062) | completed | API returns evidence (checked on a scratch repo); card shows links for URLs |
| Audit §9 doc mismatches (scorecard date line, capture step) | verified | doc only; no score changed |
| b23 release notes drafted | completed | `docs/RELEASE_NOTES_0.1.0b23.md`; release itself needs the owner (P9) |
| Self-learning: ask only after a struggle (ADR 0103) | completed | opt-in `BITROOT_CAPTURE=ask-struggle`; tests pass; live plan CAPTURE5 pre-registered with 12 tasks and validated fixtures (`scripts/real_eval/capture5/`); runs from 2026-12-18 |
| Self-learning: passive capture from final replies | rejected | 5 candidate sentences in 244 recorded runs, at most 2 lessons (ADR 0103 context) |
