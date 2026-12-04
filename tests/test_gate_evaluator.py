from __future__ import annotations

from src.finops.gate_evaluator import GateEvaluator
from src.finops.meter import MonthlyPnL

GATES_CONFIG = {
    "g1_business_value": {"min_net_monthly_benefit_usd": 150000},
    "g2_kpi_integrity": {"max_acceptance_rate_without_qa": 0.97, "min_qa_sample_rate": 0.05},
    "g3_reliability": {"max_fallback_rate": 0.35, "min_system1_coverage": 0.65},
    "g4_risk_compliance": {"require_deprecation_filter": True, "require_rbac_enforcement": True},
    "g5_scale_readiness": {"min_regression_pass_rate": 0.95},
}


def _pnl(net_benefit=200000, meets_payback=True):
    return MonthlyPnL(
        monthly_volume=20000,
        avg_handling_minutes=5.5,
        minutes_saved_per_request=2.5,
        gross_labor_capacity_freed_usd=50000,
        realized_cash_savings_usd=32500,
        incremental_contribution_usd=0,
        variable_ai_spend_usd=800,
        fixed_platform_spend_usd=18000,
        net_monthly_benefit_usd=net_benefit,
        cumulative_benefit_by_payback_month_usd=net_benefit * 4,
        payback_target_usd=600000,
        meets_payback_target=meets_payback,
    )


def test_all_gates_pass_with_healthy_metrics():
    evaluator = GateEvaluator(GATES_CONFIG)
    report = evaluator.evaluate(
        pnl=_pnl(net_benefit=200000, meets_payback=True),
        fallback_rate=0.1,
        system1_coverage=0.75,
        acceptance_rate=0.9,
        qa_sample_rate=0.05,
        deprecation_filter_enforced=True,
        rbac_enforced=True,
        regression_pass_rate=1.0,
    )
    assert report.passed is True
    assert len(report.gates) == 5


def test_gate1_fails_below_business_value_floor():
    evaluator = GateEvaluator(GATES_CONFIG)
    report = evaluator.evaluate(
        pnl=_pnl(net_benefit=1000, meets_payback=False),
        fallback_rate=0.1,
        system1_coverage=0.75,
        acceptance_rate=0.9,
        qa_sample_rate=0.05,
        deprecation_filter_enforced=True,
        rbac_enforced=True,
        regression_pass_rate=1.0,
    )
    assert report.passed is False
    g1 = next(g for g in report.gates if g.gate_id == "G1")
    assert g1.passed is False


def test_gate2_catches_approve_all_trap_high_acceptance_without_qa():
    evaluator = GateEvaluator(GATES_CONFIG)
    report = evaluator.evaluate(
        pnl=_pnl(),
        fallback_rate=0.0,
        system1_coverage=0.75,
        acceptance_rate=1.0,  # suspiciously perfect
        qa_sample_rate=0.0,  # ...and nobody is checking
        deprecation_filter_enforced=True,
        rbac_enforced=True,
        regression_pass_rate=1.0,
    )
    g2 = next(g for g in report.gates if g.gate_id == "G2")
    assert g2.passed is False
    assert any("rubber-stamping" in d for d in g2.details)


def test_gate2_passes_high_acceptance_when_qa_sampling_is_adequate():
    evaluator = GateEvaluator(GATES_CONFIG)
    report = evaluator.evaluate(
        pnl=_pnl(),
        fallback_rate=0.0,
        system1_coverage=0.75,
        acceptance_rate=1.0,
        qa_sample_rate=0.10,
        deprecation_filter_enforced=True,
        rbac_enforced=True,
        regression_pass_rate=1.0,
    )
    g2 = next(g for g in report.gates if g.gate_id == "G2")
    assert g2.passed is True


def test_gate3_fails_on_low_system1_coverage():
    evaluator = GateEvaluator(GATES_CONFIG)
    report = evaluator.evaluate(
        pnl=_pnl(),
        fallback_rate=0.1,
        system1_coverage=0.1,
        acceptance_rate=0.9,
        qa_sample_rate=0.05,
        deprecation_filter_enforced=True,
        rbac_enforced=True,
        regression_pass_rate=1.0,
    )
    g3 = next(g for g in report.gates if g.gate_id == "G3")
    assert g3.passed is False


def test_gate4_fails_when_deprecation_filter_disabled():
    evaluator = GateEvaluator(GATES_CONFIG)
    report = evaluator.evaluate(
        pnl=_pnl(),
        fallback_rate=0.1,
        system1_coverage=0.75,
        acceptance_rate=0.9,
        qa_sample_rate=0.05,
        deprecation_filter_enforced=False,
        rbac_enforced=True,
        regression_pass_rate=1.0,
    )
    g4 = next(g for g in report.gates if g.gate_id == "G4")
    assert g4.passed is False


def test_gate5_fails_below_regression_pass_rate_floor():
    evaluator = GateEvaluator(GATES_CONFIG)
    report = evaluator.evaluate(
        pnl=_pnl(),
        fallback_rate=0.1,
        system1_coverage=0.75,
        acceptance_rate=0.9,
        qa_sample_rate=0.05,
        deprecation_filter_enforced=True,
        rbac_enforced=True,
        regression_pass_rate=0.5,
    )
    g5 = next(g for g in report.gates if g.gate_id == "G5")
    assert g5.passed is False


def test_report_json_and_markdown_rendering():
    evaluator = GateEvaluator(GATES_CONFIG)
    report = evaluator.evaluate(
        pnl=_pnl(),
        fallback_rate=0.1,
        system1_coverage=0.75,
        acceptance_rate=0.9,
        qa_sample_rate=0.05,
        deprecation_filter_enforced=True,
        rbac_enforced=True,
        regression_pass_rate=1.0,
    )
    as_dict = report.to_dict()
    assert as_dict["overall_passed"] is True
    assert len(as_dict["gates"]) == 5

    markdown = report.to_markdown()
    assert "5-Gate Scale-Up Readiness Report" in markdown
    assert "G1" in markdown and "G5" in markdown


def test_report_write_creates_both_files(tmp_path):
    evaluator = GateEvaluator(GATES_CONFIG)
    report = evaluator.evaluate(
        pnl=_pnl(),
        fallback_rate=0.1,
        system1_coverage=0.75,
        acceptance_rate=0.9,
        qa_sample_rate=0.05,
        deprecation_filter_enforced=True,
        rbac_enforced=True,
        regression_pass_rate=1.0,
    )
    json_path = tmp_path / "report.json"
    md_path = tmp_path / "report.md"
    report.write(json_path, md_path)
    assert json_path.exists()
    assert md_path.exists()


def test_cache_hit_rate_is_informational_only_does_not_affect_pass_fail():
    evaluator = GateEvaluator(GATES_CONFIG)
    low_cache = evaluator.evaluate(
        pnl=_pnl(net_benefit=200000, meets_payback=True),
        fallback_rate=0.1,
        system1_coverage=0.75,
        acceptance_rate=0.9,
        qa_sample_rate=0.05,
        deprecation_filter_enforced=True,
        rbac_enforced=True,
        regression_pass_rate=1.0,
        cache_hit_rate=0.02,
    )
    g1 = next(g for g in low_cache.gates if g.gate_id == "G1")
    assert g1.passed is True  # cache hit rate never gates pass/fail
    assert any("cache_hit_rate=0.020" in d for d in g1.details)


def test_cache_hit_rate_omitted_produces_no_extra_detail_line():
    evaluator = GateEvaluator(GATES_CONFIG)
    report = evaluator.evaluate(
        pnl=_pnl(),
        fallback_rate=0.1,
        system1_coverage=0.75,
        acceptance_rate=0.9,
        qa_sample_rate=0.05,
        deprecation_filter_enforced=True,
        rbac_enforced=True,
        regression_pass_rate=1.0,
    )
    g1 = next(g for g in report.gates if g.gate_id == "G1")
    assert not any("cache_hit_rate" in d for d in g1.details)
