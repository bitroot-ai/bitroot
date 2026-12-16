# External validation program

Seven days of real use by at least five developers we did not recruit from the team.
Builds on `docs/beta/RECRUITMENT.md` (interview, messages, day-7 questionnaire,
repeat-usage measurement, willingness to pay) and `docs/beta/OUTREACH_POSTS.md`; this
doc does not replace them, it sets the protocol and the bar.

## Who

Each tester must have a **real repository they work in that week** and use one of the
supported agents (Claude Code, Codex, Gemini CLI, Copilot CLI, Cursor; Windsurf and
OpenCode via MCP only).

| Profile | Why | Aim |
|---|---|---|
| Backend / full-stack developer on a team repo with conventions | main use: team rules | 2 |
| Independent builder, solo, agent-heavy | daily volume, memory across sessions | 1–2 |
| Open-source maintainer with review history | rules from CLAUDE.md/ADRs, review-comment learning | 1 |
| AI-agent / tooling developer | critical of claims, finds integration bugs | 1 |

Excluded: friends who would not use it otherwise, anyone paid to use it, anyone who
saw the code being built. Mixed agents wanted: at least one non-Claude-Code tester.

## Recruitment

Channels in `RECRUITMENT.md` ("Where to find them"): dev.to replies, Claude Code and
agent communities (owner posts Reddit), directories, GitHub users who opened issues on
agent tools. Owner sends; Show HN / Product Hunt only by owner decision.

**Outreach message (under 110 words):**

> Hi {name}, I build BitRoot, a local engineering memory for coding agents: it indexes
> your repo, keeps your team's rules with their source, and briefs {agent} with the ones
> each task needs. It runs entirely on your machine.
>
> I'm looking for five developers to use it for a week on a real project and tell me
> where it fails. Honest results so far: agents broke 24% of checked rules with no help
> and 4–5% with BitRoot on our tasks, but it costs more tokens than no rules and its
> code pointers are weak. That's what I need you to test.
>
> Setup is one line and ten minutes. Interested?

## Onboarding (one page, no internals)

The page testers get: `docs/beta/TESTER_QUICKSTART.md`.

1. **What it does** (3 sentences + the limitations box below).
2. **Install:** `curl -fsSL https://bitroot-delta.vercel.app/install.sh | sh -s <agent>`.
3. **Connect:** `bitroot setup` in the repo (indexes, imports rules, installs the hook).
4. **Check:** `bitroot doctor`; then ask the agent a normal task and look for the
   BitRoot briefing in the first reply's context.
5. **Teach it:** say a rule once in a prompt ("we never call the DB from views");
   approve suggestions with `bitroot memory suggestions` / `approve`.
6. **Next day:** start a new session; the rule should be there.
7. **Report:** `bitroot feedback` prints the form link and version lines; `bitroot report`
   shows what BitRoot did, locally.

**Limitations box (must be on the page):** code pointers are often wrong; BitRoot adds
input tokens compared with no rules; handover and reminders are off by default; nothing
is sent anywhere except by commands that say so.

## Seven-day protocol

No scripted tasks: testers do their normal work. We ask only for small, real actions.

| Day | Ask | We learn |
|---|---|---|
| 1 | Install, setup, one real task. Report anything that confused you. | install friction, time to first briefing |
| 2 | Work as usual. If the agent breaks a rule you care about, say the rule in a prompt. | capture of stated rules |
| 3 | Look at `bitroot memory suggestions` once; approve or reject. | suggestion quality, noise |
| 4 | Work as usual. Note one briefing that was useful or useless. | briefing precision |
| 5 | Before a risky change, run `bitroot changes` (or ask the agent). | impact usefulness |
| 6 | Work as usual. Nothing asked. | voluntary use |
| 7 | Day-7 questionnaire (RECRUITMENT.md) + `bitroot report` output. 20-min call optional. | usefulness, repeat use, WTP |

Usage counts come from `bitroot report` (local, shared by the tester), not telemetry.

## Feedback template (issue form in bitroot-ai/bitroot-feedback)

```
Version (bitroot --version):        Agent + version:
OS:                                  Repo size / languages:
Day:                                 Category: install | confusing | wrong briefing |
                                     wrong pointer | wrong memory | missed memory |
                                     agent integration | tokens | speed | other
What you did:
What you expected:
What happened:
Severity for you: blocked me | annoyed me | minor
Would you keep using it today? yes / not yet / no — why:
```

Day-7 adds: hours of agent use this week; days BitRoot was active (`bitroot report`);
best and worst moment; tokens noticed (more/less/same/didn't look); would you pay
(RECRUITMENT.md refundable pre-payment ask).

## Success criteria (Phase 2 passes when all hold)

1. **≥ 5 external testers completed 7 days** on real repos; ≥ 1 not on Claude Code.
2. **≥ 4 of 5 reached a first briefing** without help beyond the quickstart.
3. **Voluntary repeat use:** ≥ 3 of 5 had BitRoot active on ≥ 4 of 7 days, and ≥ 2 still
   active the week after (asked, verified by their `bitroot report`).
4. **Learning seen in the wild:** ≥ 3 testers approved ≥ 1 memory, and ≥ 1 reported a
   later session using it.
5. **No unresolved trust bug:** every "wrong/empty answer" report triaged; any high
   severity fixed or documented before Phase 3.
6. **≥ 1 refundable pre-payment** or a recorded "no" from all five with reasons (either
   is evidence; zero asks is not).

Not counted: stars, downloads, site visits, signups that never installed.
