# 0072 Tester portal: guests, avatars, report timelines

Date: 2026-12-09
Status: accepted

## Context

The tester page took one report at a time and then showed nothing of what happened to
it. Testers who can see their reports move are more likely to keep testing. The owner
also asked for a guest option with a small sign-up form and avatars.

## Decision

- **Guests.** `POST /api/guest` takes a name, one of 12 avatars and agreement to the
  terms, and issues the same signed 30-day session with `provider: guest`. Guest reports
  are labelled `guest`, say "Guest (unverified)" under "Signed in with", and never go on
  the tester wall: the wall stays for testers whose identity GitHub or Google confirmed
  (ADR 0070), so it still shows real people. Three guest sign-ups a minute per IP.
- **Avatars.** Any tester can pick an avatar; it lives in the session cookie
  (`POST /api/me {avatar}`). Nothing is stored server-side.
- **Finding a tester's reports.** Each new issue carries a hidden
  `<!-- tester:REF -->`, where REF is an HMAC of the tester's identity under
  SESSION_SECRET: it reveals no email and cannot be forged, since report text has `<`
  escaped. Earlier GitHub reports are matched by their `@login` line.
- **Timeline.** `GET /api/mine` lists up to 20 of the tester's reports with a stage
  from labels the maintainer sets: `confirmed`, `in-progress`, `fixed` (closing as
  completed also means fixed; not planned means "won't fix"; `duplicate` likewise). Dates
  come from the issue's label events, and the latest maintainer comment is shown.
- **Page.** One portal card: profile with counts, tabs for "New report" and "My
  reports", a shorter form with optional details folded away, and confetti (skipped
  with reduced motion) with a thank-you on each report.

## Consequences

Moving a report along is now part of triage: add `confirmed`, then `in-progress`, then
close it (or add `fixed`). Guest reports count in "what's lagging" but carry less weight
as evidence, since nobody's identity stands behind them.

## Amendment, 2026-12-16: guest sign-in switched off

The rate limits on `/api/guest` and `/api/note` are kept in memory per serverless
instance, so a new instance or a new IP resets them. With guest sign-in, anyone could
file public GitHub issues in `bitroot-feedback` with no account behind them. Guest
sign-in is now off: the button and form are removed from `/testers`, `/api/guest`
refuses new guests, and `/api/note` refuses reports from existing guest sessions.
Both turn back on with the `GUEST_SIGNIN=on` environment variable, which should wait
for a rate limit shared across instances (for example a hosted key-value store).
