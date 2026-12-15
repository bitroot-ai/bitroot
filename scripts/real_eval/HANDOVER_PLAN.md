# Session handover: does the next session pick up where the last one stopped? (plan)

Fixed 2026-12-13, before the code (ADR 0093). Claim 0 in docs/CLAIMS.md.

## Tasks (to be written and frozen before any scored run)

Four **continuation chains**, each one feature in 3 steps given to 3 separate sessions,
so step 2 needs what step 1 found and step 3 needs both. Two on Plane, two on the BitRoot
repository, at the commits the session evaluation uses. A chain qualifies only if in the
pilot (below) a cold step-2 session reads at least 5 files that step 1 already read;
otherwise there is no lost context to recover. Each step has its rule checks (the
session evaluation's) and, on BitRoot, the test suite.

## Arms (each session fresh, alternating order, 3 reps; 4 chains × 3 steps × 3 arms × 3)

- **cold:** BitRoot's prompt hook as today, no handover.
- **notes (strongest free alternative):** the same, plus one line in the rules file:
  "At the end of each session, update HANDOFF.md with what you decided, what you tried
  that failed, and what is left open; read it first when you start."
- **handover:** the same as cold plus ADR 0093 (`BITROOT_HANDOVER=on`).

Same model, pinned Claude Code 2.1.323, same 300 rules.

## Measures (from the stream logs, per session)

- **Exploration:** Read, Grep, Glob and read-only Bash calls before the session's first
  edit.
- **Re-reads:** files read that an earlier session of the same chain already read.
- **Input tokens** and reported cost.
- **Broken prompts** (rule checks) and **failed test runs** at the end of each step.

## Pilot (before freezing)

One rep of each chain, cold and handover, to check the chains qualify and that a
handover is written and briefed in each. Chains that fail the qualification rule are
replaced, not tuned.

## Bars (steps 2 and 3, handover against cold, then against notes)

1. Median exploration calls before the first edit: handover **≤ 0.5× cold**, and
   **≤ notes**.
2. Median input tokens per step-2/3 session: handover **≤ 0.85× cold**.
3. Broken prompts and failed test runs: handover **not higher than cold**.
4. Cost of writing the handover: step-1 median cost **≤ +10%** over cold step 1.

All met: on by default in the next release, and claim 0 is "won on development data";
a confirmatory run on two other repositories follows before the site says so. Bar 1 met
against cold but not notes: report that a HANDOFF.md instruction does as well, and
decide with the owner whether to keep it. Otherwise report as measured and leave it off.

## What this cannot show

Chains are written by us; real work spreads over days and branches. Three reps. A notes
file and a handover can both mislead; the checks catch only rule breaks and failed tests.

## Outcome

(filled in after the run)
