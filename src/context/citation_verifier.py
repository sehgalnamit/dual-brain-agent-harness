"""Citation-span verification: catches fabricated or misattributed citations.

``src/context/kb_lifecycle.py`` already guarantees a cited document is
*fresh and not deprecated*; it does not guarantee the model actually quoted
that document correctly rather than fabricating a plausible-sounding span.
Claude's Citations API addresses the same gap by grounding every citation in
an exact, verifiable source location (see
https://platform.claude.com/docs/en/build-with-claude/citations). This
module is the deterministic, offline equivalent: given a quoted span and the
``KBDocument`` it claims to come from, verify the span actually appears
(exactly, or near-exactly after whitespace normalization) in the document's
content.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.context.kb_lifecycle import KBDocument

__all__ = ["CitationVerifier", "VerifiedCitation"]


@dataclass
class VerifiedCitation:
    doc_id: str
    quoted_span: str
    verified: bool
    reason: str = ""


class CitationVerifier:
    """Checks that quoted spans actually appear in the KBDocument they're attributed to."""

    def __init__(self, min_span_length: int = 8) -> None:
        self.min_span_length = min_span_length

    def verify(self, quoted_span: str, document: KBDocument) -> VerifiedCitation:
        normalized_span = _normalize(quoted_span)
        normalized_content = _normalize(document.content)

        if len(normalized_span) < self.min_span_length:
            return VerifiedCitation(
                doc_id=document.doc_id,
                quoted_span=quoted_span,
                verified=False,
                reason=f"Quoted span shorter than min_span_length={self.min_span_length}; too short to verify.",
            )

        if normalized_span in normalized_content:
            return VerifiedCitation(doc_id=document.doc_id, quoted_span=quoted_span, verified=True)

        return VerifiedCitation(
            doc_id=document.doc_id,
            quoted_span=quoted_span,
            verified=False,
            reason=f"Quoted span not found verbatim in document {document.doc_id!r} -- possible fabricated citation.",
        )

    def verify_all(self, citations: list[tuple[str, KBDocument]]) -> list[VerifiedCitation]:
        return [self.verify(span, doc) for span, doc in citations]


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())
