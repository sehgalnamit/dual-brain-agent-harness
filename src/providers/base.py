"""Model-agnostic provider interface.

Every System 2 call goes through this interface so cloners can benchmark "a
cheaper model inside a strong harness" against "a frontier model in a
minimal harness" without touching any harness/context code -- only
``configs/*.yaml``'s ``routing.system2.provider`` and/or environment
variables change.

``cache_creation_tokens``/``cache_read_tokens`` and
``thinking_budget_tokens``/``effort`` mirror Claude's prompt-caching and
extended-thinking controls (see
https://platform.claude.com/docs/en/build-with-claude/extended-thinking and
https://platform.claude.com/docs/en/build-with-claude/context-editing):
cache reads bill at a steep discount versus fresh input tokens, and changing
the thinking budget/effort between otherwise-identical requests invalidates
the cache breakpoint. ``src/finops/meter.py`` and ``src/providers/local_stub.py``
model both effects so the reference FinOps numbers are realistic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

__all__ = ["LLMProvider", "LLMResponse"]

Effort = Literal["low", "medium", "high"]


@dataclass
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    latency_ms: float
    model: str
    cache_creation_tokens: int = 0
    cache_read_tokens: int = 0


class LLMProvider(Protocol):
    """Minimal provider contract. Implementations: local_stub, litellm_provider, ..."""

    name: str

    def complete(
        self,
        prompt: str,
        *,
        max_tokens: int = 512,
        thinking_budget_tokens: int | None = None,
        effort: Effort | None = None,
    ) -> LLMResponse: ...
