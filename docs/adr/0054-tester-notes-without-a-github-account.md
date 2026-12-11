# ADR 0054: Tester notes without a GitHub account

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

The one-minute form on `/testers` opened a prefilled GitHub issue, so a tester needed
a GitHub account and a second press of Submit. The owner asked for the form to work
without an account. The site is static, so that needs something on a server.

## Decision

1. **A Vercel function, `site/api/note.mjs`, files each note as an issue** in the
   public `bitroot-ai/bitroot-feedback`, labelled `tester-report` and `web-note`.
   The body uses the same headings as the quick-note form, so the wall and the
   "what's lagging" counts (ADR 0052) read it unchanged.
2. **The token is the owner's**, a fine-grained GitHub token limited to that one
   repository with Issues read and write. It is stored only as the Vercel environment
   variable `FEEDBACK_TOKEN`. Without it the function answers "not switched on yet".
3. **Nothing is stored by the site.** No database, cookies or IP addresses are kept.
   The note goes to GitHub and the tester gets its link. The page says notes are public.
4. **Input is bounded and made inert:**
   - the stage and agent must be one of the listed values;
   - text is cut at 4,000 characters, and names at 80;
   - `<` and `>` are escaped, and @-mentions are broken so nobody is pinged;
   - lines that start like a heading or a tick box are escaped, so a note cannot fake
     another section, such as consent to the wall;
   - a hidden honeypot field drops bots;
   - at most 5 notes a minute come from one address per warm instance (best effort,
     not stored).
5. **On the wall, a web note is listed by the name given, with no GitHub link**,
   because its author on GitHub is the token's owner. A web note with no name is
   counted but not listed.

## Consequences

- Anyone can send a note in one step. Spam can reach the tracker. The limits above
  slow it down; if it becomes a problem, add a CAPTCHA-free check such as a time
  trap, or close the endpoint.
- Screenshots cannot be attached from the site; testers with an account can add them
  on GitHub.
- `scripts/test_note_api.mjs` (run with `node`) checks the method, missing token,
  validation, honeypot, escaping and rate limit with GitHub mocked out.
