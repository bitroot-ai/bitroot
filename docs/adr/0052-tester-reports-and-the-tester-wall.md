# ADR 0052: Tester reports and the tester wall

- **Status:** Accepted
- **Date:** 2026-12-08
- **Released:** 0.1.0b6, 2026-12-08 (`ad07fd6`); the site and the form are live.

## Context

Phase 2 puts BitRoot in front of developers on their own code. BitRoot sends nothing
anywhere, so the only way to learn what works and what lags is for testers to tell us.
Until now that meant a free-form issue, or a Python one-liner pasted at the day-7 call
(`docs/beta/RECRUITMENT.md`). Neither scales past a few interviewed testers.

The owner asked for a place on the site where developers can sign up as early testers.
Testers would share results and screenshots, and say what lagged. The suggested
leaderboard was "how much tokens they saved".

## Decision

1. **`bitroot report` builds a tester report on the tester's machine.**
   - It holds counts and versions only:
     - repository size and top five languages;
     - index state and the doctor's result;
     - agents connected and days used in the last 14 days;
     - briefings by kind, with median and p90 time;
     - rules by source, agent suggestions by status, and ratings;
     - hook errors by kind.
   - It never holds paths, project or file names, prompts, code, rule text, or anything
     from git config.
   - Hook errors are reported as categories, because a traceback can hold paths.
2. **Nothing is sent.**
   - The report is printed.
   - `--open` opens the public *Tester report* form in `bitroot-ai/bitroot-feedback`,
     with the report filled in through URL parameters.
   - The tester reads it there and decides whether to submit.
   - If the report would make the URL longer than 7,000 characters, only the form opens,
     and the tester pastes the printed report.
3. **The form asks for what counts can't show:**
   - where BitRoot lagged, as checkboxes by stage;
   - what went wrong, step by step;
   - one time it helped;
   - setup and briefing ratings, 1 to 5;
   - the "very disappointed" question from the beta questionnaire;
   - screenshots;
   - consent to be listed on the wall.
4. **`/testers` on the site** explains the four steps and lists what the report includes
   and never includes. It also shows two generated blocks:
   - **The tester wall.** Only testers whose report carries the `wall` label (applied
     by the owner) *and* whose consent box is ticked. Ranked by issues reported
     (bugs and feedback), then by number of reports, then by who came first.
   - **What's lagging.** Counts per stage and averages, from every tester report,
     naming nobody.
5. **The blocks are built when the site is built.**
   - `scripts/build_testers.py` reads the issues with `gh` and rewrites the page
     between `<!-- testers:… -->` markers.
   - The site's CSP allows no requests to GitHub from the browser, and we keep it that way.
   - Run the script before each deploy. `--check` reports whether the page is out of date.
6. **The wall does not rank by tokens saved.**
   - BitRoot cannot measure tokens saved for one user's setup. That needs the same
     task run with and without it.
   - In our own evaluations BitRoot saved input tokens in one condition and added them
     in others (`docs/benchmarks/`).
   - A per-user number would be a guess presented as a result. Issues reported is
     real, checkable, and is what we need most.
7. **Name, workplace, role, team size and a one-liner are optional and not checked.**
   - The form asks for them in one short block, after the questions that matter most.
   - Nothing is verified: no sign-up, email or second step. Each extra step loses
     testers, and the report itself is the evidence, not the name.
   - For wall testers, the page shows the name and workplace next to the handle, a
     "Tried at" list of workplaces, and their one-liners as quotes (cut at 280
     characters). The page says these are as testers gave them.
8. **The home page carries the call to action and a preview of the wall.**
   - The hero's announcement pill, "Early testers wanted", jumps to a section right after the hero:
     the pitch, three steps, "Become an early tester", and the top five of the wall.
     Until five testers are listed, the remaining places show as open.
   - Amended 2026-12-15: until the first tester is listed, the preview is left out
     and the pitch takes the full width, because an empty wall reads as nobody uses
     BitRoot. The pill now asks visitors to try it rather than pointing to the wall.
   - `scripts/build_testers.py` fills that preview too, so it updates with each deploy.
   - Every page's navigation and footer has a *Testers* link, and the install section
     ends with `bitroot report --open`.

## Consequences

- `bitroot report` and the form replace the day-7 history one-liner in
  `docs/beta/RECRUITMENT.md`. The interview questionnaire stays, for the testers we
  talk to.
- The report is only as complete as what BitRoot records. It cannot say whether a
  briefing helped; the form's free-text answers and the interviews have to.
- Testers need BitRoot 0.1.0b6 or later for `bitroot report`. The page says so, and
  points older versions at the form directly.
- The wall only updates when the site is deployed.
- Removing a tester means removing the `wall` label, or the tester unticking the
  box. Either works at the next deploy.
- Issues are public: testers are told not to paste code or rules, and to blur
  screenshots.
