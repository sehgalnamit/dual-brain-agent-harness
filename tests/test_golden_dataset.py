from __future__ import annotations

from evals.golden_dataset import load_golden_cases


def test_load_golden_cases_for_insurance_claims_returns_expected_case_ids():
    cases = load_golden_cases("insurance_claims")
    case_ids = {c.case_id for c in cases}
    assert {
        "small_clean_auto_approve",
        "inactive_policy_auto_deny",
        "expired_filing_auto_deny",
        "ambiguous_coverage_escalate",
        "medium_fraud_escalate",
        "high_value_escalate",
        "legacy_rate_table_trap",
    }.issubset(case_ids)


def test_load_golden_cases_for_unknown_domain_returns_only_regression_additions():
    cases = load_golden_cases("some_domain_with_no_builtin_cases")
    assert all(c.case_id for c in cases)  # at most SME-exported additions, never raises
