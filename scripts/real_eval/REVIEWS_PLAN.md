# Do reviewers repeat a convention? Year-long probe (plan, 2026-12-12)

Fixed before fetching the data. Decides whether to build review-history learning
(docs/CLAIMS.md, claim 2). First probe (`docs/benchmarks/reviews/`): 1 of 130 later
comments repeated earlier ones by word overlap, over 2–12 weeks.

## Data

Pull-request review comments of **django/django** and **astral-sh/ruff** (both have
active human reviewers), 2025-12-12 to 2026-12-12, via the GitHub API, read-only. Kept
out of the repository (third-party text); only counts, ids and labels are published.

Kept: top-level comments (not replies) by people (not bots, not Copilot), whose text
has a normative cue ("should", "instead of", "prefer", "avoid", "always", "never",
"don't", "we use", "convention", …; the same pattern as the first probe).

Split by time: the first 9 months are **memory**, the last 3 months are **test**.
A sample of at most 120 test comments per repository, drawn with a fixed seed.

## Method

1. **Candidates.** For each test comment, the 8 memory comments most similar by TF-IDF
   cosine (code blocks removed), from other pull requests.
2. **Blind judge.** One `claude -p` call per test comment (Claude Code 2.1.323 pinned,
   Sonnet), given the test comment and its candidates in random order, with no repo
   name, author or dates. It answers in JSON:
   - `convention`: does the test comment state a reusable convention of this project
     (would apply to other changes), not only a point about this change?
   - `repeats`: the candidate numbers that state the same convention, or none.
3. **Check of the judge.** The owner or I read 20 random judgments; disagreements are
   reported, not corrected in the counts.

## Bar

Among test comments judged `convention`, the share with at least one repeat:

- **≥ 10% in both repositories → build** the review-history miner (meaning-based,
  suggestions a person approves, ADR to follow).
- Below 10% in either → do not build; learning effort goes to in-session corrections.

Also reported: how many test comments are conventions at all (if under 10 per
repository, the probe is too small to decide and says so).

## What this cannot show

Two open-source projects; company teams may repeat more or less. Candidate retrieval is
lexical, so a repeat in entirely different words can be missed (an undercount). The
judge is a model from the same family as the one that would mine the rules.

## Outcome (2026-12-13): bar met in both repositories, with a weak judge on ruff

Rows (ids and labels only): `docs/benchmarks/reviews/judged.jsonl`. 240 judged, $4.37.

| Repository | Judged | Conventions | Judged as repeated |
|---|---|---|---|
| django/django | 120 | 58 | 32 (55%) |
| astral-sh/ruff | 120 | 58 | 34 (59%) |

Check of the judge (20 repeat judgments read by me, Claude, so the same model family):
django 7 of 10 clear repeats (hard-coded primary keys in tests, coverage tests in a
separate first commit, needless comments, checks must respect the database alias); ruff
2 of 10 clear (use the `write_file` test helpers; snapshot fixes instead of `assert!`),
4 loose thematic matches, 4 wrong. Discounted by that check, roughly 38% (django) and
12–25% (ruff): above 10% in both, ruff only narrowly when judged strictly.

Decision as fixed: **build the review-history miner**, with a stricter matcher than this
judge (ruff shows it over-matches), and measure its rules on later pull requests.
The first probe's 1 of 130 was word overlap; meaning finds far more.
