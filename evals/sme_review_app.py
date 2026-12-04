"""Local SME review UI (mirrors a Databricks-style SME review/golden-dataset loop).

Run with:
    make sme-review
or
    streamlit run evals/sme_review_app.py

Shows each golden/regression case's harness output, lets a human reviewer
Approve or Reject it, and appends rejected trajectories to
``evals/data/regression_additions.jsonl`` so they are picked up as new
regression checks the next time ``evals/regression_suite.py`` (and
``evals/golden_dataset.load_golden_cases``) run.
"""

from __future__ import annotations

import glob
import json
from datetime import UTC, datetime
from pathlib import Path

import streamlit as st

from evals.golden_dataset import load_golden_cases
from src.common.domain_config import load_domain_config
from src.harness.orchestrator import AgentHarness

REGRESSION_ADDITIONS_PATH = Path(__file__).parent / "data" / "regression_additions.jsonl"


def _append_regression_case(case_id: str, query: str, facts: dict, expected_system: str, notes: str) -> None:
    REGRESSION_ADDITIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "case_id": f"{case_id}-sme-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S')}",
        "query": query,
        "facts": facts,
        "expected_system": expected_system,
        "notes": notes,
    }
    with REGRESSION_ADDITIONS_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def main() -> None:
    st.set_page_config(page_title="Dual-Brain Harness -- SME Review", layout="wide")
    st.title("SME Review -- Dual-Brain Agent Harness")
    st.caption(
        "Approve/reject each case. Rejections are exported to "
        f"`{REGRESSION_ADDITIONS_PATH.relative_to(Path.cwd()) if REGRESSION_ADDITIONS_PATH.is_absolute() else REGRESSION_ADDITIONS_PATH}` "
        "as new golden regression cases."
    )

    domain_paths = sorted(glob.glob("configs/domain_*.yaml"))
    domain_path = st.sidebar.selectbox("Domain config", domain_paths, index=0)
    simulate_approve_all = st.sidebar.checkbox("Simulate --simulate-approve-all", value=False)
    disable_deprecation_filter = st.sidebar.checkbox("Simulate --disable-deprecation-filter", value=False)

    domain_config = load_domain_config(domain_path)
    harness = AgentHarness(
        domain_config.raw,
        simulate_approve_all=simulate_approve_all,
        disable_deprecation_filter=disable_deprecation_filter,
    )
    cases = load_golden_cases(domain_config.id)

    for case in cases:
        result = harness.handle(
            session_id=f"sme-review-{case.case_id}",
            query=case.query,
            facts=case.facts,
            kb_documents=case.kb_documents,
        )
        with st.expander(f"{case.case_id} -- routed to {result.route.system}/{result.output.get('action')}"):
            st.write("**Query:**", case.query)
            st.write("**Facts:**", case.facts)
            st.write("**Output:**", result.output.get("text"))
            st.write(
                "**Confidence:**", round(result.output.get("confidence", 0.0), 3),
                "| **Attempts:**", result.attempts,
                "| **Fallback to human:**", result.critic.should_fallback_to_human,
            )
            if result.critic.violations:
                st.error(f"Feedback sensor violations: {result.critic.violations}")

            col_approve, col_reject, col_system = st.columns([1, 1, 2])
            if col_approve.button("✅ Approve", key=f"approve-{case.case_id}"):
                st.success("Approved -- no regression case added.")
            corrected_system = col_system.selectbox(
                "Correct routing (if rejecting)",
                ["system1", "system2"],
                index=0 if result.route.system == "system1" else 1,
                key=f"system-{case.case_id}",
            )
            if col_reject.button("❌ Reject", key=f"reject-{case.case_id}"):
                _append_regression_case(
                    case.case_id,
                    case.query,
                    case.facts,
                    corrected_system,
                    notes=f"SME-rejected on {datetime.now(UTC).isoformat()}; "
                    f"harness routed to {result.route.system}.",
                )
                st.warning(f"Rejected -- exported as a new regression case (expected_system={corrected_system}).")


if __name__ == "__main__":
    main()
