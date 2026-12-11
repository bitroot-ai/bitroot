# External beta: recruitment and interview kit

For the first 5–10 outside developers. Nothing here has been sent; no one has been
contacted.

Two stages, with different rules (changed 2026-12-07):

- **Problem interviews: start now.** The 20-minute interview below shows no product
  and asks nothing to be installed, so it needs neither the fixes nor the evaluation.
  Use the interview-only message, the notes template in `interviews/TEMPLATE.md`, and
  the tracker, kept outside the repository (`~/Documents/BitRoot-private/beta-interviews/`) because it names people and projects.
- **Hands-on test: after the interviews.** The blockers are resolved as of 0.1.0b4
  (2026-12-08, `EXTERNAL_BETA_READINESS.md`). Invite interviewees whose problem was
  real, once P2.0's bar is met: at least 2 of 5 with a dated, specific story. The
  hands-on message below may use only ADR 0050's narrow claim.

**What the interviews now need to find out.** A 300-rule CLAUDE.md worked well for
Claude Code in our test. So listen for what goes wrong with rules files in practice, if
anything: keeping them current, length and cost, several agents or tools, rules that
differ by part of the code, knowing what the agent was told, or agents suggesting new
rules. If nobody has a rules-file problem worth fixing, that is the finding.

## Who to recruit first

People who will feel the problem BitRoot targets: an AI agent that ignores
or never learns a team's rules.

| Profile | Why | Disqualify if |
|---|---|---|
| Uses Claude Code or Codex most working days on a real codebase | BitRoot's two verified agents | Only uses chat assistants or autocomplete |
| Team of 2–20 with written conventions (CLAUDE.md, AGENTS.md, ADRs, a style guide) or unwritten ones they repeat in review | The rules are the input BitRoot needs | Solo hobby project with no conventions |
| Repository in Python, TypeScript/JavaScript or Go, 200–10,000 files, on macOS or Linux | What is parsed and tested today | Mainly Java, Rust, C#; Windows without WSL |
| Has corrected the same agent mistake more than once | The pain is real and recent | Cannot name one |

Aim for a mix: about half on teams (rules matter more), half solo developers with large
repositories. Include one Codex user, so the second agent gets real use.

## Where to find them

- People you already know, then one hop out (their colleagues). The first five
  should come from here: they will tell you the truth and show up.
- Communities where people already discuss agent workflows: Claude Code and Codex
  user forums or Discords, r/ClaudeAI, r/ChatGPTCoding, Hacker News threads about
  agent rules files. Read and answer first; post only where self-promotion is allowed.
- Public repositories that commit a `CLAUDE.md` or `AGENTS.md` with real rules in
  it. Their maintainers have already done the work BitRoot builds on. Contact them
  through the channel the project invites, never by scraping emails.

## Hands-on message (after the interview; edit to the person; under 130 words)

> Hi {name}. Thanks again for talking about {their story, in their words}.
> I'm building BitRoot. It imports your team's rules from CLAUDE.md, AGENTS.md and
> ADRs, and briefs Claude Code or Codex with the code and rules that apply to each
> task. It runs on your machine: no account, nothing uploaded.
>
> In our tests on two real repositories with about 300 rules, Claude Code broke no more
> rules with BitRoot's briefing than with the whole rules file, at about half the input
> tokens. With 10 rules it did no better. I'd like to know whether it helps on your repo.
> It's a 45-minute setup session, a week of normal use, then a 20-minute check-in.
> Would you try it?

What the message may claim, and nothing more (ADR 0050, decision 2):
- the ~300-rule result as stated above, for Claude Code on two repositories;
- that the small-rule-set result was not shown;
- that the benchmark results, including what failed, are on the website.

Never say BitRoot keeps agents to rules *better* than a rules file. Make no claim for
small rule sets, for other agents, or for rules that name no file. No discount codes
and no "revolutionary".

### Interview-only message (now; under 100 words)

> Hi {name}. I saw {specific thing: your CLAUDE.md, edited N times by M people / your
> post about Y}. I'm researching how teams get coding agents (Claude Code, Codex) to
> follow their conventions, and what happens when they don't.
>
> Could I ask you about it for 20 minutes? I won't pitch anything or ask you to install
> anything: I want to hear how it actually goes for you, including if it's not a
> problem at all. Happy to share what I learn from the other conversations.

Say who you are and that you are building something in this space if asked; do not
hide it. Do not mention BitRoot's features until the last two minutes, and only if
they ask.

## 20-minute interview (before they install)

Goal: learn whether the problem is real for them, before showing anything.

1. **Context (3 min).** What do you build? Which agents, how many hours a week?
2. **Last time (7 min).** "Tell me about the last time an agent did something your
   team wouldn't accept." What was it? How did you notice? What did you do? How long
   did it take? Has it happened again?
3. **Current fixes (5 min).** Do you keep a CLAUDE.md, AGENTS.md or similar? How long
   is it? Who updates it? Does the agent follow it? What do you do when it doesn't?
4. **Stakes (3 min).** If that problem disappeared, what would change for you? Who
   else on your team would care?
5. **Close (2 min).** Willing to try it for a week on that repo? Note the repo's
   language and size.

Listen for: specific stories with dates (real) versus general agreement (polite).
Don't pitch. Don't mention features until the end.

## Hands-on test

Use the observed 45-minute session in `EXTERNAL_BETA_READINESS.md` ("First-time-user
test"), then one unobserved week:

- Day 0: the observed session. They leave with the hook installed and at least one
  rule recorded.
- Days 1–7: normal work, no instructions. Remind once, on day 3, how to report a problem.
- Day 7: 20-minute follow-up: the questionnaire below, plus the usage counts. Ask the
  tester to run `bitroot report --open` (0.1.0b6 or later) and submit the *Tester report*
  form; it carries the counts, their lag areas, ratings and screenshots (ADR 0052).

Keep notes per tester in `sessions/TEMPLATE.md` (copy to `T-01.md`, and so on). Record per tester: install time, setup errors, time to first useful briefing, every
time we had to help, and every bug (with the output of `bitroot doctor` and
`bitroot --version`).

## Feedback questionnaire (day 7)

Ratings 1–5 unless noted. Ask for an example after every rating below 3 or above 4.

1. How often did you notice the briefing? (never / a few times / most tasks)
2. When you read it, how often was it relevant to the task?
3. Name one time it helped, or one time it was wrong or in the way.
4. Did your agent follow a rule it used to break? Which one? (yes / no / not sure)
5. Did you add or approve any rules? If not, why not?
6. Did BitRoot ever slow you or your agent down noticeably?
7. Did anything break, hang or behave unexpectedly?
8. Would you keep it installed next week? (yes / no / unsure, and why)
9. How disappointed would you be if you could no longer use it? (very / somewhat /
   not)
10. Who else should try it?

Q9 is the main signal: "very disappointed" from at least 2 of 5 testers is worth
continuing; none means stop and re-read the interviews.

## Measuring repeat usage (no telemetry)

BitRoot sends nothing anywhere and should stay that way. Every briefing is already
recorded locally (`bitroot history`, with `interface: "hook"` for the prompt hook).
From 0.1.0b6, `bitroot report` gives days used, briefings by kind and their speed, and
rules by source, as counts (ADR 0052). For the per-day breakdown, or on an older
version, ask the tester to run this in their repository and paste the output. It
prints only dates and counts, never their prompts or code:

```bash
bitroot history --json --limit 500 | python3 -c "import json,sys,collections; q=json.load(sys.stdin)['queries']; c=collections.Counter((x['created_at'][:10], x['interface']) for x in q); [print(d, i, n) for (d, i), n in sorted(c.items())]"
```

Count as a repeat user someone with briefings on at least 3 of the 5 working days
after day 0. Also note whether the hook is still installed on day 7, and whether
they recorded or approved any memory after day 0 (`bitroot memory list`).

Limits: this counts briefings, not whether they helped. `bitroot history rate` exists,
but expect few ratings.

## Assessing willingness to pay

Ask only at the day-7 call, after use, never before.

1. "If BitRoot stopped being free tomorrow, what would you do?" (pay / switch to X /
   go back to CLAUDE.md / nothing)
2. "Who would pay for this where you work: you, your team lead, or nobody?"
3. "What would it need to do for your team to pay for it?" Listen for team
   features: shared memory, review of agent suggestions, rules across repositories.
4. For those who said they'd pay: "Would you pre-pay {a specific monthly price per
   developer} for three months now, refundable?" A yes with a card counts. "Sounds
   reasonable" does not.

Record exact words. Do not offer a price before question 4, and do not
negotiate in the call.
