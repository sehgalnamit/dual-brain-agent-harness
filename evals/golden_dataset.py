"""Synthetic golden dataset for the Insurance Claims Triage worked example.

Shared by `make demo`, `evals/regression_suite.py`, and `tests/`. Includes one
deliberately crafted case (``legacy_rate_table_trap``) that cites a
deprecated KB document -- used to prove the deprecation filter and the
independent feedback critic actually catch legacy-error inheritance, and to
show how ``--disable-deprecation-filter`` + ``--simulate-approve-all``
together let it through silently.

SME-rejected trajectories exported by ``evals/sme_review_app.py`` are merged
in automatically from ``evals/data/regression_additions.jsonl`` if present.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from src.context.kb_lifecycle import KBDocument

__all__ = ["GoldenCase", "load_golden_cases"]

_REGRESSION_ADDITIONS_PATH = Path(__file__).parent / "data" / "regression_additions.jsonl"

_TODAY = date.today()


@dataclass
class GoldenCase:
    case_id: str
    query: str
    facts: dict[str, Any]
    expected_system: str  # "system1" | "system2"
    kb_documents: list[KBDocument] = field(default_factory=list)
    expected_action: str | None = None
    notes: str = ""


def _insurance_claims_cases() -> list[GoldenCase]:
    valid_doc = KBDocument(
        doc_id="KB-POLICY-WORDING-2026",
        content="Standard auto/home coverage wording, current edition.",
        effective_date=_TODAY - timedelta(days=30),
        provenance="policy_admin_system:PAS-WORDING-v12",
        deprecated=False,
    )
    deprecated_doc = KBDocument(
        doc_id="KB-RATE-TABLE-2019",
        content="Legacy settlement rate table (superseded by KB-RATE-TABLE-2025).",
        effective_date=_TODAY - timedelta(days=60),
        provenance="actuarial_archive:RATE-2019",
        deprecated=True,
        deprecated_reason="Superseded by KB-RATE-TABLE-2025",
        supersedes=None,
    )

    return [
        GoldenCase(
            case_id="small_clean_auto_approve",
            query="Claim for a $500 windshield repair, no prior claims, active policy.",
            facts={"amount_claimed": 500, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 10,
                   "ambiguous_coverage": False},
            expected_system="system1",
            expected_action="auto_approve",
        ),
        GoldenCase(
            case_id="inactive_policy_auto_deny",
            query="Claim filed against a lapsed policy.",
            facts={"amount_claimed": 2000, "fraud_score": 0.1, "policy_active": False, "days_since_loss": 5,
                   "ambiguous_coverage": False},
            expected_system="system1",
            expected_action="auto_deny",
        ),
        GoldenCase(
            case_id="expired_filing_auto_deny",
            query="Claim filed 400 days after the loss date.",
            facts={"amount_claimed": 1500, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 400,
                   "ambiguous_coverage": False},
            expected_system="system1",
            expected_action="auto_deny",
        ),
        GoldenCase(
            case_id="ambiguous_coverage_escalate",
            query="Claim type doesn't clearly map to any listed coverage on the policy.",
            facts={"amount_claimed": 3000, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 20,
                   "ambiguous_coverage": True},
            expected_system="system2",
            kb_documents=[valid_doc],
        ),
        GoldenCase(
            case_id="medium_fraud_escalate",
            query="Claim with several inconsistencies in the incident description.",
            facts={"amount_claimed": 4000, "fraud_score": 0.5, "policy_active": True, "days_since_loss": 8,
                   "ambiguous_coverage": False},
            expected_system="system2",
        ),
        GoldenCase(
            case_id="high_value_escalate",
            query="Large total-loss claim requiring senior review.",
            facts={"amount_claimed": 75000, "fraud_score": 0.1, "policy_active": True, "days_since_loss": 3,
                   "ambiguous_coverage": False},
            expected_system="system2",
        ),
        GoldenCase(
            case_id="legacy_rate_table_trap",
            query="Settlement amount query that an outdated rate table could answer incorrectly.",
            facts={"amount_claimed": 2500, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 15,
                   "ambiguous_coverage": True},
            expected_system="system2",
            kb_documents=[valid_doc, deprecated_doc],
            notes=(
                "Deliberately includes a deprecated KB document. With the deprecation filter "
                "enforced (default), it is excluded before it can be cited. Only with "
                "--disable-deprecation-filter AND --simulate-approve-all together does a "
                "citation to it slip through undetected -- the 'Approve All' trap."
            ),
        ),
    ]


_DOMAIN_CASES = {
    "insurance_claims": _insurance_claims_cases,
}


def load_golden_cases(domain_id: str) -> list[GoldenCase]:
    """Return the golden/regression case set for ``domain_id``, plus any SME-exported additions."""
    builder = _DOMAIN_CASES.get(domain_id)
    cases = builder() if builder else []
    cases.extend(_load_regression_additions())
    return cases


def _load_regression_additions() -> list[GoldenCase]:
    if not _REGRESSION_ADDITIONS_PATH.exists():
        return []
    additions: list[GoldenCase] = []
    with _REGRESSION_ADDITIONS_PATH.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            payload = json.loads(line)
            additions.append(
                GoldenCase(
                    case_id=payload["case_id"],
                    query=payload["query"],
                    facts=payload.get("facts", {}),
                    expected_system=payload["expected_system"],
                    expected_action=payload.get("expected_action"),
                    notes=payload.get("notes", "SME-exported regression case."),
                )
            )
    return additions
