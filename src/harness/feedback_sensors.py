"""Feedback sensors: independent post-execution critic + deterministic retry/fallback.

The critic here is deliberately *not* the same model that produced the
output asking "are you sure?" -- self-grading is exactly the failure mode
this module exists to prevent. Instead it runs a small set of deterministic,
structural checks (required fields present, no citations to deprecated KB
docs, confidence above floor, no disallowed action for the matched route)
and returns a verdict plus a bounded retry/fallback decision.

The ``simulate_approve_all`` flag exists purely to power the anti-pattern
demo (``--simulate-approve-all``): it short-circuits every check to
"passed", letting cloners *see* how acceptance-rate KPIs get inflated while
defects silently reach the output -- see
https://articles.namitsehgal.com/from-ai-poc-to-p-l-scale-unit-economics-fallback-math-and-product-evaluation-gates
("The Approve All (Rubber-Stamping) Trap").
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from src.context.citation_verifier import CitationVerifier
from src.context.kb_lifecycle import KBLifecycleFilter, KBLifecycleViolation

__all__ = ["CriticResult", "FeedbackSensors"]


@dataclass
class CriticResult:
    passed: bool
    violations: list[str] = field(default_factory=list)
    should_retry: bool = False
    should_fallback_to_human: bool = False


class FeedbackSensors:
    """Independent, deterministic post-execution verifier."""

    def __init__(
        self,
        domain_config: dict[str, Any],
        max_retries: int = 2,
        min_confidence: float = 0.5,
        simulate_approve_all: bool = False,
    ) -> None:
        self.domain_config = domain_config
        self.max_retries = max_retries
        self.min_confidence = min_confidence
        self.simulate_approve_all = simulate_approve_all

        deprecation_cfg = domain_config.get("policy", {}).get("deprecation", {})
        self.kb_lifecycle = KBLifecycleFilter(
            max_document_age_days=deprecation_cfg.get("max_document_age_days", 365),
            enforce=deprecation_cfg.get("enforce", True),
        )
        self.citation_verifier = CitationVerifier()

    def evaluate(
        self,
        output: Mapping[str, Any],
        context: Mapping[str, Any],
        attempt: int = 0,
    ) -> CriticResult:
        """Run all structural checks against ``output`` and decide retry/fallback.

        Args:
            output: the candidate response, expected to contain at least
                ``confidence`` (float) and ``cited_documents`` (list of
                ``KBDocument``), plus whatever action-specific fields the
                caller wants validated. Optionally include ``citations``: a
                list of ``{"doc_id": str, "quoted_span": str}`` dicts to
                enable citation-span verification against the matching
                document in ``cited_documents``.
            context: the request's fact sheet / route decision, used to
                cross-check the output is consistent with the matched route.
            attempt: 0-based retry attempt number, used to cap retries.
        """
        if self.simulate_approve_all:
            return CriticResult(passed=True, violations=[], should_retry=False, should_fallback_to_human=False)

        violations: list[str] = []

        confidence = output.get("confidence")
        if confidence is None or confidence < self.min_confidence:
            violations.append(f"confidence {confidence!r} below floor {self.min_confidence}")

        cited_documents = output.get("cited_documents", [])
        for doc in cited_documents:
            try:
                self.kb_lifecycle.assert_citable(doc)
            except KBLifecycleViolation as exc:
                violations.append(str(exc))

        docs_by_id = {doc.doc_id: doc for doc in cited_documents}
        for citation in output.get("citations", []):
            doc = docs_by_id.get(citation.get("doc_id"))
            if doc is None:
                violations.append(
                    f"citation references doc_id {citation.get('doc_id')!r} not present in cited_documents"
                )
                continue
            result = self.citation_verifier.verify(citation.get("quoted_span", ""), doc)
            if not result.verified:
                violations.append(result.reason)

        expected_action = context.get("expected_action")
        actual_action = output.get("action")
        if expected_action and actual_action and expected_action != actual_action:
            violations.append(f"action {actual_action!r} does not match routed action {expected_action!r}")

        passed = not violations
        should_retry = (not passed) and attempt < self.max_retries
        should_fallback_to_human = (not passed) and attempt >= self.max_retries

        return CriticResult(
            passed=passed,
            violations=violations,
            should_retry=should_retry,
            should_fallback_to_human=should_fallback_to_human,
        )
