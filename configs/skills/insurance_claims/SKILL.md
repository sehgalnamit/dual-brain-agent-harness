---
name: insurance_claims
description: Use when triaging P&C or health insurance claims -- auto-approving or denying routine claims, flagging fraud indicators, and escalating ambiguous coverage or high-value claims to a senior adjuster.
domain_config: configs/domain_insurance_claims.yaml
---

# Insurance Claims Triage Skill

This skill packages the `insurance_claims` domain adapter
(`configs/domain_insurance_claims.yaml`) as an Agent Skill: the harness
preloads only the `name`/`description` above for every installed skill
(Level 1, ~100 tokens), reads this body only once a query is routed to this
skill (Level 2), and reads `reference.md` only if a fraud-related term
shows up in the query (Level 3) -- see `src/context/skill_loader.py` for the
loader and `AgentHarness.from_skill` in `src/harness/orchestrator.py` for how
it's wired into a request.

## When this skill applies

- The request is about filing, triaging, approving, denying, or escalating
  an insurance claim.
- The request mentions a claim amount, a policy, a claimant, or a fraud
  score.

## What it does

1. Routes routine claims (small amount, low fraud score, active policy)
   through System 1 deterministic rules -- auto-approve or auto-deny with no
   model call.
2. Escalates ambiguous-coverage, medium/high-fraud-score, or high-value
   claims to System 2 for a drafted adjuster recommendation.
3. Enforces RBAC (`claims_adjuster` vs. `senior_adjuster`) and the KB
   deprecation filter on any cited policy wording or rate table.

See `reference.md` (bundled alongside this file) for the fraud-indicator
reference guide -- it is only loaded into context when the query itself
mentions fraud, suspicious, or inconsistent, keeping this skill's core
footprint small for the common case (a routine, non-fraud claim).
