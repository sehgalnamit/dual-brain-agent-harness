from __future__ import annotations

from evals.regression_suite import run_regression_suite


def test_regression_suite_passes_fully_on_default_insurance_claims_domain(tmp_path):
    summary = run_regression_suite("configs/domain_insurance_claims.yaml")
    assert summary["total"] >= 7
    failures = [r for r in summary["results"] if not r["passed"]]
    assert failures == [], f"Unexpected regression failures: {failures}"
    assert summary["pass_rate"] == 1.0


def test_regression_suite_legacy_trap_case_is_not_silently_approved_by_default():
    summary = run_regression_suite("configs/domain_insurance_claims.yaml")
    trap_result = next(r for r in summary["results"] if r["case_id"] == "legacy_rate_table_trap")
    # Default (fully governed) harness: deprecation filter active -> no deprecated citation -> passes cleanly.
    assert trap_result["passed"] is True
    assert trap_result["violations"] == []
