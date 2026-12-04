"""Model-agnostic provider interface.

Every System 2 call goes through this interface so cloners can benchmark "a
cheaper model inside a strong harness" against "a frontier model in a
minimal harness" without touching any harness/context code -- only
``configs/*.yaml``'s ``routing.system2.provider`` and/or environment
variables change.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

__all__ = ["LLMProvider", "LLMResponse"]


@dataclass
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    latency_ms: float
    model: str


class LLMProvider(Protocol):
    """Minimal provider contract. Implementations: local_stub, litellm_provider, ..."""

    name: str

    def complete(self, prompt: str, *, max_tokens: int = 512) -> LLMResponse: ...
