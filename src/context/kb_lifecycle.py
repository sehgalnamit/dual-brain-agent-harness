"""Knowledge-base lifecycle enforcement: deprecation flags, effective dates, provenance.

Blocks "legacy error inheritance" -- the failure mode where an agent cites a
superseded policy document or an expired rate table simply because it was
still sitting in the retrieval index. Every document carries explicit
provenance and an effective-dated lifecycle; the filter is metadata-driven so
it works the same regardless of the underlying vector store.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

__all__ = ["KBDocument", "KBLifecycleFilter", "KBLifecycleViolation"]


class KBLifecycleViolation(Exception):
    """Raised when a caller attempts to cite a document that failed lifecycle checks."""


@dataclass(frozen=True)
class KBDocument:
    doc_id: str
    content: str
    effective_date: date
    provenance: str
    deprecated: bool = False
    deprecated_reason: str | None = None
    supersedes: str | None = None


class KBLifecycleFilter:
    """Filters retrieved KB documents according to the domain's deprecation policy.

    Args:
        max_document_age_days: documents older than this (by ``effective_date``)
            are excluded even if not explicitly flagged ``deprecated``.
        enforce: when ``False``, the filter is a no-op passthrough. This flag
            exists to power the ``--disable-deprecation-filter`` anti-pattern
            simulator (see src/cli.py) -- it must never default to ``False``
            in production config.
    """

    def __init__(self, max_document_age_days: int = 365, enforce: bool = True) -> None:
        self.max_document_age_days = max_document_age_days
        self.enforce = enforce

    def filter(self, documents: Sequence[KBDocument], as_of: date | None = None) -> list[KBDocument]:
        """Return only documents that pass lifecycle checks, newest-first.

        If ``enforce`` is ``False`` (anti-pattern simulation), every document
        is returned unfiltered -- including deprecated/stale ones -- so the
        caller can observe how legacy-error inheritance silently degrades
        output quality.
        """
        if not self.enforce:
            return sorted(documents, key=lambda d: d.effective_date, reverse=True)

        as_of = as_of or date.today()
        cutoff = as_of - timedelta(days=self.max_document_age_days)

        valid = [doc for doc in documents if not doc.deprecated and doc.effective_date >= cutoff]
        return sorted(valid, key=lambda d: d.effective_date, reverse=True)

    def assert_citable(self, document: KBDocument, as_of: date | None = None) -> None:
        """Raise ``KBLifecycleViolation`` if ``document`` should not be cited as-of today."""
        if not self.enforce:
            return
        as_of = as_of or date.today()
        if document.deprecated:
            raise KBLifecycleViolation(
                f"Document {document.doc_id} is deprecated"
                + (f" ({document.deprecated_reason})" if document.deprecated_reason else "")
            )
        cutoff = as_of - timedelta(days=self.max_document_age_days)
        if document.effective_date < cutoff:
            raise KBLifecycleViolation(
                f"Document {document.doc_id} is stale: effective_date={document.effective_date} "
                f"is older than the {self.max_document_age_days}-day freshness window"
            )
