# External beta readiness

Audit of 2026-12-07 at `222fbbf`. Product code unchanged. The question: can a developer
we have never met go from the website to a useful briefing in their own repository,
and tell us what happened?

**Update, 2026-12-07, after the full evaluation (ADR 0040):** the claim that BitRoot's
briefing keeps an agent to a team's rules as well as a rules file was **not supported**
on real code (22.5% of checked rules broken against 2.8% at ~300 rules). That adds a
third blocker, above the other two: **the pitch.** Nobody should be invited to install
BitRoot on the promise of better rule adherence. Until retrieval improves (roadmap
P1.5) and a new pre-registered test shows it, a beta can only test what was not
contradicted: indexing, change impact, memory shared by several agents, and review of
agent suggestions. The benchmark constraint below no longer applies: the runs are
recorded and the code freeze is over.

**Update, 2026-12-08, at 0.1.0b4 (`db2fe95`): all three blockers are resolved.**

- **The pitch:** a second pre-registered evaluation (ADR 0050, 288 runs, rules imported
  by `bitroot setup`) found BitRoot not worse than the same ~300 rules in CLAUDE.md
  (7.2% against 8.3% broken, upper bound +1.3 points), at 46% fewer input tokens. With
  10 rules it was not shown. A message may now use ADR 0050's narrow claim (decision
  2), and nothing wider. The hands-on message in `RECRUITMENT.md` is rewritten to match.
- **Feedback:** a test report sent through the public form arrived
  ([bitroot-feedback#1](https://github.com/bitroot-ai/bitroot-feedback/issues/1),
  closed). `bitroot feedback` prints the form's link and the version lines to include.
- **Lock-wait defect:** fixed since 0.1.0b1.
- **Re-verified today with 0.1.0b4, in a scratch HOME:**
  - fresh install from the live site;
  - `setup` on a scratch clone of excalidraw (1,142 files indexed, 13 rules imported, 6 s);
  - the hook's briefing (about 1 s, 2.2k characters);
  - `doctor` all OK, and `changes` on an import-only edit.

  No live agent session was run today.

**Later on 2026-12-08, 0.1.0b5:** the founder's own install from the homepage failed
with "VERSION?: unbound variable". macOS `/bin/sh` under a UTF-8 locale read
`$VERSION…` as one name. Behind it was a second failure: with only macOS's Python 3.9
on `PATH`, uv refused to install. Both are fixed (`dbc4adc`, with a regression test).
Earlier checks had missed them because they ran without a UTF-8 locale and with a
newer Python on `PATH`. Install checks now run under `/bin/sh` with `LANG=en_US.UTF-8`
and only the system Python. 0.1.0b5 also ends briefed rules on a whole sentence
(ADR 0051).

**Verdict now:** problem interviews (P2.0) can start at once. The hands-on test
(P2.2) waits only for P2.0's bar: at least 2 of 5 interviews with a dated, specific
story. Invite those interviewees first.

**Verdict on 2026-12-07 (kept for the record): not yet. Three blockers (the pitch, above; then the two below).**

1. **No way to give feedback.** There is no link, address, form or issue tracker on
   the site, in the README or in the CLI, and the source repository is private.
2. **The shipped package has a known high-severity defect.** The briefing is lost when
   the database is busy. The fix exists on a branch, not in the published wheel.

The rest of the journey works on a real repository, with friction that is cheap to fix.

## How this was checked

Verified today, in isolation: the website's installer was run against the published
wheel (local copy, same SHA-256 `db0e4fdf…`, offline, into a scratch uv tool
folder), so the user's own tools and agent settings were not touched. That install
was used to run `setup`, `status`, the prompt hook, `memory`, `doctor` and `serve` on
excalidraw (1,142 files) with a scratch `BITROOT_HOME`. No agent session and no model
call was made, so nothing marked "verified today" covers a live Claude Code or Codex
session.

## The journey, step by step

| # | Step | State | Evidence and friction |
|---|---|---|---|
| 1 | Discovers BitRoot | **Missing** | No public channel exists yet: no repository, package index entry, post or listing. The site is at a `vercel.app` subdomain |
| 2 | Visits the website | Works | Home, Setup, Docs, Benchmarks and About pages are live. The benchmarks page is honest and says what failed. It sends readers to `scripts/real_eval/FULL_PLAN.md` "in the repository", which they cannot open |
| 3 | Installs | **Verified today** | One line, macOS and Linux, no sudo, checksum checked. It asks before installing uv. Versioned since 0.1.0b1; 0.1.0b4 on 2026-12-08. No Windows; WSL is suggested. Not on PyPI |
| 4 | Connects Claude Code or Codex | Partly verified | `setup --agent print` prints correct settings for all 7 agents plus generic MCP (verified today). Live Claude Code: used throughout the project's benchmarks, not re-run today. Codex: checked once with Codex CLI 0.174 (ADR 0033). Cursor, Gemini CLI, Copilot, Windsurf, OpenCode: **never run against the real agent** (ADR 0038); the site labels them so |
| 5 | Indexes a real repository | **Verified today** | excalidraw: 1,142 files in about 4 s. It also imported 13 rules from AGENTS.md, CLAUDE.md and copilot-instructions, and `doctor` reports all OK. M2 validation (branch): five public repositories indexed consistently. Java and Rust get path search only, which the site does not state next to the install |
| 6 | Receives a briefing | **Verified today** (hook, no agent) | Hook output is valid Claude Code JSON with one rule and three code locations. Friction: the imported rule is cut mid-text ("…"), and the rule shown is a generic TypeScript style section. With no team rules recorded, the briefing is mostly code pointers |
| 7 | Inspects and manages memory | Works, poorly discovered | `memory list/show/add/verify/retract/export/suggestions/approve` and the browser UI (`bitroot serve`, token-protected; verified today) all work. Setup's closing lines never mention them. Agents connect read-only, so they cannot suggest memories unless the user edits the MCP command by hand (`--allow-writes`) |
| 8 | Reports a bug or gives feedback | Site and README only | Public issue forms at github.com/bitroot-ai/bitroot-feedback, linked from the site and README since 2026-12-07. `bitroot feedback` prints the link (since 0.1.0b1); a test report arrived on 2026-12-08. With no telemetry (by design), we learn nothing unless users write to us |

## What works

- Install to first briefing in under a minute on a mid-sized TypeScript repository,
  with nothing written into the repository and nothing sent anywhere.
- Existing CLAUDE.md, AGENTS.md, Copilot instructions and ADRs become rules
  automatically.
- `doctor`, backups before migrations, export/load: a user's recorded memory is
  protected.
- The claims on the site match the recorded measurements.

## What is incomplete

- Feedback, discovery, licence terms for testers (pyproject says "Proprietary"), and
  an upgrade or version-check story.
- Found by the two validation branches (both merged into main on 2026-12-07):
  - Briefing and MCP reads wait about 33 s, then fail, while another process holds
    the write lock (cross-agent bugs 2 and 3, **high**). Fixed in main (`a8cc035`),
    **not yet in the published wheel**.
  - Duplicate memories from two agents under the `record` policy (bug 5, medium).
    Fixed in main (`ee83930`), not yet in the wheel.
  - Two contradictory approved rules are both briefed as rules to follow, with no
    conflict marker (M2). Fixed in 0.1.0b2, deployed: the briefing names possible contradictions (ADR 0045).
  - In change impact, edited import lines made every importer a "known dependent"
    (87 reported, 7 real, on one polar commit; M2). Fixed in 0.1.0b4 (ADR 0049): 7
    known, all real.
- Memory ranking at scale: 7/8 held-out recall on one of three sets, and about 63% of
  rules shown do not apply.

## What is untested

- Any live session of Cursor, Gemini CLI, Copilot, Windsurf or OpenCode.
- Codex beyond one manual check. A live cross-agent run.
- Linux. Every run so far was on this Mac.
- A machine without uv, or with an older Python. The installer path that installs uv
  has not been run here.
- Repositories over about 7,000 files (polar, 28.7 s), monorepos, and non-git folders
  in practice.
- Anyone other than the founder installing it.

## Critical blockers (before inviting anyone)

| Blocker | Why it blocks | Fix |
|---|---|---|
| No feedback channel | Testers hit problems and leave; we learn nothing | **Done on 2026-12-07** for the site and README: public [bitroot-feedback](https://github.com/bitroot-ai/bitroot-feedback) repository with bug and feedback forms, linked from every page's footer, Setup's troubleshooting and About. The CLI line is done too: setup ends with `bitroot feedback`, which prints the link (ADR 0042) |
| Lock-wait defect in the shipped wheel | A user running `bitroot watch` or two agents loses briefings silently. That is the core feature | Merged into main on 2026-12-07; rebuilt as `0.1.0b1` and verified against the installed package (ADR 0042), and deployed: a fresh install from the live site reports 0.1.0b1 |
| Testers cannot read the methodology the site cites | Undercuts the "honest benchmarks" pitch | **Done on 2026-12-07:** plan published at `/method` before the results; results on the benchmarks page after them |

## Recommended fixes (after the evaluation completes)

Essential:

1. **Done (ADR 0042).** Feedback link, plus a `bitroot feedback` line in setup's output pointing to it. No
   telemetry.
2. Merge `cross-agent-validation` (four fixes with regression tests) and
   `m2-realworld`. Rebuild and redeploy the installer with a real version number.
   **Done: merged, rebuilt as 0.1.0b1 and deployed (ADR 0042).**
3. **Done (ADR 0042).** Setup's closing lines: how to see what was imported (`bitroot memory list`), how
   to add a rule, and how to open the UI.
4. **Done (ADR 0042).** State the language support next to the install line. Java, Rust and others are
   indexed by path only.

Optional:

5. **Done (ADR 0051, released in 0.1.0b5).** Do not cut an imported rule mid-sentence in the briefing; cut at a sentence or
   point to `memory show`. Rules now end on a whole sentence or list item and name the file holding the rest.
6. A `setup` option to allow agent suggestions, instead of a hand edit.
7. Version check in `bitroot status`, offline-friendly. Only report the newest
   version when the user asks.
8. **Done (ADR 0045).** Mark conflicting approved rules in the briefing.

## Benchmark constraint (lifted 2026-12-07; kept for the record)

The remaining 18 runs (scheduled for Dec 11) use this checkout's `src/bitroot` and
its `.venv`. **Any change to `src/bitroot`, `pyproject.toml`, `uv.lock` or the frozen
scripts before they finish changes the code under test** and breaks the
pre-registration (FULL_PLAN requires `src/bitroot` tree `b8ea823b…`). Product fixes,
merges and wheel rebuilds wait until all 240 runs are recorded. Docs and new
standalone files are safe. The BitRoot tasks clone the repository at commit
`6d53c52`, so new commits on main do not reach them.

## First-time-user test (45 minutes, observed)

Run with 3–5 developers who use Claude Code or Codex daily, each on their own
repository (Python, TypeScript or Go, 200–10,000 files). Observe on a screen share;
do not help unless they are stuck for 3 minutes, and note every time you do.

1. **Cold start (5 min).** Give only the website URL: "Install it and get it working
   with your agent." Record the time to a working install and every hesitation.
2. **Setup (5 min).** They run setup in their repository. Record: time, errors,
   whether they understood what was imported, and whether they connected the hook.
3. **First task (10 min).** They give their agent a real, small task they planned
   anyway. Record whether the briefing appeared, what it contained, and whether any
   of it was right or wrong for the task, in their words.
4. **Memory (10 min).** "Record one rule your team has that an agent keeps
   breaking." Then run a task that should trigger it. Record whether they found how
   to do it unaided, and whether the rule reached the briefing.
5. **Change review (5 min).** Run `bitroot changes` on the agent's edit. "Would this
   have changed what you checked before merging?"
6. **Debrief (10 min).** Use the questionnaire in `RECRUITMENT.md`.

Pass bar for inviting a wider beta: at least 4 of 5 reach a working briefing unaided
within 15 minutes, no data loss or silent failure, and at least 2 of 5 say a briefing
told them or their agent something useful they would not otherwise have had.
