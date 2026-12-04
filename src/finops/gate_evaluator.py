"""Automated 5-Gate Scale-Up Readiness evaluator.

Cross-reference: the "Product Evaluation Gates" stage-gate from
https://articles.namitsehgal.com/from-ai-poc-to-p-l-scale-unit-economics-fallback-math-and-product-evaluation-gates

Gate 1 Business Value & Payback   -- net monthly benefit clears the configured floor.
Gate 2 KPI Integrity              -- guards against the "Approve All" rubber-stamping trap by
                                     requiring QA sampling once acceptance rate is suspiciously high.
Gate 3 Reliability                -- fallback rate and System 1 coverage are within bounds.
Gate 4 Risk & Compliance          -- deprecation filter and RBAC enforcement are both switched on.
Gate 5 Scale Readiness            -- golden-dataset regression suite pass rate clears the bar.

Any single failing gate fails the whole report -- gates are AND-ed, not
averaged, so a critical flaw can never be hidden by strong scores elsewhere.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.finops.meter import MonthlyPnL

__all__ = ["GateEvaluator", "GateReport", "GateResult"]


@dataclass
class GateResult:
    gate_id: str
    name: str
    passed: bool
    details: list[str] = field(default_factory=list)


@dataclass
class GateReport:
    gates: list[GateResult]

    @property
    def passed(self) -> bool:
        return all(g.passed for g in self.gates)

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall_passed": self.passed,
            "gates": [
                {"gate_id": g.gate_id, "name": g.name, "passed": g.passed, "details": g.details}
                for g in self.gates
            ],
        }

    def to_markdown(self) -> str:
        lines = ["# 5-Gate Scale-Up Readiness Report", ""]
        status = "✅ PASS" if self.passed else "❌ FAIL"
        lines.append(f"**Overall: {status}**")
        lines.append("")
        for gate in self.gates:
            gate_status = "✅ PASS" if gate.passed else "❌ FAIL"
            lines.append(f"## {gate.gate_id}: {gate.name} -- {gate_status}")
            for detail in gate.details:
                lines.append(f"- {detail}")
            lines.append("")
        return "\n".join(lines)

    def write(self, json_path: str | Path, markdown_path: str | Path) -> None:
        json_out = Path(json_path)
        md_out = Path(markdown_path)
        json_out.parent.mkdir(parents=True, exist_ok=True)
        md_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        md_out.write_text(self.to_markdown(), encoding="utf-8")


class GateEvaluator:
    def __init__(self, gates_config: dict[str, Any]) -> None:
        self.config = gates_config

    def evaluate(
        self,
        pnl: MonthlyPnL,
        fallback_rate: float,
        system1_coverage: float,
        acceptance_rate: float,
        qa_sample_rate: float,
        deprecation_filter_enforced: bool,
        rbac_enforced: bool,
        regression_pass_rate: float,
        cache_hit_rate: float | None = None,
    ) -> GateReport:
        gates = [
            self._gate1_business_value(pnl, cache_hit_rate),
            self._gate2_kpi_integrity(acceptance_rate, qa_sample_rate),
            self._gate3_reliability(fallback_rate, system1_coverage),
            self._gate4_risk_compliance(deprecation_filter_enforced, rbac_enforced),
            self._gate5_scale_readiness(regression_pass_rate),
        ]
        return GateReport(gates=gates)

    def _gate1_business_value(self, pnl: MonthlyPnL, cache_hit_rate: float | None) -> GateResult:
        cfg = self.config.get("g1_business_value", {})
        floor = cfg.get("min_net_monthly_benefit_usd", 0)
        passed = pnl.net_monthly_benefit_usd >= floor and pnl.meets_payback_target
        details = [
            f"net_monthly_benefit_usd={pnl.net_monthly_benefit_usd:.2f} (floor={floor})",
            (
                f"cumulative_benefit_by_payback_month_usd={pnl.cumulative_benefit_by_payback_month_usd:.2f} "
                f"vs payback_target_usd={pnl.payback_target_usd:.2f}"
            ),
        ]
        if cache_hit_rate is not None:
            # Informational only (not a pass/fail threshold): a low rate on a System 2-heavy
            # workload usually means variable AI spend is higher than it needs to be.
            details.append(
                f"cache_hit_rate={cache_hit_rate:.3f} (informational -- low rates inflate "
                f"variable_ai_spend_usd above what cache-friendly prompt ordering would achieve)"
            )
        return GateResult("G1", "Business Value & Payback", passed, details)


    def _gate2_kpi_integrity(self, acceptance_rate: float, qa_sample_rate: float) -> GateResult:
        cfg = self.config.get("g2_kpi_integrity", {})
        max_acceptance_without_qa = cfg.get("max_acceptance_rate_without_qa", 0.97)
        min_qa_sample_rate = cfg.get("min_qa_sample_rate", 0.05)

        suspiciously_high = acceptance_rate > max_acceptance_without_qa
        passed = (not suspiciously_high) or (qa_sample_rate >= min_qa_sample_rate)
        details = [
            f"acceptance_rate={acceptance_rate:.3f} (ceiling_without_qa={max_acceptance_without_qa})",
            f"qa_sample_rate={qa_sample_rate:.3f} (min_required_if_above_ceiling={min_qa_sample_rate})",
        ]
        if suspiciously_high and qa_sample_rate < min_qa_sample_rate:
            details.append(
                "Acceptance rate is suspiciously high without matching QA sampling -- "
                "possible 'Approve All' rubber-stamping trap."
            )
        return GateResult("G2", "KPI Integrity (Approve-All Guard)", passed, details)

    def _gate3_reliability(self, fallback_rate: float, system1_coverage: float) -> GateResult:
        cfg = self.config.get("g3_reliability", {})
        max_fallback = cfg.get("max_fallback_rate", 1.0)
        min_coverage = cfg.get("min_system1_coverage", 0.0)
        passed = fallback_rate <= max_fallback and system1_coverage >= min_coverage
        details = [
            f"fallback_rate={fallback_rate:.3f} (max={max_fallback})",
            f"system1_coverage={system1_coverage:.3f} (min={min_coverage})",
        ]
        return GateResult("G3", "Reliability", passed, details)

    def _gate4_risk_compliance(self, deprecation_filter_enforced: bool, rbac_enforced: bool) -> GateResult:
        cfg = self.config.get("g4_risk_compliance", {})
        require_deprecation = cfg.get("require_deprecation_filter", True)
        require_rbac = cfg.get("require_rbac_enforcement", True)
        passed = (not require_deprecation or deprecation_filter_enforced) and (
            not require_rbac or rbac_enforced
        )
        details = [
            f"deprecation_filter_enforced={deprecation_filter_enforced} (required={require_deprecation})",
            f"rbac_enforced={rbac_enforced} (required={require_rbac})",
        ]
        return GateResult("G4", "Risk & Compliance", passed, details)

    def _gate5_scale_readiness(self, regression_pass_rate: float) -> GateResult:
        cfg = self.config.get("g5_scale_readiness", {})
        floor = cfg.get("min_regression_pass_rate", 0.95)
        passed = regression_pass_rate >= floor
        details = [f"regression_pass_rate={regression_pass_rate:.3f} (floor={floor})"]
        return GateResult("G5", "Scale Readiness (Regression Suite)", passed, details)
