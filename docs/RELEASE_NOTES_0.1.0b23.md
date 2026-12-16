# 0.1.0b23 release notes (draft, not released)

Changes on `main` since 0.1.0b22 (`9fbf6c0`). Release with the checklist in
`docs/PHASE_2_EXECUTION_PLAN.md` §F: site and PyPI together, wheel only.

## Changed behaviour
- **Briefings name the tests that cover the pointed-at code** (ADR 0101): up to 3 test
  files under the code pointers. Not yet measured with agents.
- **MCP tools reject unknown arguments** with an error naming the valid ones (QA2-5).
  Correct calls are unaffected.
- **An empty change impact says so:** `analyze_change_impact` with no changed files adds a
  note that nothing was analysed, instead of an empty result that reads as "no dependents".
- **Observed suggestions skip doc-only fix commits** (plans, notes, articles).
- **A stuck git read gives up after 20 s** with an error instead of hanging a hook.

## New, opt-in
- `bitroot memory observe --reviews` suggests memories from reviewers' comments on merged
  pull requests (ADR 0098; needs the GitHub CLI). Every suggestion waits for approval.
  Unmeasured.

## Browser UI
- Suggestion cards show their evidence (commit, file, link).
- The MCP note matches the defaults: agents may suggest, a person approves.

## Known limitations (unchanged)
- Code pointers are often wrong (scorecard 4/10); two more ranking changes were tested
  on held-out commits on 2026-12-16 and missed their bars, so ranking is unchanged.
- Input tokens are higher than with no rules on single prompts (scorecard 3/10).
- Handover and edit-time reminders stay opt-in until measured.
