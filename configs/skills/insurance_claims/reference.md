# Fraud Indicator Reference Guide (Level 3 -- lazily loaded)

This file is only read into context when the active query mentions a
fraud-related term (see `SkillLoader.select_relevant` and the keyword check
in `AgentHarness.handle`). It demonstrates the third level of Agent Skills
progressive disclosure: bundled reference material that stays out of the
prompt entirely for the common, non-fraud case.

## Common fraud indicators (synthetic, for demo purposes only)

- Claim filed immediately after a policy's effective date or shortly before
  a scheduled cancellation.
- Inconsistent or evolving description of the incident across statements.
- Claimant has an unusually high count of prior claims across short
  intervals.
- Requested settlement amount sits just below an automatic-review
  threshold.
- Supporting documentation (photos, receipts) has metadata inconsistent
  with the claimed loss date.

## Escalation guidance

Any two or more indicators above should push `fraud_score` into the
`routing.system2.escalate_when` band in `configs/domain_insurance_claims.yaml`
so the claim is routed to a senior adjuster rather than auto-approved or
auto-denied by System 1.
