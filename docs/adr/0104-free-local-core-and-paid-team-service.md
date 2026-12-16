# ADR 0104: Keep the local tool free and charge only for a team service

- **Status:** Accepted as a plan. Nothing is built or sold yet; see
  `docs/PRICING_PLAN.md` for the gates that must pass first.
- **Date:** 2026-12-16

## Context

BitRoot is MIT-licensed (ADR 0055) and runs on one developer's machine with no model
call and no server. The owner asked what a paid version should offer, to whom, how,
at what price, and how to stop it being bypassed.

Two facts shape the answer. First, only team rules are measured as working
(`docs/SCORECARD.md`); capture, the priority gap, is still being built (ADR 0103), and
the tester wall has no entries yet. Second, any licence check inside an MIT client can
be removed by editing one line, so a paywall in the local tool would cost trust and
protect nothing.

## Decision

1. **Everything that runs on one machine stays free and MIT**: indexing, rules,
   memory, briefings, `changes`, `savings`, every agent adapter. No feature limits,
   no licence check, no phone-home in the free tool.
2. **Paid tiers are a hosted service that needs a team or a server**: rule and memory
   sync across a team's machines, team-wide sharing of what capture learns, a team
   dashboard of measured results, a pull-request check, and for enterprises a
   self-hosted server, SSO, roles, audit log, enforced policy rules and support.
3. **The gate lives on the server.** Paid features need an account, a seat and a
   token; seats are enforced server-side. Self-hosted enterprise builds get signed,
   offline-checked licence files that keep honest customers honest; the contract and
   support are what they pay for. The paid server code is closed and never enters
   this repo or the public copy.
4. **Per-seat pricing, not usage pricing**, so teams are never pushed to brief less.
   Starting points: Team about $15 per developer per month ($12 yearly, three-seat
   minimum); Enterprise custom from about $10k a year; free for open-source
   maintainers and students. Prices are tested with design partners before launch.
5. **No charging before the gates** in `docs/PRICING_PLAN.md`: teams using the free
   tool, capture measured as working, and design partners' results recorded.
6. **Sell only measured numbers.** Marketing for paid tiers follows the same rule as
   the site (`docs/CLAIMS.md`): no claim beyond what a benchmark or a customer's own
   `bitroot savings` shows.

## Consequences

- The open tool keeps its "local, no account" promise; nothing already shipped moves
  behind a paywall.
- Paid work depends on capture working, which keeps effort on the priority gap.
- A server, accounts, billing and data-handling obligations arrive with the first
  paid tier; they need their own ADRs (data model, tenancy, retention) before building.
- Anyone can fork the client and run their own sync. That is accepted: the product
  sold is the hosted, supported service.
