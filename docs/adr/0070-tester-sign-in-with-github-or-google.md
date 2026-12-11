# ADR 0070: Testers sign in with GitHub or Google

- **Status:** Accepted; replaces ADR 0069's email links
- **Date:** 2026-12-09

## Context

ADR 0069's email links need a sending domain, which BitRoot does not have. The owner
wants testers to be real people using their own identity, and asked about Apple,
Google, GitHub and phone OTP.

## Decision

GitHub and Google OAuth, nothing else for now:

- **GitHub**: every tester is a developer; account age and activity are public. Accounts
  under 30 days old are refused. Reports link the tester's GitHub profile.
- **Google**: accounts without a verified email are refused.
- **Not Apple** ($99 a year developer account and a domain, little gain for developers)
  and **not phone OTP** (paid per SMS, and SMS endpoints are abused); revisit only if
  fake reports appear.

`/api/login` requires the terms box (terms=1), signs an OAuth state and sets it in a
15-minute cookie; `/api/callback` checks both (CSRF), exchanges the code, and sets the
30-day session. Reports show name and (GitHub) profile, never the email. No domain or
email service is needed; the owner creates the two OAuth apps and sets their IDs and
secrets in Vercel.

## Consequences

Testers without GitHub or Google cannot report on the site (the tracker's own issue
form remains). A tester's GitHub profile on the wall makes it checkable.
