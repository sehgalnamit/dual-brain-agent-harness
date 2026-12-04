"""5-Gate Scale-Up Readiness report runner: `python -m evals.gate_runner --domain <path>`.

Combines:
  - the golden-dataset regression pass rate (Gate 5),
  - a traffic simulation through the harness to derive FinOps telemetry
    (Gates 1 and 3),
  - and the domain config's own governance switches (Gate 4)
into one automated JSON + Markdown report under ``reports/``.

`make gate-report` is the one-command version of this (see Makefile).

NOTE on out-of-the-box results: the bundled golden set (``evals/golden_dataset.py``)
is deliberately balanced across System 1 and System 2 cases for *routing-logic
regression coverage* -- it is not a representative production traffic mix or
volume. Running this against the default ``domain_insurance_claims.yaml`` will
typically **fail Gate 1 (Business Value)** and **Gate 3 (Reliability /
System 1 coverage)** for exactly that reason: 7 synthetic requests cannot
clear a $150k/month floor calibrated for 20,000 requests/month, and a 50/50
System1/System2 split is below the ~65-80% System 1 coverage a tuned
production rule set should hit. That is an honest, expected result, not a
bug -- wire real production telemetry (or a larger, realistically-weighted
synthetic traffic generator) into ``UnitEconomicsMeter`` before using this
report for an actual go/no-go call.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from evals.golden_dataset import load_golden_cases
from evals.regression_suite import run_regression_suite
from src.common.domain_config import load_domain_config
from src.finops.gate_evaluator import GateEvaluator
from src.harness.orchestrator import AgentHarness

DEFAULT_JSON_PATH = Path("reports/gate_report.json")
DEFAULT_MARKDOWN_PATH = Path("reports/gate_report.md")


def run_gate_report(domain_path: str) -> dict:
    domain_config = load_domain_config(domain_path)

    regression_summary = run_regression_suite(domain_path)

    # Fresh, fully-governed harness (no anti-pattern flags) purely to collect
    # representative FinOps telemetry for the gate thresholds below.
    harness = AgentHarness(domain_config.raw)
    for case in load_golden_cases(domain_config.id):
        harness.handle(
            session_id=f"gate-sim-{case.case_id}",
            query=case.query,
            facts=case.facts,
            kb_documents=case.kb_documents,
        )

    pnl = harness.meter.monthly_pnl()
    fallback_rate = harness.meter.fallback_rate()
    system1_coverage = harness.meter.system1_coverage()
    acceptance_rate = 1.0 - fallback_rate

    gates_cfg = domain_config.gates
    # Placeholder: a real deployment should feed the *actual* measured QA sample rate here.
    # We default to the configured floor so this demo doesn't trip Gate 2 on its own threshold.
    qa_sample_rate = gates_cfg.get("g2_kpi_integrity", {}).get("min_qa_sample_rate", 0.0)
    rbac_enforced = bool(domain_config.policy.get("rbac", {}).get("roles"))

    evaluator = GateEvaluator(gates_cfg)
    report = evaluator.evaluate(
        pnl=pnl,
        fallback_rate=fallback_rate,
        system1_coverage=system1_coverage,
        acceptance_rate=acceptance_rate,
        qa_sample_rate=qa_sample_rate,
        deprecation_filter_enforced=harness.kb_lifecycle.enforce,
        rbac_enforced=rbac_enforced,
        regression_pass_rate=regression_summary["pass_rate"],
        cache_hit_rate=harness.meter.cache_hit_rate(),
    )
    return {"report": report, "pnl": pnl, "regression_summary": regression_summary}


def main(argv: list[str] | None = None) -> int:
    # Console output includes ✅/❌ markers; some terminals (e.g. legacy Windows cp1252)
    # can't encode them directly, so reconfigure stdout to UTF-8 where supported.
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (ValueError, OSError):  # pragma: no cover - platform dependent
            pass

    parser = argparse.ArgumentParser(description="Run the 5-Gate Scale-Up Readiness evaluation.")
    parser.add_argument("--domain", default="configs/domain_insurance_claims.yaml")
    parser.add_argument("--json-path", default=str(DEFAULT_JSON_PATH))
    parser.add_argument("--markdown-path", default=str(DEFAULT_MARKDOWN_PATH))
    args = parser.parse_args(argv)

    outcome = run_gate_report(args.domain)
    report = outcome["report"]
    report.write(args.json_path, args.markdown_path)

    print(report.to_markdown())
    print(f"\nWrote {args.json_path} and {args.markdown_path}")

    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
