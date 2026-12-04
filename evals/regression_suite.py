"""Golden-dataset regression suite: `python -m evals.regression_suite --domain <path>`.

Runs every case from ``evals.golden_dataset`` through the harness with
default (fully governed) settings and asserts the router/critic behave as
expected. Writes ``reports/regression_results.json`` for
``evals/gate_runner.py`` (Gate 5) to consume, and exits non-zero on any
failure so CI fails loudly.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evals.golden_dataset import load_golden_cases
from src.common.domain_config import load_domain_config
from src.harness.orchestrator import AgentHarness

DEFAULT_RESULTS_PATH = Path("reports/regression_results.json")


def run_regression_suite(domain_path: str) -> dict:
    domain_config = load_domain_config(domain_path)
    harness = AgentHarness(domain_config.raw)
    cases = load_golden_cases(domain_config.id)

    results = []
    for case in cases:
        result = harness.handle(
            session_id=f"regression-{case.case_id}",
            query=case.query,
            facts=case.facts,
            kb_documents=case.kb_documents,
        )
        route_ok = result.route.system == case.expected_system
        action_ok = case.expected_action is None or result.output.get("action") == case.expected_action
        critic_ok = result.critic.passed
        case_passed = route_ok and action_ok and critic_ok

        results.append(
            {
                "case_id": case.case_id,
                "passed": case_passed,
                "expected_system": case.expected_system,
                "actual_system": result.route.system,
                "expected_action": case.expected_action,
                "actual_action": result.output.get("action"),
                "critic_passed": critic_ok,
                "violations": result.critic.violations,
            }
        )

    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    pass_rate = (passed / total) if total else 1.0

    summary = {
        "domain_id": domain_config.id,
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": pass_rate,
        "results": results,
    }
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the golden-dataset regression suite.")
    parser.add_argument("--domain", default="configs/domain_insurance_claims.yaml")
    parser.add_argument("--results-path", default=str(DEFAULT_RESULTS_PATH))
    args = parser.parse_args(argv)

    summary = run_regression_suite(args.domain)

    results_path = Path(args.results_path)
    results_path.parent.mkdir(parents=True, exist_ok=True)
    results_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(f"Regression suite: {summary['passed']}/{summary['total']} passed "
          f"({summary['pass_rate']:.1%}) -- domain={summary['domain_id']}")
    for result in summary["results"]:
        if not result["passed"]:
            print(f"  FAILED: {result['case_id']} -- {result}")

    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
