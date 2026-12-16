# Pricing plan

Status: plan only (ADR 0104). Nothing here is built or for sale. Prices are starting
points to test with design partners.

## Principle

Anything that runs on one developer's machine is free and MIT. Money comes from what
needs a server or a team. A paywall in an MIT client protects nothing and costs trust,
so the gate is the server.

## Tiers

| | Free | Team | Enterprise |
|---|---|---|---|
| Who | Solo developers, open source, students | Teams of 3–50 using one or more agents | Larger organisations |
| Indexing, rules, memory, briefings, `changes`, `savings`, all agents | Yes | Yes | Yes |
| Rules and memory synced across the team's machines | | Yes | Yes |
| What capture learns on one machine reaches the team | | Yes | Yes |
| Team dashboard: rules briefed and kept, tokens saved, per repo | | Yes | Yes |
| Pull-request check: what a change affects, which rules apply | | Yes | Yes |
| Self-hosted server, data stays in their environment | | | Yes |
| SSO/SAML, roles, audit log of rule changes | | | Yes |
| Policy rules a developer cannot override locally | | | Yes |
| Support contract | | | Yes |
| Price | Free | ~$15 per developer per month, ~$12 yearly, 3-seat minimum | Custom, from ~$10k a year |

Per seat, not per use: a usage meter would push teams to brief less, which hurts
accuracy. Open-source maintainers and students get Team free.

## Who to sell to, in order

1. **Solo developers, free.** They become testers, proof and word of mouth.
2. **Teams of 3–50 using several agents.** Their pain is that each person and agent
   follows different rules; that is the part measured as working.
3. **Enterprise, later.** Long sales and compliance work; not before Team is proven.

## How to offer it

- **Design partners first:** 5–10 teams get Team free for about three months in
  return for feedback and a case study with their measured numbers.
- **No upsell prompts in the CLI.** One line on the site and a `bitroot team` command
  that explains the tier and links to it.
- **Only measured claims**, from benchmarks or the team's own `bitroot savings`
  (`docs/CLAIMS.md`).

## Keeping paid features paid

1. Paid features are server-side: no account and seat, nothing to bypass.
2. Seats are enforced on the server; each device is tied to an account, with a device
   limit per seat and detection of one seat used concurrently in many places.
3. Tenant isolation; short-lived, scoped, revocable tokens; rate limits per account;
   no secrets in the client.
4. Self-hosted Enterprise: an Ed25519-signed licence file (seats, expiry) checked
   offline. It stops honest mistakes, not determined forks; the contract, updates and
   support are what customers pay for.
5. The paid server code is closed and stays out of this repo and the public copy
   (`scripts/make_public_copy.py`).
6. No DRM, licence check or phone-home in the free tool.

## Gates before charging

| Gate | Measured by |
|---|---|
| Teams use the free tool | Tester wall entries and reports (ADR 0052) |
| Capture works | ADR 0103's bars in `scripts/real_eval/CAPTURE5_PLAN.md` met |
| Sync is wanted | Design partners keep using the beta after the free period |
| Value is shown | Design partners' measured results recorded in `docs/benchmarks/` |

## Build order

1. Free tool adoption and capture (current priorities).
2. Team sync beta with design partners (own ADRs for data model, tenancy, retention).
3. Accounts, seats, billing; then the dashboard and the pull-request check.
4. Start charging; publish design partners' measured results.
