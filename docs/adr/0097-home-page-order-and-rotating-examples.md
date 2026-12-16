# 0097 Home page: story order, a closed demo panel, and rotating hero examples

Date: 2026-12-15
Status: accepted

## Context

The owner pointed at the `bitroot changes` demo panel, which ran off the bottom of its
frame (it was built to bleed into the next section), with an awkward gap before the next
heading. They liked the three-step hero card and asked that it show different examples,
and asked for a better home page.

## Decision

1. **The demo panel closes inside its frame** with padding at the bottom, a fully rounded
   terminal, and section heads whose heading and paragraph start on the same line.
2. **The hero card rotates four example tasks** (a shipping fee, a daily flashcard count,
   login rate limiting, renaming a database column), each with its own rules: one to three
   apply out of 48. The caption says these are example tasks.
3. **The page tells its story in order:** hero, the problem, "say it once", what your agent
   hears, what we have measured, then the `bitroot changes` demo (still being improved),
   how it works, agents, testers and install. Measured results now come before the
   features still being built. Section backgrounds alternate in that order.
