# Do reviewers repeat themselves? (opportunity probe, 2026-12-12)

Question before building review-history learning (docs/CLAIMS.md, claim 2): how often
does review feedback on a later pull request repeat feedback given on an earlier one?
That repeat is what a memory of past reviews could have prevented.

Data: the latest 500–1000 pull-request review comments of six public repositories via
the GitHub API (read-only), 2026-09 to 2026-12. Not stored here (third-party text).

| Repository | Comments | Human | Human top-level | Normative ("should", "instead of", "we prefer", …) |
|---|---|---|---|---|
| makeplane/plane | 1000 | 220 | — | 2 |
| django/django | 500 | 500 | 260 | 76 (29%) |
| astral-sh/ruff | 500 | 469 | 321 | 88 (27%) |
| sveltejs/kit | 500 | 298 | 213 | 40 (18%) |
| getsentry/sentry | 500 | 350 | 235 | 55 (23%) |
| posthog/posthog | 500 | 266 | 90 | 14 (15%) |

Plane's reviews are 72% bots (CodeRabbit 719 of 1000).

Repeats, time split in half, each later normative comment against the most similar
earlier one on another pull request (word overlap, Jaccard ≥ 0.25): django 0 of 38,
ruff 1 of 44, kit 0 of 20, sentry 0 of 28. **1 of 130.** Reading the closest pairs by
hand, a few repeat a theme in other words (django: "this comment adds nothing" twice),
which word overlap misses.

Finding: over a few weeks, review feedback seldom repeats in the same words; repeated
themes exist but need meaning, not word overlap, to find. Most normative comments are
about the change at hand, not a reusable convention. Window short (2–12 weeks), six
open-source repositories; company teams may differ.
