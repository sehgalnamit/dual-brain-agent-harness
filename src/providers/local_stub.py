"""Deterministic, offline LLM provider stub.

Used as the default provider so the whole harness (demo, tests, CI) runs
with zero API keys and zero network calls. It fabricates plausible
token/latency telemetry from the prompt length so the FinOps meter has
realistic-shaped data to aggregate in CI.
"""

from __future__ import annotations

import hashlib
import time

from src.providers.base import LLMResponse

__all__ = ["LocalStubProvider"]


class LocalStubProvider:
    name = "local_stub"

    def __init__(self, simulated_latency_ms: float = 120.0) -> None:
        self.simulated_latency_ms = simulated_latency_ms

    def complete(self, prompt: str, *, max_tokens: int = 512) -> LLMResponse:
        start = time.perf_counter()

        input_tokens = max(1, len(prompt) // 4)
        digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        output_tokens = min(max_tokens, 40 + (int(digest[:4], 16) % 80))
        thinking_tokens = output_tokens // 3

        text = (
            "[local_stub] Deterministic stand-in response. Replace with a real provider "
            f"(see src/providers/litellm_provider.py) for live inference. digest={digest[:8]}"
        )

        elapsed_ms = (time.perf_counter() - start) * 1000 + self.simulated_latency_ms
        return LLMResponse(
            text=text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            thinking_tokens=thinking_tokens,
            latency_ms=elapsed_ms,
            model=self.name,
        )
