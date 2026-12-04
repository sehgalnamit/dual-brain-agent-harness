from __future__ import annotations

from datetime import date, timedelta

import pytest

from src.context.kb_lifecycle import KBDocument, KBLifecycleFilter, KBLifecycleViolation


def _doc(doc_id, days_old=10, deprecated=False):
    return KBDocument(
        doc_id=doc_id,
        content="content",
        effective_date=date.today() - timedelta(days=days_old),
        provenance="unit-test",
        deprecated=deprecated,
    )


def test_filter_excludes_deprecated_documents():
    docs = [_doc("fresh"), _doc("deprecated", deprecated=True)]
    result = KBLifecycleFilter(max_document_age_days=365).filter(docs)
    assert [d.doc_id for d in result] == ["fresh"]


def test_filter_excludes_stale_documents_beyond_max_age():
    docs = [_doc("fresh", days_old=5), _doc("stale", days_old=400)]
    result = KBLifecycleFilter(max_document_age_days=365).filter(docs)
    assert [d.doc_id for d in result] == ["fresh"]


def test_filter_sorts_newest_first():
    docs = [_doc("older", days_old=100), _doc("newer", days_old=1)]
    result = KBLifecycleFilter(max_document_age_days=365).filter(docs)
    assert [d.doc_id for d in result] == ["newer", "older"]


def test_filter_with_enforce_false_passes_through_everything_anti_pattern():
    docs = [_doc("fresh"), _doc("deprecated", deprecated=True), _doc("stale", days_old=999)]
    result = KBLifecycleFilter(max_document_age_days=365, enforce=False).filter(docs)
    assert {d.doc_id for d in result} == {"fresh", "deprecated", "stale"}


def test_assert_citable_raises_for_deprecated_document():
    with pytest.raises(KBLifecycleViolation):
        KBLifecycleFilter(enforce=True).assert_citable(_doc("deprecated", deprecated=True))


def test_assert_citable_raises_for_stale_document():
    with pytest.raises(KBLifecycleViolation):
        KBLifecycleFilter(max_document_age_days=30, enforce=True).assert_citable(_doc("stale", days_old=100))


def test_assert_citable_passes_for_fresh_document():
    KBLifecycleFilter(enforce=True).assert_citable(_doc("fresh"))  # should not raise


def test_assert_citable_is_noop_when_enforce_disabled():
    KBLifecycleFilter(enforce=False).assert_citable(_doc("deprecated", deprecated=True))  # should not raise
