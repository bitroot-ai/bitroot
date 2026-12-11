# ADR 0069: Testers sign in by email link and agree to terms before reporting

- **Status:** Accepted; sign-in replaced by ADR 0070
- **Date:** 2026-12-09

## Context

The tester form (ADR 0054) took anonymous notes. The owner wants to know who each tester
is, and testers to agree to terms first. The wall was rebuilt only on deploy, so new
reports did not show.

## Decision

- **Sign-in by email link** (owner's choice over GitHub sign-in or no sign-in):
  `/api/signin` emails a link through Resend, valid 15 minutes; `/api/verify` turns it
  into a 30-day HttpOnly cookie. Both are HMAC-signed tokens (`SESSION_SECRET`): no
  database.
- **Terms**: `/terms` (version 2026-12-09). Agreeing is required to get a link; the
  version is carried in the session and printed on each report.
- **Reports** (`/api/note`) need a session. The public issue shows the tester's name
  and the terms version, never the email; the email goes privately to `ADMIN_EMAIL`
  with the issue link. New fields: type (bug, confusing, worked well, idea), steps,
  expected, actual, error output, severity, system, version. The headings the wall
  builder reads are kept.
- **Live wall**: `/api/wall` reads the tracker (cached 1 minute) and the page renders
  it, falling back to the deployed copy. Issues labelled `not-a-report` (tests, spam)
  are left out of both.

## Consequences

Every report has a known sender, at the cost of one email round trip; some testers will
drop off there. The site needs `SESSION_SECRET`, `RESEND_API_KEY`, `MAIL_FROM` on a
domain verified in Resend, and `ADMIN_EMAIL`; without them sign-in answers "not
switched on yet". The terms are a plain-language draft, not reviewed by a lawyer.
