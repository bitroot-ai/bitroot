# 0073 File tester reports as a GitHub App

Date: 2026-12-09
Status: accepted

## Context

The site filed every tester report with `FEEDBACK_TOKEN`, a personal token, so GitHub
showed each issue as opened by the owner's account, guest reports included. Anyone
browsing the tracker could read that as the founder filing his own reports.

## Decision

A private GitHub App, "BitRoot Reports" (app 6137662), installed on
`bitroot-ai/bitroot-feedback` only, with issues read and write. `api/_lib/github.mjs`
signs a short JWT with the app's key and swaps it for an installation token, cached
until it expires; `note`, `wall` and `mine` use it. Issues now show as opened by
`bitroot-reports[bot]`. Titles carry the tester's name and "(guest)" where it applies,
e.g. "Bug from Asha (guest): …", so the list shows who reported each one.

Environment: GH_APP_ID, GH_APP_INSTALLATION_ID, GH_APP_PRIVATE_KEY. If they are
missing or the token request fails, the site falls back to FEEDBACK_TOKEN, which can be
removed once the app is confirmed working.
