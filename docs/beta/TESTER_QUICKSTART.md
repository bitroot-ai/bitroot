# BitRoot tester quickstart

Thanks for testing. This page is all you need; you don't need to know how BitRoot works
inside. About 10 minutes.

## What it does

BitRoot runs on your machine. It indexes your repository, keeps your team's rules
(from CLAUDE.md, AGENTS.md, ADRs, or what you tell it), and briefs your coding agent
with the rules and code each task needs. When you state a rule once, it can remember
it for later sessions, after you approve it.

## Known limitations (please read)

- **Code pointers are often wrong.** The briefing names files to look at; in our tests
  agents used about 1 in 6. Tell us when they point the wrong way.
- **It adds input tokens** compared with using no rules at all (it is cheaper than a
  large rules file). Tell us if you notice.
- **Some features are off by default** because they aren't measured yet (session
  handover, edit-time reminders). You don't need them.
- **Nothing is sent anywhere.** Your code and memories stay in `~/.bitroot`. Only
  commands that say they use the network do (`bitroot feedback` opens a link).

## 1. Install

Pick your agent (`claude`, `codex`, `cursor`, `gemini`, `copilot`, `windsurf`, `opencode`):

```bash
curl -fsSL https://bitroot-delta.vercel.app/install.sh | sh -s claude
```

It asks before installing `uv` and before changing your agent's settings. No sudo.

## 2. Set up your repository

```bash
cd your-repo
bitroot setup
```

This indexes the code, imports the rules it finds and connects your agent. Then check:

```bash
bitroot doctor
```

All lines should say OK. If not, that's a bug report.

## 3. Use your agent as normal

Start a new agent session in the repo and give it a real task. BitRoot adds a short
briefing to your first prompt: the rules that apply and a few files to start from.
With Claude Code, `bitroot claude` starts a session with BitRoot already on.

## 4. Teach it a rule

If the agent does something your team doesn't allow, say it once in your prompt:
"we never query the database from views". BitRoot turns it into a suggestion. Review
suggestions:

```bash
bitroot memory suggestions
bitroot memory approve <id>     # or: bitroot memory reject <id>
```

Nothing becomes a memory without your approval. Start a new session the next day;
the approved rule should be in its briefing.

## 5. Before a risky change

```bash
bitroot changes
```

It lists what your current edits affect: callers and the tests that reach them.

## 6. Tell us what happened

```bash
bitroot feedback
```

It prints the link to the feedback form and the version lines to paste. Short reports
are welcome: "day 3, pointer went to the wrong file, here's the prompt". On day 7:

```bash
bitroot report --open
```

It prepares a summary of what BitRoot did on your machine for you to check and send.
Nothing is sent unless you send it.

## Remove

```bash
curl -fsSL https://bitroot-delta.vercel.app/install.sh | sh -s -- --remove
```

Your data in `~/.bitroot` is kept; delete that folder to remove it too.
