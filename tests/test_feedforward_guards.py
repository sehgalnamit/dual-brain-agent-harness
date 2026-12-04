from __future__ import annotations

import pytest

from src.harness.feedforward_guards import FeedforwardGuards, RBACViolation, SchemaViolation


def test_check_rbac_allows_permitted_tool(domain_config):
    guards = FeedforwardGuards(domain_config)
    guards.check_rbac("claims_adjuster", "lookup_policy")  # should not raise


def test_check_rbac_denies_tool_not_in_role_allow_list(domain_config):
    guards = FeedforwardGuards(domain_config)
    with pytest.raises(RBACViolation):
        guards.check_rbac("claims_adjuster", "approve_payout")


def test_check_rbac_denies_unknown_role_fail_closed(domain_config):
    guards = FeedforwardGuards(domain_config)
    with pytest.raises(RBACViolation):
        guards.check_rbac("intern_with_no_entry", "lookup_policy")


def test_senior_adjuster_has_broader_tool_access(domain_config):
    guards = FeedforwardGuards(domain_config)
    guards.check_rbac("senior_adjuster", "approve_payout")  # should not raise


def test_validate_schema_raises_on_missing_field(domain_config):
    guards = FeedforwardGuards(domain_config)
    with pytest.raises(SchemaViolation, match="missing required field"):
        guards.validate_schema({"a": 1}, {"a": int, "b": str})


def test_validate_schema_raises_on_wrong_type(domain_config):
    guards = FeedforwardGuards(domain_config)
    with pytest.raises(SchemaViolation, match="wrong type"):
        guards.validate_schema({"a": "not an int"}, {"a": int})


def test_validate_schema_passes_for_valid_payload(domain_config):
    guards = FeedforwardGuards(domain_config)
    guards.validate_schema({"a": 1, "b": "ok"}, {"a": int, "b": str})  # should not raise


def test_enforce_runs_rbac_then_schema(domain_config):
    guards = FeedforwardGuards(domain_config)
    guards.enforce("claims_adjuster", "lookup_policy", {"policy_id": "P-1"}, {"policy_id": str})
    with pytest.raises(RBACViolation):
        guards.enforce("claims_adjuster", "approve_payout", {"policy_id": "P-1"}, {"policy_id": str})
