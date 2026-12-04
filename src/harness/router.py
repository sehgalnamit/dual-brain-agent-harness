"""Dual-Brain router: deterministic System 1 fast-path vs. System 2 reasoning escalation.

Cross-reference: "The Dual-Brain Enterprise: Why System 1 Architecture is the
Missing Engine in AI Platforms"
(https://articles.namitsehgal.com/the-dual-brain-enterprise-why-system-1-architecture-is-the-missing-engine-in-ai-platforms)

System 1 rules are evaluated in declared order against a structured fact
sheet (never raw text) using the restricted grammar in
``src/common/safe_eval.py``. The first matching rule wins and returns
instantly (no model call). If no rule matches, or any ``system2.escalate_when``
condition is true, the request escalates to the frontier-reasoning path.

A tiny in-memory semantic cache (normalized-string similarity, via
``difflib``) stands in for a production ANN cache: it lets repeat/near-
duplicate requests resolve at System 1 speed even when no explicit rule
matches, without adding a vector-DB dependency to this reference repo.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any, Literal

from src.common.safe_eval import UnsafeExpressionError, safe_eval_bool

__all__ = ["DualBrainRouter", "RouteDecision", "SemanticCache"]


@dataclass
class RouteDecision:
    system: Literal["system1", "system2"]
    action: str
    confidence: float
    reasoning: str
    latency_ms: float
    matched_rule: str | None = None
    cache_hit: bool = False


@dataclass
class _CacheEntry:
    normalized_query: str
    decision: RouteDecision


class SemanticCache:
    """Bounded LRU-ish cache keyed by approximate string similarity.

    Not a substitute for a real embedding-based cache in production -- it is
    intentionally dependency-free so the reference repo runs fully offline.
    """

    def __init__(self, similarity_threshold: float = 0.92, max_entries: int = 2000) -> None:
        self.similarity_threshold = similarity_threshold
        self.max_entries = max_entries
        self._entries: list[_CacheEntry] = []

    def get(self, query: str) -> RouteDecision | None:
        normalized = _normalize(query)
        for entry in self._entries:
            if SequenceMatcher(None, normalized, entry.normalized_query).ratio() >= self.similarity_threshold:
                return entry.decision
        return None

    def put(self, query: str, decision: RouteDecision) -> None:
        self._entries.append(_CacheEntry(normalized_query=_normalize(query), decision=decision))
        if len(self._entries) > self.max_entries:
            self._entries.pop(0)


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


class DualBrainRouter:
    """Routes a request to System 1 (deterministic) or System 2 (reasoning)."""

    def __init__(self, domain_config: dict[str, Any]) -> None:
        routing = domain_config.get("routing", {})
        self.system1_rules: list[dict[str, Any]] = routing.get("system1", {}).get("rules", [])
        self.escalate_conditions: list[str] = routing.get("system2", {}).get("escalate_when", [])

        cache_cfg = routing.get("system1", {}).get("semantic_cache", {})
        self.cache: SemanticCache | None = None
        if cache_cfg.get("enabled", True):
            self.cache = SemanticCache(
                similarity_threshold=cache_cfg.get("similarity_threshold", 0.92),
                max_entries=cache_cfg.get("max_entries", 2000),
            )

    def route(self, query: str, facts: dict[str, Any]) -> RouteDecision:
        start = time.perf_counter()

        if self.cache is not None:
            cached = self.cache.get(query)
            if cached is not None:
                elapsed_ms = (time.perf_counter() - start) * 1000
                return RouteDecision(
                    system=cached.system,
                    action=cached.action,
                    confidence=cached.confidence,
                    reasoning=f"Semantic cache hit for similar prior query. {cached.reasoning}",
                    latency_ms=elapsed_ms,
                    matched_rule=cached.matched_rule,
                    cache_hit=True,
                )

        # System 2 escalation triggers take precedence over System 1 rules:
        # ambiguity/high-risk must never be auto-resolved by a coincidental rule match.
        for condition in self.escalate_conditions:
            if _safe_condition(condition, facts):
                decision = RouteDecision(
                    system="system2",
                    action="escalate",
                    confidence=1.0,
                    reasoning=f"Escalation condition met: {condition}",
                    latency_ms=(time.perf_counter() - start) * 1000,
                )
                self._maybe_cache(query, decision)
                return decision

        for rule in self.system1_rules:
            condition = rule.get("condition", "")
            if _safe_condition(condition, facts):
                decision = RouteDecision(
                    system="system1",
                    action=rule.get("action", "unknown"),
                    confidence=1.0,
                    reasoning=f"Matched deterministic rule {rule.get('id')}: {condition}",
                    latency_ms=(time.perf_counter() - start) * 1000,
                    matched_rule=rule.get("id"),
                )
                self._maybe_cache(query, decision)
                return decision

        decision = RouteDecision(
            system="system2",
            action="escalate",
            confidence=0.5,
            reasoning="No System 1 rule matched; defaulting to System 2 reasoning.",
            latency_ms=(time.perf_counter() - start) * 1000,
        )
        self._maybe_cache(query, decision)
        return decision

    def _maybe_cache(self, query: str, decision: RouteDecision) -> None:
        if self.cache is not None:
            self.cache.put(query, decision)


def _safe_condition(condition: str, facts: dict[str, Any]) -> bool:
    try:
        return safe_eval_bool(condition, facts)
    except UnsafeExpressionError:
        # Fail closed: a malformed/unsafe rule never silently matches.
        return False
