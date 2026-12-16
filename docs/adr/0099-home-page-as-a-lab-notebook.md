# ADR 0099: Home page as a lab notebook

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

The owner found the site gimmicky and asked for a redesign that suits a developer tool.
The old home page had rotating hero examples, entrance animations and a token-saving
line in its description. The measured scorecard (`docs/SCORECARD.md`) shows token cost at
3/10: BitRoot costs more input tokens than no rules today. The proven claim is rule
following: 24% of rules broken with no help, 4–5% with BitRoot (ADR 0057).

## Decision

The home page becomes a plain, evidence-first page in a "lab notebook" style:

- one reading column, paper and ink colours, one teal accent, red only for losses, and a
  dark mode from the system setting;
- mono type for numbers, commands and section labels; no animation;
- sections in order: hero with the measured result, a real rule from the benchmark
  (B9, broken 22 of 24 times with no help and 3 of 23 with BitRoot), how it works, the
  full scorecard including the weak areas, the path-scoped rules comparison, trust,
  early testers (with the `testers:home` block `build_testers.py` fills), and install;
- the page carries its own styles, so other pages keep `site.css` until they are
  redone one at a time;
- no token-saving claim in the description or the Open Graph text.

ADR 0097's rotating examples and ADR 0095's hero window are retired on the home page.

## Consequences

- Every number on the page links to its rows; a new result means editing this page.
- The home page and the other pages now look different until they are restyled.
- The comparison table has no BitRoot row: path-scoped rules were not an arm in the
  core-tools evaluation. A new run is needed before adding one.
