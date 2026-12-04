from __future__ import annotations

from datetime import date, timedelta

from src.context.kb_lifecycle import KBDocument
from src.harness.feedback_sensors import FeedbackSensors


def _deprecated_doc():
    return KBDocument(
        doc_id="KB-OLD",
        content="legacy",
        effective_date=date.today() - timedelta(days=10),
        provenance="test",
        deprecated=True,
    )


def test_evaluate_passes_for_confident_clean_output(domain_config):
    sensors = FeedbackSensors(domain_config)
    result = sensors.evaluate(
        {"confidence": 0.9, "action": "draft_decision", "cited_documents": []},
        {"expected_action": "draft_decision"},
        attempt=0,
    )
    assert result.passed is True
    assert result.should_retry is False
    assert result.should_fallback_to_human is False


def test_evaluate_flags_low_confidence_and_allows_retry(domain_config):
    sensors = FeedbackSensors(domain_config, max_retries=2, min_confidence=0.5)
    result = sensors.evaluate({"confidence": 0.2, "cited_documents": []}, {}, attempt=0)
    assert result.passed is False
    assert result.should_retry is True
    assert result.should_fallback_to_human is False


def test_evaluate_falls_back_to_human_after_max_retries(domain_config):
    sensors = FeedbackSensors(domain_config, max_retries=1, min_confidence=0.5)
    result = sensors.evaluate({"confidence": 0.2, "cited_documents": []}, {}, attempt=1)
    assert result.passed is False
    assert result.should_retry is False
    assert result.should_fallback_to_human is True


def test_evaluate_flags_citation_of_deprecated_document(domain_config):
    sensors = FeedbackSensors(domain_config)
    result = sensors.evaluate(
        {"confidence": 0.9, "cited_documents": [_deprecated_doc()]},
        {},
        attempt=0,
    )
    assert result.passed is False
    assert any("deprecated" in v for v in result.violations)


def test_evaluate_flags_action_mismatch_with_route(domain_config):
    sensors = FeedbackSensors(domain_config)
    result = sensors.evaluate(
        {"confidence": 0.9, "action": "auto_approve", "cited_documents": []},
        {"expected_action": "auto_deny"},
        attempt=0,
    )
    assert result.passed is False
    assert any("does not match" in v for v in result.violations)


def _fresh_doc():
    return KBDocument(
        doc_id="KB-FRESH",
        content="The policy excludes flood damage under section 4.",
        effective_date=date.today(),
        provenance="test",
        deprecated=False,
    )


def test_simulate_approve_all_bypasses_every_check(domain_config):
    sensors = FeedbackSensors(domain_config, simulate_approve_all=True)
    result = sensors.evaluate(
        {"confidence": 0.01, "action": "auto_approve", "cited_documents": [_deprecated_doc()]},
        {"expected_action": "auto_deny"},
        attempt=99,
    )
    assert result.passed is True
    assert result.violations == []
    assert result.should_fallback_to_human is False


def test_evaluate_passes_for_verified_citation_span(domain_config):
    sensors = FeedbackSensors(domain_config)
    doc = _fresh_doc()
    result = sensors.evaluate(
        {
            "confidence": 0.9,
            "cited_documents": [doc],
            "citations": [{"doc_id": doc.doc_id, "quoted_span": "the policy excludes flood damage"}],
        },
        {},
        attempt=0,
    )
    assert result.passed is True


def test_evaluate_flags_fabricated_citation_span(domain_config):
    sensors = FeedbackSensors(domain_config)
    doc = _fresh_doc()
    result = sensors.evaluate(
        {
            "confidence": 0.9,
            "cited_documents": [doc],
            "citations": [{"doc_id": doc.doc_id, "quoted_span": "the policy covers flood damage in full"}],
        },
        {},
        attempt=0,
    )
    assert result.passed is False
    assert any("fabricated citation" in v for v in result.violations)


def test_evaluate_flags_citation_referencing_unknown_doc_id(domain_config):
    sensors = FeedbackSensors(domain_config)
    result = sensors.evaluate(
        {
            "confidence": 0.9,
            "cited_documents": [],
            "citations": [{"doc_id": "KB-NOT-CITED", "quoted_span": "anything at all"}],
        },
        {},
        attempt=0,
    )
    assert result.passed is False
    assert any("not present in cited_documents" in v for v in result.violations)
