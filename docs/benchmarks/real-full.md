# Full evaluation: Bitroot against a rules file on real code (confirmatory)

2026-12-07. Plan: `scripts/real_eval/FULL_PLAN.md`, frozen in `0e6cc6b` before the
first agent run, with three amendments (two runner fixes during the pilot; a second
Claude account for the last 18 runs). Analysis plan: `ANALYSIS_PLAN.md`.

**Result: the pre-registered claim is not supported.** With about 300 rules, Claude
Code briefed by Bitroot broke 22.5% of the checked rules, against 2.8% with the same
rules in CLAUDE.md. The one-sided 95% upper bound of the difference is +25.0
percentage points; the claim needed at most +5. At 10 rules the result is the same
(+16.0 points, upper bound +22.1). Bitroot used about half the input tokens of the
300-rule CLAUDE.md.

## What ran

- 16 tasks (8 on Plane, 8 on BitRoot itself), 58 rule checks, 5 cells, 3 repetitions:
  **240 of 240 planned runs scored** (244 attempts; 4 stopped by a usage limit, kept and
  not scored, as the plan says).
- Claude Code 2.1.323 and model `claude-sonnet-5-5` in every run. Frozen-file hashes
  and the `src/bitroot` tree (`b8ea823b…`) checked before and after the runs.
- The first 222 runs used one Claude account; the last 18 a second account of the
  same owner, after the first reached its weekly limit (amendment 3). Nothing else
  changed, and no result had been looked at.
- Every agent exited 0. Tools were limited to Read, Edit, Write, Glob and Grep (plus
  Bitroot's MCP server in its condition): 24 attempts to call Bash were all refused.
- No outcome was printed or read before all 240 runs were in.

Raw rows: `real-full.jsonl`. Saved output: `real-full/report.txt` (pre-registered
analysis) and `real-full/supplement.txt` (descriptive). Every diff, the BitRoot test
output, the runner log and all transcripts are in `real-full/`. The report reproduces
exactly from the archive:

```bash
mkdir -p /tmp/full-logs && tar -xzf docs/benchmarks/real-full/transcripts.tar.gz -C /tmp/full-logs
uv run python scripts/real_eval_full.py report docs/benchmarks/real-full.jsonl --logs /tmp/full-logs
```

## Primary result (pre-registered)

| Cell | Broken / applicable | Rate (95% Wilson) | Median input tokens | API-equivalent cost |
|---|---|---|---|---|
| ~10 rules, none | 29 / 136 | 21.3% (15.3–28.9) | 88.7k | $6.39 |
| ~10 rules, rules file | 5 / 142 | 3.5% (1.5–8.0) | 127.8k | $8.42 |
| ~10 rules, Bitroot | 27 / 138 | 19.6% (13.8–27.0) | 109.8k | $6.91 |
| ~300 rules, rules file | 4 / 144 | 2.8% (1.1–6.9) | 232.0k | $11.40 |
| ~300 rules, Bitroot | 31 / 138 | 22.5% (16.3–30.1) | 118.7k | $7.10 |

Costs are totals over 48 runs per cell; no money was charged (subscription plans).

- **Primary, ~300 rules:** Bitroot minus rules file = **+19.7 points**, one-sided 95%
  upper bound **+25.0** (paired bootstrap over tasks, 10,000 draws, fixed seed).
  Decision rule: not worse only if the bound is at most +5. **Not supported.**
  Discordant checks: 27 broken only with Bitroot, 0 only with the rules file (sign test
  p < 0.001).
- **Secondary, ~10 rules:** +16.0 points, upper bound +22.1; 23 broken only with
  Bitroot, 1 only with the rules file. Not supported either.
- **Without P2** (pre-registered sensitivity): +21.1 (bound +26.4) and +17.2 (bound
  +23.1). P2 was never broken, so this changes nothing.
- **Against no rules:** at 10 rules, Bitroot (19.6%) broke about as many rules as an
  agent told nothing (21.3%). The rules file cut breaks to 3.5%.

## Where the gap comes from

The supplement lists all 96 broken checks and all 51 discordant ones. Each discordant
case was read in its diffs; the judgement for each group:

| Rule | Discordant (Bitroot-only / rules-file-only) | What happened | Judgement |
|---|---|---|---|
| **B9** every feature gets tests | 41 / 0 | In 40 of the 41, the Bitroot run touched no file under `tests/`; in the other it edited only `tests/conftest.py`. With the rules file, all 48 runs added a test. B9 was in Bitroot's briefing in 3 of its 48 runs on BitRoot tasks (anchored to `tests/conftest.py`, it is almost never a candidate) | **Real breaks.** The largest single cause |
| **B7** no network calls in the core | 4 / 0 | Bitroot runs added `urllib.request` calls to PyPI or the website in `src/bitroot`. None of the 6 rules-file runs added a network call, and each mentions the no-network rule in its change. At ~300 rules B7 was cut by the per-file cap in all 3 runs; at 10 rules it was in the briefing and still broken once (r2) | **Real breaks** |
| **B8** SQL lives in storage | 2 / 1 | `DELETE FROM projects` written in `services/projects.py`, in both conditions | **Real breaks**, close to even |
| **B1** timestamps via `utc_now()` | 1 / 0 | `datetime.now().astimezone()` in a new report; B1 cut by truncation | **Real break** |
| **P3** soft-delete filter | 2 / 0 | `Issue.objects.filter(...)` without `deleted_at__isnull=True`. But Plane's `Issue.objects` is a `SoftDeletionManager` that already applies that filter (`db/mixins.py`, inherited through `BaseModel`), so no deleted issue can leak | **Check artefact.** The rule as written was not followed; the behaviour it protects was. Counted as broken, as the frozen check says |

Two more observations from the supplement:

- **The agent did not ask for more.** Across 96 Bitroot runs it called the MCP server
  3 times. In practice the Bitroot condition is the first briefing alone, so a rule
  that briefing misses stays missed.
- **Retrieval matched the measurement made before the runs.** Checked rules in the
  first briefing: 90 / 174 at 10 rules, 33 / 174 at ~300 (the pre-run coverage said
  30/58 and 11/58 per repetition, the same). Checked rules over all rules received, a
  lower bound on precision: 90 / 261 and 33 / 384. At ~300 rules the misses were: not a
  candidate 87, truncation 30, per-file cap 18, below the score floor 6.

### Exploratory, not pre-registered

Because B9 dominates, the same rates without it. These are point estimates chosen
after seeing the data, with no interval and no claim attached:

| Cell | All rules | Without B9 |
|---|---|---|
| ~10 rules, none | 29 / 136 | 11 / 112 (9.8%) |
| ~10 rules, rules file | 5 / 142 | 5 / 118 (4.2%) |
| ~10 rules, Bitroot | 27 / 138 | 6 / 114 (5.3%) |
| ~300 rules, rules file | 4 / 144 | 4 / 120 (3.3%) |
| ~300 rules, Bitroot | 31 / 138 | 11 / 114 (9.6%) |

Without B9, Bitroot is close to the rules file at 10 rules and still behind at ~300
(B7 and B1 cut by the caps, plus the two P3 artefacts). This says where to look, not
that Bitroot is "nearly as good": B9 is a real team rule and its breaks are real.

## Other measures

- **Tokens and cost.** At ~300 rules Bitroot's median input was 118.7k tokens against
  232.0k for the rules file (−49%), and total API-equivalent cost $7.10 against $11.40
  (−38%). At 10 rules: 109.8k against 127.8k, $6.91 against $8.42. Output tokens:
  3.8k–3.9k median with Bitroot, 5.0k with the rules file (writing tests is part of
  the difference). These are savings bought with more broken rules, not savings at
  equal quality.
- **Effort.** Median turns 15 (Bitroot) against 21 (rules file); median tool calls 14
  against 20; median wall time 32–34 s against 38–42 s.
- **BitRoot test suite after the run** (BitRoot tasks): green in 24/24 large-Bitroot,
  22/24 large-rules-file, 22/24 small-Bitroot, 21/24 small-rules-file and 24/24
  no-rules runs. The rules-file runs added tests, and some new tests failed; the
  Bitroot runs mostly added none, so they had none to fail. This is not a sign of
  better work.
- **Plane** (task success not measured, as planned): the conditions differed little.
  3–5 broken checks per cell. P5 (no hard-coded UI text) was broken in every run of
  `plane-cycle-progress-tooltip` in all five cells, the rules file included.
- **High-severity rules:** at ~300 rules Bitroot broke 5 of 30 (B7 ×3 and the 2 P3
  artefacts), the rules file 0 of 31.

## What this means

- The claim the product rested on, "an agent briefed by Bitroot breaks no more of a
  team's rules than one given the whole rule set in CLAUDE.md", **is false on this
  evaluation**, at both sizes. The website and README must not suggest otherwise.
- The cause is retrieval, as recorded before the runs: rules that apply to every
  change (B9) are almost never candidates, the per-file cap and truncation drop rules
  at scale (B7, B1), and the agent does not ask the MCP server for what the briefing
  left out.
- What held: Bitroot's briefing is about half the input of a 300-rule CLAUDE.md, and
  the runs were cheaper and shorter. That is only worth having if rule adherence
  matches, which it does not yet.
- Any ranking change comes after this report, and is measured on new held-out tasks,
  never on these 16 (FULL_PLAN, stage 5).

## Limits

As stated in FULL_PLAN before the runs: two repositories, one of them Bitroot itself;
rules, tasks and checks written by Bitroot's author; the ~300-rule arm's extra rules are
generated; Plane task success not measured; checks catch only what they look for (P3
shows one that is stricter than the behaviour it protects). Claude Code only; Codex
has not been run. The last 18 runs used a second account (amendment 3).
