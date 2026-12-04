"""Simple argparse CLI: `python -m src.cli demo [--domain ...] [--simulate-approve-all] [--disable-deprecation-filter]`.

See also: `make demo`, `make demo-anti-pattern`.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from src.common.domain_config import load_domain_config
from src.harness.orchestrator import AgentHarness

__all__ = ["main"]


def _run_demo(domain_path: str, simulate_approve_all: bool, disable_deprecation_filter: bool) -> None:
    from evals.golden_dataset import load_golden_cases  # local import: keeps CLI import-time lean

    domain_config = load_domain_config(domain_path)
    harness = AgentHarness(
        domain_config.raw,
        simulate_approve_all=simulate_approve_all,
        disable_deprecation_filter=disable_deprecation_filter,
    )

    print(f"=== Dual-Brain Agent Harness demo -- domain: {domain_config.name} ===")
    if simulate_approve_all or disable_deprecation_filter:
        print(
            "!!! ANTI-PATTERN SIMULATION ACTIVE "
            f"(simulate_approve_all={simulate_approve_all}, "
            f"disable_deprecation_filter={disable_deprecation_filter}) !!!"
        )
    print()

    cases = load_golden_cases(domain_config.id)
    for case in cases:
        result = harness.handle(
            session_id="demo-session",
            query=case.query,
            facts=case.facts,
            kb_documents=case.kb_documents,
        )
        print(f"[{case.case_id}] query={case.query!r}")
        print(
            f"  route={result.route.system}/{result.route.action} "
            f"confidence={result.output.get('confidence'):.2f} "
            f"attempts={result.attempts} fallback_to_human={result.critic.should_fallback_to_human}"
        )
        if result.critic.violations:
            print(f"  violations: {result.critic.violations}")
        print()

    pnl = harness.meter.monthly_pnl()
    print("--- Monthly P&L snapshot (projected from this run's telemetry) ---")
    for key, value in pnl.to_dict().items():
        print(f"  {key}: {value}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dualbrain", description="Dual-Brain Agent Harness CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    demo_parser = subparsers.add_parser("demo", help="Run a scripted end-to-end demo through the harness.")
    demo_parser.add_argument("--domain", default="configs/domain_insurance_claims.yaml")
    demo_parser.add_argument(
        "--simulate-approve-all",
        action="store_true",
        help="Anti-pattern simulator: bypass the independent feedback critic entirely.",
    )
    demo_parser.add_argument(
        "--disable-deprecation-filter",
        action="store_true",
        help="Anti-pattern simulator: let deprecated/stale KB documents leak into context.",
    )

    args = parser.parse_args(argv)

    if args.command == "demo":
        _run_demo(args.domain, args.simulate_approve_all, args.disable_deprecation_filter)
        return 0

    parser.print_help()  # pragma: no cover - unreachable with `required=True` subparsers
    return 1


if __name__ == "__main__":
    sys.exit(main())
