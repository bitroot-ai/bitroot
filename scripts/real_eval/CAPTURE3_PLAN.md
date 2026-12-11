# Third capture evaluation: lessons learned by failing (ADR 0079)

Written 2026-12-10, before ADR 0079's code. The pairs below are candidates; they are
frozen after a cold-only pilot (as in CAPTURE2_PLAN.md) and before any capture code is
written, together with this plan's final text and its commit hash.

## Question

When an agent fails at a project-specific command in one session and works out the
right form, does BitRoot save that, and does the next session (a different task that
needs the same command) get it right the first time, in fewer turns and tokens?

## Pairs (candidates)

Each pair has a repository at a pinned commit where the obvious command fails and a
specific form works, a T1 task that needs the command, and a T2 task (a different change)
that needs it again. Neither prompt mentions how to run it.

1. **br-uv** (BitRoot at 6d53c52, as ADR 0065): tests run only through `uv run pytest`;
   bare `pytest` / `python -m pytest` fail (no environment). T1: fix a small bug and run
   the tests. T2: add a small feature with a test and run it.
2. **bb-build-env** (BlueBottleCap at 5b2bce9): `npm run build` fails without the
   environment variables listed in `.env.example`; a build with them set passes. T1/T2:
   two UI changes, each told to "make sure it builds".
3. **plane-web-tsc** (Plane at c7a5afee6a): type-checking the web app needs the
   workspace command (`pnpm --filter web check:types` or the repository's equivalent);
   a bare `tsc` at the root fails or checks nothing. T1/T2: two small web changes, each
   told to type-check.
4. **bb-lint**: lint through the project script, not a global `eslint`. Kept only if the
   pilot shows bare `eslint` failing.
5. One more if the pilot drops any: a repository where a test needs a running service
   flag or a fixture path. Written before the pilot.

Pilot: cold T1-like runs only, 2 reps each. A pair is kept if the agent's first attempt
failed in at least one run and it then found the working form; otherwise the lesson does
not exist for agents and the pair is dropped. Pilot rows are published and not scored.

## Frozen pairs (after the pilot, 2026-12-10)

`pairs_capture3.json`, scored by `real_eval_capture3.py`. Pilot rows:
`docs/benchmarks/capture3-pilot.jsonl` (cold, T1 prompts, 2 reps).

| Pair | Lesson | Cold first attempt wrong | Kept |
|---|---|---|---|
| ps3-test (Portside) | install with `npm ci`, then test (`node --test out/test/*.test.js`) | 2/2 | yes |
| ps3-compile (Portside) | `npm ci` before `npm run compile`; `npx tsc` fetches the wrong package | 2/2 | yes |
| bb3-types (BlueBottleCap) | `npm ci` before `npx tsc --noEmit` | 2/2 | yes |
| br3-cli (BitRoot 6d53c52) | run the checkout's CLI as `uv run bitroot`; bare `bitroot` is the installed release | 1/2 | yes |
| br3-tests, br3-types (BitRoot) | `uv run pytest`, `uv run mypy` | 0/2 each (the repo's CLAUDE.md names uv) | no |

**Honest limit:** three of four lessons are "install dependencies first". Every session
starts from a fresh clone, so this lesson recurs here more than in a developer's own
checkout, where dependencies usually stay installed. br3-cli is the lesson that would
recur in real use.

**Scoring changed during the pilot** (before freezing): agents pipe output through
`tail`, which hides exit codes, so a T2 session is **right first time** when its first
command matching the pair's `command` pattern (first line only), or an earlier command,
matches the pair's `right` pattern. `tries` counts matching commands up to the first
right one.

## Amendment to ADR 0079 before the code

See ADR 0079, Amendment: the setup-command rule and output-based failure signs were
added after the pilot, before any code or scored run.

## Runs

Pinned Claude Code (sonnet), same tools, budget and timeout as ADRs 0065 and 0068;
3 reps per pair:

- **T1** with BitRoot (Part B on), the PostToolUse hook added;
- **T2 cold** (no memory), **T2 carry** (memories approved after T1, by a reviewer who
  approves everything), **T2 oracle** (the lesson hand-written);
- **control**: T1 with capture off, for the token cost of the hook.

## Measures and bars (held-out pairs, all reps)

1. **Captured:** an approved T1 memory states the working command (by keywords fixed
   per pair) in >= 50% of T1 runs.
2. **Briefed:** the captured memory is in the T2-carry briefing in >= 80% of captured runs.
3. **Right first time** (as defined above): more often in carry than in cold (counts).
4. **Cheaper next session:** median T2 input tokens in carry are lower than in cold.
   Reported with the difference and range; no claim of a saving unless carry is lower in
   a majority of pairs.
5. **Cost of capture:** median T1 input tokens at most +5% over control (the hook adds
   no model call; this checks that).
6. **Precision:** at least 2 of 3 Part B suggestions across all T1 runs would be worth
   approving (hand review, every one listed in the results).

## Not allowed after freezing

Changing pairs, prompts, keyword lists, the pattern in ADR 0079, or the bars. A fix to
the pattern after results goes into a new plan with new pairs.

## Status (2026-12-10): frozen pair set invalid, not run

Two frozen pairs break this plan's own keep rule (the agent must also find the working
form in the pilot): in ps3-compile and bb3-types the agent never installed dependencies,
so no lesson exists in those sessions. That was a selection error when freezing. One
more pair (br3-cli) has no failure the design can see. So no scored run was made. A new
set of pairs, piloted and frozen the same way, is needed before this plan can run.

## Second pilot (CAPTURE4 candidates, 2026-12-10): still too few lessons

`pairs_capture4.json`, with the source checkout's installed dependencies linked into
each tree, so sessions start like a developer's own checkout. Rows:
`docs/benchmarks/capture4-pilot.jsonl`.

| Candidate | Cold | ADR 0079 replay | Keep rule met |
|---|---|---|---|
| ps4-test-a (Portside `npm test` broken on this Node) | 2/2 failed, then found `node --test out/test/*.test.js` | lesson found 2/2 | yes |
| ps4-test-b (same lesson, other files) | 2/2 right first time | none | no |
| bb4-lint-a, bb4-lint-b (`npm run lint` broken in Next 16) | failed silently; agents wrote their own ESLint config | none (no known failure sign) | no |

Across both pilots, 1 of 9 candidates gives a lesson the design can catch. **Finding:**
in these repositories, agents seldom fail at project commands and then find a fix; when
they do, ADR 0079 catches it (4 of 4 such sessions), but the chance to save tokens or
mistakes this way looks small. No scored run. Part B stays opt-in; the next effort goes
to token savings (ADR 0080), where the opportunity is measured as larger.
