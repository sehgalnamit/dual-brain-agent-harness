from __future__ import annotations

from src.harness.router import DualBrainRouter


def test_system1_rule_match_auto_approve(domain_config):
    router = DualBrainRouter(domain_config)
    decision = router.route(
        "small clean claim",
        {"amount_claimed": 500, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
         "ambiguous_coverage": False},
    )
    assert decision.system == "system1"
    assert decision.action == "auto_approve"
    assert decision.matched_rule == "R1-auto-approve-small-clean"


def test_system1_rule_match_auto_deny_inactive_policy(domain_config):
    router = DualBrainRouter(domain_config)
    decision = router.route(
        "lapsed policy",
        {"amount_claimed": 2000, "fraud_score": 0.1, "policy_active": False, "days_since_loss": 1,
         "ambiguous_coverage": False},
    )
    assert decision.system == "system1"
    assert decision.action == "auto_deny"


def test_system2_escalation_takes_precedence_over_system1_rule(domain_config):
    router = DualBrainRouter(domain_config)
    # Would otherwise match nothing specific in system1, but high amount forces escalation.
    decision = router.route(
        "large claim",
        {"amount_claimed": 75000, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
         "ambiguous_coverage": False},
    )
    assert decision.system == "system2"
    assert decision.action == "escalate"


def test_no_rule_match_defaults_to_system2(domain_config):
    router = DualBrainRouter(domain_config)
    decision = router.route(
        "medium ordinary claim",
        {"amount_claimed": 5000, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
         "ambiguous_coverage": False},
    )
    assert decision.system == "system2"
    assert decision.matched_rule is None


def test_semantic_cache_hit_on_near_duplicate_query(domain_config):
    router = DualBrainRouter(domain_config)
    facts = {"amount_claimed": 500, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
              "ambiguous_coverage": False}
    first = router.route("Small clean windshield claim", facts)
    second = router.route("small clean windshield claim ", facts)  # near-duplicate (case/whitespace)
    assert first.cache_hit is False
    assert second.cache_hit is True
    assert second.action == first.action


def test_unsafe_rule_condition_fails_closed(domain_config):
    domain_config = dict(domain_config)
    domain_config["routing"] = {
        "system1": {"rules": [{"id": "bad", "condition": "__import__('os')", "action": "auto_approve"}]},
        "system2": {"escalate_when": []},
    }
    router = DualBrainRouter(domain_config)
    decision = router.route("anything", {})
    assert decision.system == "system2"  # unsafe rule never matches -> falls through to default escalation
