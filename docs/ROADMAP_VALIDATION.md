# Validation roadmap

2026-12-07, at `222fbbf`; updated the same day after P0 finished (`4c5b499`), and on 2026-12-08 after P1 finished. Order of work from now until a private beta, based on
`scripts/real_eval/FULL_PLAN.md`, `docs/benchmarks/ANALYSIS_PLAN.md`,
`docs/beta/EXTERNAL_BETA_READINESS.md`, `docs/NEXT_MILESTONES.md` and the two
validation branches. **Essential** items gate the next phase; **optional** ones do not.

## Where things stand after P1 (2026-12-08)

**P1 is complete.** The second pre-registered evaluation (ADR 0050,
`docs/benchmarks/real-import.md`, 288 runs, 16 new tasks, rules imported by
`bitroot setup`) found BitRoot **not worse** than the same ~300 rules in CLAUDE.md:
- broken rules: 7.2% against 8.3% (−1.1 points, upper bound +1.3, bar +5);
- input tokens: 46% fewer (median per run).

The limits:
- At 10 rules "not worse" was not shown (+2.5, upper bound +6.0), and there is no
  token saving at that size.
- Claude Code only, two repositories, and rules that name their files.
- The rules were the first evaluation's, so they are not unseen.

What follows from it:
- **The pitch may use the narrow claim in ADR 0050**, decision 2, and nothing wider.
- **P2 (external developers) is next.** It is the open question now: whether teams have
  rule sets large enough for this to matter, and what else they need. P2.0 interviews
  first.
- 0.1.0b4 released on 2026-12-08 (`db2fe95`), with the `bitroot setup` MCP fix and
  ADR 0049. A fresh install from the live site reports 0.1.0b4.
- 0.1.0b5 released the same day (`b17c816`): briefed rules end on a whole sentence
  (ADR 0051), and the installer works on macOS under a UTF-8 locale with only the
  system Python.
- 0.1.0b6 released the same day (`ad07fd6`): `bitroot report` and the tester wall
  on `/testers`, linked from the home page hero (ADR 0052). A fresh install from the
  live site reports 0.1.0b6.
- 0.1.0b7 released and deployed 2026-12-08 (`5e664a2`); a fresh install from the live site reports 0.1.0b7. Setup finds fresh Cursor ("Grok Build") and Windsurf
  ("Devin") installs, tells Gemini users to trust the folder, shortens the imported-rules
  line, and ships MIT license metadata (ADR 0055). Every agent setup names has now been
  checked with the real agent (`docs/CROSS_AGENT_VALIDATION.md`); the site says so.
- 0.1.0b8 released and deployed 2026-12-09: Cursor and the Copilot CLI are briefed on
  every prompt, and OpenCode's entry moves to its documented `mcp.bitroot` (ADR 0056).
  Setup upgrades older Copilot and OpenCode entries in place.
- 0.1.0b10 released and deployed 2026-12-09 (b9 was never released): the name is
  spelled BitRoot everywhere; agents may suggest memories by default, a person still
  approves them, and secrets are refused (ADR 0059); the first briefing asks agents to
  suggest what they learn (ADR 0060); `memory list` and `doctor` say how many
  suggestions wait (ADR 0061); memories carry typed evidence (ADR 0062); `bitroot
  memory observe` suggests commands and fixes from the repository (ADR 0063); a session
  is told when a rule it was given changed (ADR 0064); recording the same memory twice
  says so. The multi-session evaluation (ADR 0065) found agents suggest nothing on
  their own yet, so the site makes no learning claim.
- 0.1.0b11 released and deployed 2026-12-09: HTML pages are indexed as headed sections,
  so briefings can point at a static site's content (ADR 0071); ADRs take at most half
  the briefing's rule slots (ADR 0066); tasks are matched to money, concurrency and
  input-handling rules they imply (ADR 0067); and capture at Stop is available opt-in
  with `BITROOT_CAPTURE=ask` (ADR 0068). In the held-out evaluation it captured the
  lesson in 15 of 15 sessions and briefed it next time in 15 of 15, but cost 75% more
  first-session tokens, so it stays off by default.
- 0.1.0b12 released and deployed 2026-12-10: BitRoot listens for standing rules the
  user states in a prompt and files them as suggestions, with no model call, on by
  default (ADRs 0076, 0077). In a pre-registered evaluation on four rules agents break
  without memory, the next session broke the rule 0 of 12 times with the approved
  memory against 11 of 12 without, at +3% first-session tokens (noise). The Stop-hook
  ask now uses the agent's reply instead of a tool call (ADR 0075): 3 of 12 vs 10 of 12,
  +9% tokens, still opt-in with `BITROOT_CAPTURE=ask`.
- 0.1.0b13 released 2026-12-10: a stated rule naming a file that is not indexed yet
  (for example one just created) is now filed without that anchor instead of being
  dropped. Found by a clean-install smoke test of b12.
- 0.1.0b14 released 2026-12-10: the first briefing of a session tells the user, once
  a day, how many suggested memories wait for review (ADR 0078).
- 0.1.0b15 released 2026-12-10: Claude Code shows the user, once per session, how many
  of the project's rules the first briefing carried and their estimated size against all
  of them, only when that is smaller (ADR 0082). Opt-in, measured as saving nothing yet:
  `read_symbol` and the repeat-read guard (`BITROOT_SAVE=on`, ADR 0080) and `bitroot
  squeeze` for noisy command output (`BITROOT_SQUEEZE=on`, ADR 0081). The installer takes
  an agent name (`sh -s cursor`) and names Copilot CLI correctly.
- 0.1.0b16 released 2026-12-10: `bitroot savings` totals how much smaller each
  session's first briefing was than all the project's rules, for any agent, recorded
  locally (ADR 0083). It estimates context size on first prompts; whole-session effects
  are measured separately (SESSION_PLAN.md, running).
- 0.1.0b17 released 2026-12-11: `bitroot feedback` and the tester links point at
  the public tracker `bitroot-ai/bitroot-feedback`; the source is public at
  `bitroot-ai/bitroot`. No behaviour change.
- 0.1.0b18 released 2026-12-12: fixes from the internal QA (`docs/QA_2026-12.md`,
  ADR 0086): `setup` no longer crashes on Django-sized Python repos; unexpected errors
  print one line instead of a traceback; tokens in prompts are masked before the local
  history stores them; a damaged database or read-only data folder get recovery steps.
  Known: search and rule matching handle Latin text only.
- 0.1.0b19 released 2026-12-12: the rest of the internal QA's small fixes
  (`docs/QA_2026-12.md`, QA-8 to QA-10): the installer's `--remove` says when BitRoot
  is not installed, unknown installer words are refused, and `status` on a missing path
  says the path does not exist.
- 0.1.0b20 prepared 2026-12-12: QA-6 and QA-7 (ADR 0087). Words in any script are
  searchable (CJK by character pairs), and look-alike imported rules no longer crowd
  briefings or raise false contradiction notes. Offline recall: unchanged for anchored
  rules; for imported rules +1 target, +2 applicable, -9 false positives
  (`docs/benchmarks/qa-2026-12/`). Upgrading rebuilds each project's search documents once.
- 0.1.0b22 prepared 2026-12-15 from `6138fcf` on `main`: a project with 8 rules or
  fewer gets all of them in the first briefing (ADR 0094, from internal QA on an
  unfamiliar repository, `docs/QA_2026-12-15.md`); the tool-hook install message names
  `BITROOT_HANDOVER=on`. Supersedes 0.1.0b21 on PyPI, whose source commit was not
  recorded. Wheel SHA-256 `c4dbf8110ecc42d7f4c20904295bc149810990aa56023aebcb4fa8961364f0c1`.

## Where things stand after P0 (2026-12-07)

**P0 is complete, and the main claim was not supported** (ADR 0040,
`docs/benchmarks/real-full.md`). On real code, Claude Code briefed by BitRoot broke
22.5% of checked rules at ~300 rules and 19.6% at 10, against 2.8% and 3.5% with the
same rules in CLAUDE.md. At 10 rules BitRoot was close to giving no rules (21.3%).

What follows from it:

- **The pitch changes.** BitRoot cannot be described as keeping agents to a team's
  rules better than, or as well as, a rules file. That applies to the website, the
  README, outreach and the beta.
- **The premise needs testing, not only the ranking.** A 300-rule CLAUDE.md held up
  (2.8% broken) at about twice the input tokens. Before more retrieval work, the
  problem interviews (P2.0) have to show what teams need that a long rules file does
  not give them.
- **Retrieval (P1.5) moves up** from "optional for beta" to the next product work,
  aimed at the measured causes, and measured only on new held-out tasks.
- The code freeze is over: product changes and merges are allowed again.

## P0: complete the confirmatory evaluation (done 2026-12-07)

All three items are done: 240/240 runs scored (the last 18 on a second account,
FULL_PLAN amendment 3); report and supplement saved and every discordant case judged
in `real-full.md`; ADR 0040; status docs, README and website updated; evidence archived
in `docs/benchmarks/real-full/` and pushed. The cards below are kept as written.

### P0.1 Finish the last 18 runs (essential)
- **Problem:** 222/240 scored; the plan's weekly usage limit stopped the run on
  2026-12-07, and it resets on 2026-12-11 at 07:30.
- **Solution:** The scheduled task `bitroot-finish-full-eval` resumes it at 07:45 on
  Dec 11: `real_eval_full.py run`, all tasks, recorded runs skipped. It then checks
  that 240 are scored, and commits and pushes the results.
- **Outcome:** `real-full.jsonl` with 240 scored runs.
- **Dependencies:** The weekly limit resets. The Claude app is open and the Mac awake
  at 07:45 (otherwise the task runs at next launch). No other heavy Claude use that
  morning.
- **Risk:** The limit is hit again: the runner stops cleanly, and you rerun it after
  the next reset. Someone edits `src/bitroot` first, which invalidates the runs.
- **Acceptance:** `real_eval_supplement.py` reports 240/240 scored and no missing
  runs; one model id and Claude Code 2.1.323 throughout; the frozen hashes still match.

### P0.2 Run the pre-registered analysis and write it up (essential)
- **Problem:** The claim (BitRoot not worse than a rules file by more than 5 points,
  large arm) is unanswered.
- **Solution:** Follow `docs/benchmarks/ANALYSIS_PLAN.md`: `report`, then the
  supplement; read every discordant diff; write `real-full.md`, an ADR, and update
  IMPLEMENTATION_STATUS, NEXT_MILESTONES and the website's benchmarks page.
- **Outcome:** A published result, whichever way it goes.
- **Dependencies:** P0.1.
- **Risk:** Reading the result as support when the bound is above +5 points. The
  pre-coverage already predicts a weak large arm (11/58 checked rules in the briefing).
- **Acceptance:** Every number in the write-up appears in saved command output. The
  decision rule is applied as written. The website states the result, including a
  negative one.

### P0.3 Archive the run's evidence (essential)
- **Problem:** Transcripts and diffs live in `~/.cache/bitroot-eval/full`, which a
  cache clean deletes. The pilot showed that a report cannot be reproduced without
  its transcripts.
- **Solution:** As for the pilot: `report.txt`, `supplement.txt`, diffs, test output
  and `transcripts.tar.gz` under `docs/benchmarks/real-full/`, plus a copy off this
  machine.
- **Acceptance:** On a fresh clone, `report --logs <extracted>` reproduces the
  published table.

## P1: correctness and reliability

### P1.1 Merge the validation branches (done 2026-12-07)
- **Status:** Both merged into main (`0861307`, `d37df11`); one conflict in `docs/benchmarks/README.md` (both added a table row, both kept). 418 tests pass; ruff and mypy clean.
- **Problem:** Four fixes with regression tests sit on `cross-agent-validation`,
  including the high-severity lock wait (briefing and MCP reads hang about 33 s, then
  fail). The M2 harness and write-up sit on `m2-realworld`.
- **Solution:** After P0.1, merge both into main and run the full suite, ruff and mypy.
- **Dependencies:** P0.1.
- **Risk:** Conflicts in docs (both branches edit status files). Each branch is 6
  commits behind main (as of 2026-12-07).
- **Acceptance:** main contains `a8cc035`, `206cb13`, `ee83930`, `5842256` and the M2
  commits; all tests green.

### P1.2 Ship a versioned wheel with the fixes (done 2026-12-07)
- **Status:** ADR 0042. `0.1.0b1` built with the fixes and ADR 0041; a fresh isolated
  install reports it, and the lock-wait regression tests pass against the installed
  package. Setup now ends with how to see rules, open the UI and give feedback
  (`bitroot feedback`). Deployed; a fresh install from the live site reports 0.1.0b1.
- **Problem:** The installer serves `0.1.0.dev0`, built before the fixes, and the
  version never changes.
- **Solution:** Bump the version (for example 0.1.0b1). Rebuild with
  `scripts/build_installer.py`, deploy the site, and record the version in the README.
- **Dependencies:** P1.1.
- **Acceptance:** A fresh install reports the new version. The lock-contention
  regression test passes against the installed package.

### P1.3 Flag contradictory approved rules in the briefing (essential; done 2026-12-07)
- **Status:** ADR 0045. Pairs on the same symbol, or with near-identical titles about
  the same file, are named in the briefing (at most three). `memory overlaps` is
  unchanged, so the cross-agent quality numbers are too. Shipped in 0.1.0b2 and
  deployed; a fresh install from the live site reports 0.1.0b2.
- **Problem:** Two approved rules that contradict each other are both briefed as
  "follow them" (M2). An agent then follows one at random.
- **Solution:** Reuse the existing overlap detection (`memory overlaps`). Mark
  conflicting pairs in the briefing and in the UI.
- **Risk:** Overlap detection missed 1 of 3 labelled conflicts in the cross-agent
  quality set, so this narrows the problem without eliminating it.
- **Acceptance:** A test with a known conflicting pair shows the marker. The
  cross-agent quality numbers do not regress.

### P1.4 Import-line flooding in change impact (optional for beta; done 2026-12-08)
- **Status:** ADR 0049. Changed import lines are their own kind and no longer make a
  file's importers dependents; a test edited in the same diff that uses a changed file
  is a related test. On the 9 M2 commits: 33/34 known dependents confirmed (was
  33/115), 34/39 real dependents still found, 17 possibly affected (was 269), 53
  related tests (was 421), the commit's own test listed for 6/8 (unchanged). Polar
  `35f5e7e`: 87 → 7 known, all real. Released in 0.1.0b4 (2026-12-08).
- **Problem:** Editing an import line makes every importer a "known dependent" (87
  reported, 7 real, on one polar commit).
- **Solution:** Treat import-only edits as their own change kind.
- **Acceptance:** The M2 change-impact set improves on precision without losing any
  of the 34/39 recalled dependents.

### P1.5 Retrieval that carries the rules that apply (essential; done 2026-12-08, ADRs 0047 and 0050)
- **Problem:** Measured in the full evaluation (ADR 0040). 41 of the 50 checks broken
  only with BitRoot were B9 ("every feature gets tests"), which reached the briefing in
  3 of 48 runs because a rule that applies to every change is almost never a candidate.
  At ~300 rules the per-file cap and truncation dropped B7 and B1. Agents called the MCP
  server 3 times in 96 runs, so the first briefing is all they get. Held-out recall was
  already 7/8 on only one of three sets, with about 63% of briefed rules not applying.
- **Solution:** In this order: (1) rules that apply to every change in their scope
  (no anchor, or anchored to a whole area) always reach the briefing, within a fixed
  budget; (2) the per-file cap and truncation never drop a high-severity rule;
  (3) then precision. Fix the P3 check's false positive (Plane's soft-deleting default
  manager) before reusing the checks.
- **Dependencies:** P1.1 (merge first; the branches touch the same areas).
- **Risk:** Tuning on the 16 evaluation tasks. Never measure on them; a new real-code
  comparison is a new pre-registered evaluation with new tasks and new agent runs.
- **Status:** (1) done in ADR 0041: rules about changes in general are appended in up to
  4 slots. Fourth held-out set at ~300 rules: process-rule recall 22/34 (was 1/34), the
  tests rule in 7/8 briefings (was 0/8), target 6/8 (was 3/8). Not yet: every such rule
  in every task (22/34), recall 7/8, rule scope, precision (3).
  (2) done in ADR 0043: high-severity rules (tag `severity:high`) skip the per-file cap
  and limit. Fifth held-out set at ~300 rules: high-severity recall 11/14 (was 9/14),
  below its 13/14 bar; target 8/8. The misses left are candidates that lose to other
  high-severity rules on code the task reaches but that do not apply (precision).
  ADR 0044 lists the other high-severity rules on reached code by title: sixth
  held-out set 10/12 (was 9/12), below its 11/12 bar, with more rules shown that do
  not apply (57 of 95). More slots or titles are not worth repeating.
  ADR 0046: embedding similarity (`bge-small`, local) was tried on the six development
  sets in 20 ways and improved none (target 42/48 at best, as now; fewer applicable
  rules shown); not adopted.
  ADR 0047 gives rules a scope (every change, or kinds of change such as database, API
  or user-facing text). **Seventh held-out set, 297 rules: every-change rules 32/32
  (was 17/32), high-severity 3/3, target 7/8 (was 5/8), so the acceptance below is
  met on this set.** Its own bar for rules about one kind of change was not met (5/8,
  bar 6/8; was 2/8): the misses need an inference ("create discount codes" needs a
  migration). Development sets: target 44/48 (was 42), every-change rules 66/66.
  ADR 0048: every number above was for rules added directly. On the import path
  (`bitroot setup`), measured for the first time over the seven sets at ~300 rules,
  0.1.0b2 found the target for 27/56 tasks and no every-change rule (0/98); 84% of
  rules shown did not apply. Imported sections are now anchored to the project files
  they name, rules files no longer count as code, and a section naming no file is an
  every-change rule only if it talks about how changes are made: 40/56 and 98/98 when
  sections name their files; 39/56 and 77/98 when none do, where high-severity recall
  fell from 24/29 to 19/29. Direct path unchanged (51/56). Development sets only.
  ADRs 0047 and 0048 shipped in 0.1.0b3 on 2026-12-07; a fresh install from the live
  site reports 0.1.0b3 and anchors an imported section to the file it names.
  **Agent comparison done (ADR 0050, 2026-12-08):** the new pre-registered plan
  (`scripts/real_eval/IMPORT_PLAN.md`), on the import path with 0.1.0b3, 288 runs.
  At ~300 rules BitRoot broke 12/166 checks against 14/169 with the rules file
  (−1.1 points, upper bound +1.3): not worse, at 46% fewer median input tokens. At 10
  rules: 14/165 against 10/168 (upper bound +6.0), not shown.
- **Acceptance:** On a new held-out set: every always-apply rule in the briefing of
  every task it covers; no high-severity rule dropped by a cap; recall at least 7/8 at
  ~300 rules. A rules-file comparison is repeated only as a new pre-registered plan.

## P2: validate with external developers

### P2.0 Problem interviews (essential, now; more important after P0)
- **Status (2026-12-08):** Ready to start, waiting on recruitment by the founder. The kit is in `docs/beta/RECRUITMENT.md`: message, 20-minute script, notes template and tracker with 12 public teams. No one has been contacted yet.
- **Problem:** P0 showed a 300-rule CLAUDE.md works well on Claude Code. Whether teams
  need anything a long rules file does not give them is unknown.
- **Solution:** Five 20-minute interviews, no product shown (`docs/beta/RECRUITMENT.md`,
  `docs/beta/interviews/`). Listen for what goes wrong with rules files today, if
  anything: length, upkeep, several agents, rules that change, proof of what an agent
  was told.
- **Acceptance:** At least 2 of 5 with a dated, specific story of an agent breaking a
  team rule despite a rules file, or of a rules-file problem a tool could fix.
  Otherwise, revisit the problem before building more.

### P2.1 Feedback channel (essential, blocker; done 2026-12-08)
- **Status:** Site and README done on 2026-12-07 (public `bitroot-feedback` repository with issue forms). `bitroot feedback` prints the link since 0.1.0b1. **Acceptance met 2026-12-08:** a test report filed through the bug form arrived ([bitroot-feedback#1](https://github.com/bitroot-ai/bitroot-feedback/issues/1), closed).
- **Addition (2026-12-08, ADR 0052):** `bitroot report` builds a counts-only tester report and `--open` fills in a *Tester report* form (lag areas, ratings, the "very disappointed" question, screenshots, wall consent). `/testers` on the site lists consenting testers by issues reported and counts what lagged across all reports. Needs 0.1.0b6.
- **Problem:** Users have no way to report anything, and the source is private.
- **Solution:** A public issue tracker or feedback address, linked from the site, the
  README and the last line of setup's output.
- **Acceptance:** A test report submitted through it arrives.

### P2.2 Five observed first-time-user sessions (essential)
- **Status (2026-12-08):** Blockers resolved at 0.1.0b4 (`docs/beta/EXTERNAL_BETA_READINESS.md`). The hands-on message now uses only ADR 0050's claim, and per-tester notes go in `docs/beta/sessions/TEMPLATE.md`. Waits for P2.0.
- **Problem:** No one but the founder has installed BitRoot.
- **Solution:** `RECRUITMENT.md` and the first-time-user test in
  `EXTERNAL_BETA_READINESS.md`.
- **Dependencies:** P1.2, P1.5, P2.0, P2.1, recruitment. Do not invite anyone to
  install until the pitch matches what was measured.
- **Risk:** Recruiting friends gives polite answers. Weight observed behaviour over
  stated opinions.
- **Acceptance:** 5 sessions recorded. At least 4/5 reach a working briefing unaided
  within 15 minutes. Every bug is filed.

### P2.3 One week of unobserved use (essential)
- **Solution:** Day-7 questionnaire and the usage counts from `bitroot history`.
- **Acceptance:** Repeat use (3 of 5 working days) measured for every tester. At
  least 2/5 "very disappointed" to continue as planned; otherwise revisit the problem
  definition before building more.

### P2.4 Make the methodology readable (done 2026-12-07)
- **Status:** Plan published at `/method` before the results; results published on the
  benchmarks page and the method page after them.
- **Problem:** The site cites FULL_PLAN.md in a private repository.
- **Solution:** Publish the plan and the results as site pages, or make the
  evaluation folder public.
- **Acceptance:** Every claim on the benchmarks page links to something a visitor can
  open.

## P3: onboarding and agent integrations

### P3.1 Setup tells users what to do next (essential)
- **Problem:** Setup ends without saying how to see the imported rules, add one, or
  open the UI.
- **Acceptance:** Setup's last lines name `bitroot memory list`, `bitroot memory add`,
  `bitroot serve` and the feedback link. A first-time user finds them unaided.

### P3.2 State language support where people install (essential)
- **Problem:** Java and Rust get path search only. M2 shows grep beats BitRoot there
  (9 vs 1 of 12 questions).
- **Acceptance:** The home and setup pages say which languages are parsed, next to the
  install line.

### P3.3 Try the five unverified agents for real (optional)
- **Problem:** Cursor, Gemini CLI, Copilot, Windsurf and OpenCode settings come from
  documentation only.
- **Solution:** One scripted session each, or a tester who uses that agent (P2).
- **Acceptance:** Each is marked verified with its version, or removed from the site.

### P3.4 Smaller onboarding fixes (optional)
Briefing cuts imported rules mid-sentence; a setup option to allow agent suggestions;
an offline version check in `status`; Linux and no-uv install paths tested on a clean
machine.

## P4: private beta and commercial validation

### P4.1 Private beta of 15–30 developers (essential for P4)
- **Dependencies:** P2 passes its bar.
- **Acceptance:** Weekly repeat use is measured. At least one team (not just
  individuals) uses shared memory across two people.

### P4.2 Willingness-to-pay test (essential for P4)
- **Solution:** The refundable pre-payment ask in `RECRUITMENT.md`, after use, never
  before.
- **Acceptance:** A recorded count of testers who pre-paid. Without at least one paid
  commitment, do not build team or billing features.

### P4.3 Distribution and terms (optional until P4.1)
PyPI package, a licence or beta terms for testers (pyproject says "Proprietary"), a
privacy statement (the product sends nothing; say so in one page), Windows via WSL docs.

## Not on this roadmap

Desktop app, new languages, new MCP tools, and any token-saving claim (BitRoot's
smaller briefing came with more broken rules, so P0 shows no saving). None of them is
on the path to a credible result or to learning from real users. Revisit after P2.
