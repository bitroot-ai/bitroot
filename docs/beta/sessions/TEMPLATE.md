# Tester: {code, e.g. T-01}

Copy this file to `T-01.md`, `T-02.md`, and so on. Use the same code as the
interview where there was one (I-03 becomes T-03). Names and contact details stay in
the private tracker (outside the repository), and only with permission.

The session follows "First-time-user test" in `../EXTERNAL_BETA_READINESS.md`. The
day-7 questions are in `../RECRUITMENT.md`. Do not help unless the tester has been
stuck for 3 minutes, and log every time you do.

- **Interview:** I-__ (story in one line):
- **Agent and version:** Claude Code / Codex, `claude --version` or `codex --version`:
- **OS:**
- **Repository:** language, files (`git ls-files | wc -l`), monorepo?
- **Rules file before:** CLAUDE.md / AGENTS.md / other / none; lines:

## Day 0: observed session (45 min)

| Step | Start | Minutes | Unaided? | What happened (their words where possible) |
|---|---|---|---|---|
| 1. Cold start: website to working install | | | | |
| 2. `bitroot setup` in their repository | | | | |
| 3. First real task with the agent | | | | |
| 4. Record one rule, then a task that should trigger it | | | | |
| 5. `bitroot changes` on the agent's edit | | | | |
| 6. Debrief | | | | |

- **`bitroot --version`:**
- **Setup output:** rules imported (count, from which files), errors:
- **Minutes to the first working briefing:** ___ (pass: 15 or less, unaided)
- **Briefing on the first task:** was any of it right for the task? wrong? (their words)
- **Did the recorded rule reach the briefing?** yes / no
- **`bitroot changes`:** "Would this have changed what you checked before merging?"
- **Times we helped:** count, and what each was about:
- **Bugs:** one line each, with a link to the issue in bitroot-feedback:

## Days 1–7: unobserved

- Day 3 reminder sent (how to report a problem, `bitroot feedback`): date
- Problems reported in the meantime: links

## Day 7: check-in (20 min)

Usage counts. The tester runs `bitroot report --open` and submits the *Tester report*
(link it here), plus, for the per-day breakdown, the command in `../RECRUITMENT.md`
("Measuring repeat usage"), pasted below. Both hold counts only.

- **Tester report:** link

```text

```

- **Days with briefings, of the 5 working days after day 0:** ___ (repeat user: 3 or more)
- **Hook still installed?** yes / no
- **Rules recorded or approved after day 0** (`bitroot memory list`): count

Questionnaire (`../RECRUITMENT.md`, "Feedback questionnaire"). Answer, then an example
for any rating below 3 or above 4.

| # | Question | Answer | Example |
|---|---|---|---|
| 1 | Noticed the briefing | | |
| 2 | Relevant when read (1–5) | | |
| 3 | One time it helped, or was wrong | | |
| 4 | Agent followed a rule it used to break | | |
| 5 | Added or approved rules; if not, why | | |
| 6 | Slowed them down (1–5) | | |
| 7 | Anything broke or hung | | |
| 8 | Keep it installed next week | | |
| 9 | **How disappointed without it** (very / somewhat / not) | | |
| 10 | Who else should try it | | |

Willingness to pay (`../RECRUITMENT.md`, "Assessing willingness to pay"): exact words.

## After the check-in (fill in within an hour)

- **Passed the 15-minute bar unaided?** yes / no
- **Repeat user (3 of 5 days)?** yes / no
- **"Very disappointed"?** yes / no
- **Surprises** (anything that contradicts what we assumed):
