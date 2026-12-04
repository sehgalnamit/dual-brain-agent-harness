from __future__ import annotations

from datetime import date

from src.context.citation_verifier import CitationVerifier
from src.context.kb_lifecycle import KBDocument


def _doc(content: str) -> KBDocument:
    return KBDocument(doc_id="KB-1", content=content, effective_date=date.today(), provenance="test")


def test_verify_passes_for_exact_substring():
    verifier = CitationVerifier()
    result = verifier.verify("the policy excludes flood damage", _doc("Section 4: the policy excludes flood damage."))
    assert result.verified is True


def test_verify_passes_after_whitespace_normalization():
    verifier = CitationVerifier()
    result = verifier.verify(
        "the policy   excludes\nflood damage", _doc("Section 4: the policy excludes flood damage.")
    )
    assert result.verified is True


def test_verify_fails_for_fabricated_span():
    verifier = CitationVerifier()
    result = verifier.verify("the policy covers flood damage", _doc("Section 4: the policy excludes flood damage."))
    assert result.verified is False
    assert "not found verbatim" in result.reason


def test_verify_fails_for_span_shorter_than_minimum():
    verifier = CitationVerifier(min_span_length=20)
    result = verifier.verify("short", _doc("short is in here"))
    assert result.verified is False
    assert "too short to verify" in result.reason


def test_verify_all_returns_one_result_per_citation():
    verifier = CitationVerifier()
    doc_a = _doc("alpha beta gamma")
    doc_b = _doc("delta epsilon zeta")
    results = verifier.verify_all([("alpha beta", doc_a), ("not present anywhere", doc_b)])
    assert [r.verified for r in results] == [True, False]
