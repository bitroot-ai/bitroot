# ADR 0045: Mark rules that may contradict each other, and ship 0.1.0b2

- **Status:** Accepted
- **Date:** 2026-12-07

## Context

Roadmap P1.3: two approved rules that contradict each other were both briefed as
"follow them" (found in M2 and in the cross-agent validation), so an agent followed one
at random. `bitroot memory overlaps` and the context package's warnings already flagged
overlapping memories, but the agent's briefing showed neither.

That overlap check is deliberately broad. It flags any two pieces of guidance on the
same file, plus near-identical titles. On a ~300-rule project that is many pairs per
briefing, nearly all of which agree.

## Decision

1. **`possible_contradictions`** (`domain/memory.py`) keeps the overlaps strong enough
   to show an agent. Both memories must be guidance (decision, constraint, convention
   or instruction), and either:
   - they are anchored to the same symbol; or
   - their titles are near-identical (the same 60% word overlap as before) and they
     are about the same file, or one has no file.

   Rules that merely share a file, and alike titles about different files, stay with
   `memory overlaps` only. Alike titles about different files are usually parallel
   rules ("X.py is reviewed on Thursdays", "Y.py is reviewed on Thursdays"); the
   development sets had three such false alarms before this condition.
2. **The briefing names them** after the rules, at most three pairs, inside the
   character budget:

       These rules may contradict each other; ask which one applies before following either:
       ! 'Discounts apply before tax' / 'Discounts apply after tax'

   Room is reserved for the notes first, so they cannot push out code pointers. The
   cap of three keeps many alike titles from crowding the rules out.
3. **Release 0.1.0b2**, built with `scripts/build_installer.py` as in ADR 0042. It
   includes ADR 0041 (rules about changes in general), ADR 0043 and ADR 0044
   (high-severity rules; `memory add --severity high`; emphasis in rules files) and
   this change.

`find_overlaps` and `memory overlaps` are unchanged, so the cross-agent quality
numbers (`docs/benchmarks/cross-agent-quality.json`) are unchanged by construction.
One labelled conflict is still not caught: two rules about different files with
different words ("Logout must revoke the token" / "Tokens are never revoked on
logout").

## Verification

- The cross-agent test of two agents recording opposite decisions on the same function
  now finds the marker in the briefing. After one decision is retracted, the marker is
  gone.
- Unit tests cover what counts and what does not: same symbol, alike titles on one
  file, alike titles on different files, and notes.
- All six recall sets at ~300 rules: unchanged results, and no contradiction notes,
  since none of them has a contradictory pair briefed together.
- 0.1.0b2 was installed in isolation (scratch uv tool folder and `BITROOT_HOME`) from
  a local copy of the site:
  - `bitroot --version` reports 0.1.0b2;
  - an imported section saying "NEVER commit .env files" is tagged `severity:high`;
  - a briefing shows `(high severity)` and the contradiction note;
  - the 20 cross-agent tests pass against the installed package.

After deploying on 2026-12-07, a fresh isolated install from
https://bitroot-delta.vercel.app reported `bitroot 0.1.0b2`. `setup --agent print` on a
new repository imported "NEVER commit .env files" tagged `severity:high` and ended with
the four closing lines. Not verified: a machine without uv; Linux.
