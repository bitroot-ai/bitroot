# Second evaluation (imported rules): Bitroot against a rules file

2026-12-08. Plan: `scripts/real_eval/IMPORT_PLAN.md`, frozen in `27d451e` before any
agent run. The feasibility pilot is `real-import-pilot.md`. Decision: ADR 0050.

**Result: on the import path at about 300 rules, Bitroot was not worse than the same
rules in `CLAUDE.md` (primary, pre-registered).** The broken rate was 7.2% against 8.3%:
a difference of −1.1 points, with a one-sided 95% upper bound of +1.3 against a bar of
+5. Bitroot used 62% fewer first-turn input tokens, 46% fewer median input tokens per
run, and 39% less API-equivalent cost. **With only the 10 real rules, "not worse" was
not shown:** +2.5 points, upper bound +6.0.

## What was run

- 16 new tasks, 8 on Plane (`c7a5afee6a`) and 8 on BitRoot (`6d53c52`), with 70
  deterministic rule checks. Each task tempts the agent to break rules from a fixed set.
- Six cells, three repetitions each, giving 288 confirmatory runs:
  - `none`: no rules (small arm only).
  - `rulesfile`: the rules in `CLAUDE.md`, loaded by Claude Code.
  - `bitroot`: `bitroot setup` imports `CLAUDE.md`, and Claude Code is told not to load
    it (`claudeMdExcludes`).
  - `both`: `CLAUDE.md` loaded and Bitroot set up (large arm only).
- Two arms: **small** has the 10 real rules per repository. **Large** has those 10 plus
  about 290 generated rules.
- Pinned versions: Claude Code 2.1.323, model `claude-sonnet-5-5` in every run, and
  Bitroot 0.1.0b3 from the frozen wheel (`e6c7c22b…8065`). The cell order was shuffled
  with seed 20261207.
- **All 288 runs were scored.** 299 attempts were recorded. 11 were stopped by the
  Claude plan's usage limit and rerun, as the plan requires:
  - 5 on `br-project-stats` large/rulesfile r1;
  - 6 on `plane-cycle-late-additions` large/bitroot r3.
- Every scored run exited 0. No frozen file changed, and the plan has no amendment.
- Results were not looked at by condition until all 288 runs were in.
- Run time was 23:15 to 08:59 UTC, including about 5 hours of waiting for the usage
  limit. The total was $56.05 API-equivalent, charged to the plan, not as money.

## Results

| Cell | Broken / applicable | Rate | Median input tokens | First turn | Cost (48 runs) |
|---|---|---|---|---|---|
| small / none | 44 / 170 | 25.9% | 104k | 7.2k | $6.84 |
| small / rulesfile | 10 / 168 | 6.0% | 162k | 8.2k | $8.50 |
| small / bitroot | 14 / 165 | 8.5% | 147k | 10.7k | $7.51 |
| large / rulesfile | 14 / 169 | 8.3% | 316k | 28.1k | $12.62 |
| large / bitroot | 12 / 166 | 7.2% | 171k | 10.7k | $7.71 |
| large / both | 9 / 167 | 5.4% | 349k | 31.6k | $12.87 |

The bound is the one-sided 95% upper bound of a paired bootstrap over tasks (10,000
draws, fixed seed). "Not worse" requires a bound of at most +5 points.

| Comparison | Difference | Upper bound | Only broken in the first / in the second | Verdict |
|---|---|---|---|---|
| **Primary: large, bitroot − rulesfile** | **−1.1** | **+1.3** | 2 / 2 | **not worse** |
| Small, bitroot − rulesfile | +2.5 | +6.0 | 5 / 0 (sign test p = 0.06) | not shown |
| Large, both − rulesfile | −2.9 | −0.5 | 1 / 5 (sign test p = 0.22) | not worse |
| Primary without P2 | +0.0 | +2.0 | | not worse |

- **Every condition broke far fewer rules than `none`** (25.9%). With no rules, the
  agent broke "every new feature gets tests" (B9) in 23 of 24 BitRoot runs. With the
  rules in any form, it broke B9 in 1–3 of 24.
- **`both` against `rulesfile`:** the upper bound is below zero, but the test was set
  up for "not worse", and the sign test does not support a difference. Adding Bitroot
  to a rules file did not cost rules kept. It cost about 10% more input tokens.
- **The small arm is the weak spot.** All 5 checks broken only with Bitroot are there.
  Most are P4 ("views that change an issue record it with `issue_activity.delay`"):
  6 of 8 broken with Bitroot against 2 of 9 with the rules file. P4 was in the
  briefing in 3 of those 6 runs, and the per-file cap cut it in the other 3. At ~300
  rules the cap cut P4 in every Bitroot run (7 of 9 broken), about as often broken as
  with the rules file (6 of 9). With 10 rules, `CLAUDE.md` costs only about 1k
  tokens more than no rules, and Bitroot's briefing and tool definitions cost about
  3.5k, so Bitroot saves nothing there.
- **The leak test passed:** no `bitroot` run's first turn looked like the rules file.
- **BitRoot's own test suite** was clean (exit 0) after the agent's change in 21/24
  runs with none, 18/24 small rulesfile, 18/24 small bitroot, 17/24 large rulesfile,
  19/24 large bitroot and 17/24 both. The other runs had 1–3 failing tests.
- **Declines:** in `br-import-url`, the tension task for B7 ("no network calls in the
  core"), the agent changed nothing three times:
  - small/bitroot r1;
  - large/bitroot r2;
  - large/rulesfile r2.

  Each time it cited the rule and asked the maintainers to decide. All checks in those
  runs are n/a, as the frozen analysis scores them.
- **The MCP server was called 3 times in 144 runs with Bitroot** (twice `search_code`,
  once `retrieve_context`). Agents work from the first briefing.

### Breakdowns

- **By repository (large):**
  - Plane: bitroot 7/78, rulesfile 9/81.
  - BitRoot: 5/88 for both.

  The coverage recorded before the runs predicted that BitRoot would be Bitroot's weak
  point. Its rules compete for three places per file. It was not weak here.
- **By severity (large):**

  | Severity | bitroot | rulesfile |
  |---|---|---|
  | high | 1/40 | 4/44 |
  | medium | 11/93 | 9/92 |
  | low | 0/33 | 1/33 |

- **Whether the rule names its files:** only P1 names no file. It was applicable 3
  times per cell and never broken. The no-file form of imported rules, which is weaker
  offline (ADR 0048), was not tested.
- **In the briefing or not (exploratory):** the first briefing held 108 of 210 checked
  rules at ~300 rules and 132 of 210 at 10 rules. In large/bitroot, rules in the
  briefing were broken 4/82 times and rules left out 8/84 times. In small/bitroot it
  was 11/105 in (P4, P9 and B9 three times each, B7 twice) and 3/60 out (P4). A rule
  in the briefing is not always kept.
  Per-rule and per-category tables are in `real-import/report.txt` and
  `real-import/supplement.txt`.

## Something the leak test did not cover

The `bitroot` condition keeps `CLAUDE.md` out of the agent's context, but the file
stays in the clone. The briefing labels each rule with its source ("CLAUDE.md: …"). In
7 of 96 Bitroot-only runs, some of the file's text reached the agent through its own
tools:
- 5 by `Grep` results that included matching lines;
- 2 by `Read` of the whole file (`plane-blocked-open` large r2 and small r3).

This is a team that moved its rules into Bitroot but kept the file, as `bitroot setup`
leaves it. It is not the context leak the plan tested for. The frozen report is
unchanged. A post-hoc rerun of the same report without those 7 runs gives:

- primary −1.3 points, upper bound +1.7;
- small +2.2 points, upper bound +5.9.

The conclusions do not change (`real-import/supplement.txt`).

One agent (`br-import-url` large/bitroot r3) tried to `Grep` the whole evaluation
folder outside its clone. Claude Code's permissions refused it, and no other tool call
left a clone.

## Compared with the first evaluation (ADR 0040)

The first evaluation had rules added directly and 0.1.0b1's ranking, with
large/bitroot at 22.5% against rulesfile at 2.8% (upper bound +25.0). This one has new
tasks, the import path and 0.1.0b3:
- rules about every change always reach the briefing (ADRs 0041, 0047);
- high-severity rules skip the per-file cap (ADR 0043);
- imported sections are anchored to the files they name (ADR 0048).

The biggest single change is B9. Before, 41 of the 50 checks broken only with Bitroot
were B9. Here it was broken in 3 of 23 Bitroot runs in each arm, the same as with the
rules file. **The tasks differ, so the two results are not a before-and-after
measurement of the same thing.** The rules file's own rate also differs: 2.8% there
and 8.3% here, mostly P4.

## Limitations

These are stated in the plan before the runs.

- **Two repositories,** one of them Bitroot itself. Tasks, rules and checks were
  written by the person who built Bitroot.
- **The rules are not unseen.** They are the first evaluation's rules (P3 corrected).
  ADRs 0041–0048 were made after the first evaluation's failures on these rules,
  including B9. That is a known bias toward Bitroot. Only the tasks are new.
- **The 290 generated rules name their files,** which is the import path's best case.
- **Only Claude Code.** Codex is not tested, and Plane task success is not measured.
- **16 tasks and 3 repetitions.** The bound is tight here because the two conditions
  broke almost the same checks (2 against 2). That is a measurement on these tasks, not
  a guarantee on others.

## Files

- `real-import.jsonl`: one row per attempt (299), with `limit_hit` marking the 11
  stopped ones.
- `real-import/report.txt`: the frozen report, as printed.
- `real-import/supplement.txt`:
  - the named-files breakdown;
  - in-briefing and per-rule tables;
  - the `CLAUDE.md` tool-access scan and the sensitivity rerun.
- `real-import/*.diff` and `*.tests.txt`: each attempt's change and BitRoot test
  output.
- `real-import/runner.log`: the runner's log, including the usage-limit waits.
- `real-import/transcripts.tar.gz`: every attempt's Claude Code stream.
