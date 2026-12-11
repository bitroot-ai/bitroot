# Outreach posts for early testers

Drafts for recruiting testers to https://bitroot-delta.vercel.app/testers. Edit them in
your own voice before posting. Every claim stays inside ADR 0050, decision 2:
- the ~300-rule result, for Claude Code on two repositories;
- that it did no better with 10 rules;
- that all results, including failures, are on the website.

Never say BitRoot keeps agents to rules *better* than a rules file, or that it saves
tokens in general. Claude Code is the tested agent; the others are connected, not
measured.

Links:
- Site: https://bitroot-delta.vercel.app
- Testers: https://bitroot-delta.vercel.app/testers
- Results: https://bitroot-delta.vercel.app/benchmarks

---

## X / Bluesky (thread, 4 posts)

**1/**
Your CLAUDE.md keeps growing. 300 rules in, every prompt pays for all of them.

I built BitRoot: it imports those rules and briefs your coding agent with only the
ones that apply to the code it's touching. Runs locally. No account.

Looking for 10 founding testers. 🧵

**2/**
What we measured: 288 runs of Claude Code on two real repos with ~300 imported rules.

With BitRoot's briefing it broke no more rules than with the full CLAUDE.md (7% vs 8%),
and read 46% fewer input tokens.

With 10 rules it did no better. That's on the site too.

**3/**
Install is one paste. It asks for your project folder, picks up your agent, and sets
it up:

curl -LsSf https://bitroot-delta.vercel.app/install.sh | sh

macOS and Linux. Works with Claude Code, Codex, Cursor, Gemini CLI, Copilot, Windsurf
and OpenCode (Claude Code is the one we've tested most).

**4/**
Try it on your repo. When something gets in the way, tell us in a one-minute form, no
account needed. Testers who want it go on the wall.

https://bitroot-delta.vercel.app/testers

---

## LinkedIn

I'm looking for 10 developers to test something on their own code.

Teams that use AI coding agents write their conventions into files like CLAUDE.md and
AGENTS.md. Those files grow, and the agent reads all of them on every task.

BitRoot is a local tool that imports those rules, indexes your repository, and briefs
the agent with the rules and code that apply to the task in front of it. It runs on
your machine, with no account and nothing uploaded.

What we've measured so far: in 288 runs on two real repositories with about 300 rules,
Claude Code broke no more of them with BitRoot's briefing than with the full rules
file, and used 46% fewer input tokens. With only 10 rules it did no better, and we
publish that too.

What I'd like from you: install it (one command), use it on a real task, and tell me
what got in the way. There's a one-minute form, and no account is needed.

If your team has a long CLAUDE.md or AGENTS.md, you're exactly who I'd like to hear
from.

https://bitroot-delta.vercel.app/testers

---

## Reddit (r/ClaudeAI, r/ClaudeCode, r/ChatGPTCoding)

Check each subreddit's rules on self-promotion first; some want a flair or a weekly
thread.

**Title:** Does a 300-rule CLAUDE.md need to be read on every prompt? Looking for
testers for a local tool that briefs only the relevant rules

**Body:**

I've been working on BitRoot, a local tool for teams whose CLAUDE.md / AGENTS.md has
grown long. It imports those rules, indexes the repo (Python, TypeScript, JavaScript,
Go), and before each prompt briefs Claude Code with the rules and code that apply.
MCP server plus a prompt hook. Everything stays on your machine.

Results so far, including what didn't work:

- 288 runs, Claude Code, two real repos, ~300 rules imported from CLAUDE.md: 7% of
  checked rules broken with BitRoot's briefing vs 8% with the full CLAUDE.md, and 46%
  fewer input tokens.
- With 10 rules it was not shown to keep up with a rules file.
- An earlier version did clearly worse than a rules file (22% vs 3%); that result is
  published too, along with what we changed.

Write-up: https://bitroot-delta.vercel.app/benchmarks

What I'm after: people with a long rules file willing to try it on their repo and tell
me where it breaks. Install is one command, and it walks you through setup:

    curl -LsSf https://bitroot-delta.vercel.app/install.sh | sh

Feedback is a one-minute form, no account needed:
https://bitroot-delta.vercel.app/testers

Happy to answer anything about how it works or how we measured.

---

## Hacker News (Show HN)

Post on a weekday morning, US time. Stay in the thread for the first few hours to answer.

**Title:** Show HN: BitRoot – brief coding agents with the rules that apply, not the whole CLAUDE.md

**URL:** https://bitroot-delta.vercel.app

**First comment:**

Hi HN. BitRoot is a local tool for teams that keep conventions for AI coding agents in
CLAUDE.md, AGENTS.md or ADRs. It indexes the repository (tree-sitter, for Python,
TypeScript, JavaScript and Go), imports those rules anchored to the files they name,
and briefs the agent before each task with the rules and code that apply. It speaks
MCP and adds a prompt hook for Claude Code and Codex. There's no model in the core:
retrieval is deterministic, and nothing leaves your machine.

We've tried to measure it honestly. The first real-code test failed: Claude Code broke
22% of checked rules with BitRoot's briefing against 3% with the rules in CLAUDE.md.
After we changed how briefings carry the rules that apply to every change, a
pre-registered second test (288 runs, two repositories, new tasks) found it no worse
than the rules file at about 300 rules, 7% against 8%, with 46% fewer input tokens.
With 10 rules it was not shown to keep up. All of it is at /benchmarks, with the raw rows.

It's early and I'm looking for testers with long rules files. Install is one command,
and there's a one-minute feedback form at /testers that needs no account. I'd most like
to hear where it gets in the way.

---

## Direct message (to someone you know)

Hey {name}, quick ask. I've been building a tool for teams with long CLAUDE.md /
AGENTS.md files. It briefs the coding agent with just the rules that apply to the
task, all local. In our tests at ~300 rules it held up as well as the full file with
about half the input tokens. Would you try it on one of your repos and tell me what
breaks? One command to install, one-minute form after:
https://bitroot-delta.vercel.app/testers
