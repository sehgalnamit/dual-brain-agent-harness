from __future__ import annotations

from evals.gate_runner import run_gate_report


def test_gate_runner_produces_five_well_formed_gates():
    outcome = run_gate_report("configs/domain_insurance_claims.yaml")
    report = outcome["report"]
    assert len(report.gates) == 5
    assert {g.gate_id for g in report.gates} == {"G1", "G2", "G3", "G4", "G5"}


def test_gate_runner_gate5_reflects_full_regression_pass_rate():
    outcome = run_gate_report("configs/domain_insurance_claims.yaml")
    assert outcome["regression_summary"]["pass_rate"] == 1.0
    g5 = next(g for g in outcome["report"].gates if g.gate_id == "G5")
    assert g5.passed is True


def test_gate_runner_gate4_passes_with_default_governance_switches():
    outcome = run_gate_report("configs/domain_insurance_claims.yaml")
    g4 = next(g for g in outcome["report"].gates if g.gate_id == "G4")
    assert g4.passed is True


def test_gate_runner_report_can_be_written_to_disk(tmp_path):
    outcome = run_gate_report("configs/domain_insurance_claims.yaml")
    json_path = tmp_path / "gate_report.json"
    md_path = tmp_path / "gate_report.md"
    outcome["report"].write(json_path, md_path)
    assert json_path.exists() and md_path.exists()
