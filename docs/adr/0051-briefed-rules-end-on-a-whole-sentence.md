# ADR 0051: Briefed rules end on a whole sentence and name where the rest is

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

The hook's briefing and the MCP server's rule notes cut every rule body at 239
characters and added "…". The cut fell wherever the count ended, often mid-word.

When 0.1.0b4 was re-checked on excalidraw for the beta (`docs/beta/EXTERNAL_BETA_READINESS.md`,
optional fix 5), 7 of its 13 imported sections ran past the limit. One of them was the
workflow rule, which broke off at "Use `pnpm …". A cut like that can change a rule's
meaning, and the agent is not told where the rest is.

## Decision

1. **One function shortens rule bodies for agents:** `rule_body` in
   `domain/memory.py`. It is used by the hook's briefing and by the MCP server.
2. **A long body ends at the last sentence or list item that fits in 240
   characters.**
   - A sentence ends at `.`, `!` or `?`. Numbered-item markers ("1.") and "e.g.",
     "i.e.", "vs.", "cf." and "etc." do not end one.
   - A list item starts at "- ", "* ", "• ", "1. " or "1) ".
   - A cut point counts only if it keeps at least 40% of the limit.
   - If the first sentence runs past the limit, it is kept whole when it ends within
     120 more characters.
   - Only when neither is possible is the body cut at a word, with "…".
3. **A shortened imported rule names the file that holds the rest**, for example
   "(more in CLAUDE.md)" or "(more in docs/adr/0007-search.md)". The agent can read
   that file. Other shortened rules end with " …".
4. The briefing's overall size limit (2,500 characters) and the way it falls back to
   titles are unchanged.

## Results

`docs/benchmarks/rule-body-cuts.txt`; tests in `tests/test_rule_body.py` and
`tests/test_hook.py`.

| Rule set | Rules over 240 characters | Before: cut mid-word | After: ends on a sentence or item | Median length, before → after |
|---|---|---|---|---|
| excalidraw, imported (13) | 7 | 3 of 7 | 7 of 7 | 240 → 247 |
| Evaluation rules, both repositories (600) | 2 | 2 of 2 | 2 of 2 | 240 → 231 |

The longest shortened body is 347 characters, pointer included. Bodies under 240
characters are unchanged.

## Consequences

- A shortened rule can be up to about 120 characters longer than before, so a little
  less fits in the 2,500-character briefing. In the briefing, a rule that does not fit
  in full is still given by title.
- Unlike recall, the change in briefing content is not measured with agents. It
  affects only rules over 240 characters: 2 of the 600 rules in the second evaluation.
- Released in 0.1.0b5 on 2026-12-08 (`b17c816`). A fresh install from the live site
  reports 0.1.0b5.
