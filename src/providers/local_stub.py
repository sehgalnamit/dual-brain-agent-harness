"""Deterministic, offline LLM provider stub.

Used as the default provider so the whole harness (demo, tests, CI) runs
with zero API keys and zero network calls. It fabricates plausible
token/latency telemetry from the prompt length so the FinOps meter has
realistic-shaped data to aggregate in CI.

Also simulates Claude's prompt-caching and extended-thinking behavior
closely enough to exercise the FinOps cache-hit-rate math and the
thinking-budget/cache-invalidation interaction documented at
https://platform.claude.com/docs/en/build-with-claude/extended-thinking:
a repeated request with the *same* prompt, thinking budget, and effort is a
simulated cache hit (cheap ``cache_read_tokens``); changing the thinking
budget or effort -- even with an identical prompt -- is a simulated cache
miss (the breakpoint is invalidated, so it bills as a fresh
``cache_creation_tokens`` write).
"""

from __future__ import annotations

import hashlib
import time

from src.providers.base import Effort, LLMResponse

__all__ = ["LocalStubProvider"]


class LocalStubProvider:
    name = "local_stub"

    def __init__(self, simulated_latency_ms: float = 120.0) -> None:
        self.simulated_latency_ms = simulated_latency_ms
        self._seen_cache_keys: set[tuple[str, int | None, str | None]] = set()

    def complete(
        self,
        prompt: str,
        *,
        max_tokens: int = 512,
        thinking_budget_tokens: int | None = None,
        effort: Effort | None = None,
    ) -> LLMResponse:
        start = time.perf_counter()

        input_tokens = max(1, len(prompt) // 4)
        digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        output_tokens = min(max_tokens, 40 + (int(digest[:4], 16) % 80))
        thinking_tokens = output_tokens // 3
        if thinking_budget_tokens is not None:
            thinking_tokens = min(thinking_tokens, thinking_budget_tokens)

        # The cache key includes the thinking configuration: changing it invalidates the
        # breakpoint even though the prompt text itself is unchanged (see module docstring).
        cache_key = (digest, thinking_budget_tokens, effort)
        cache_hit = cache_key in self._seen_cache_keys
        if cache_hit:
            cache_creation_tokens, cache_read_tokens = 0, input_tokens
            latency_bonus_ms = -self.simulated_latency_ms * 0.4  # cache hits are faster
        else:
            cache_creation_tokens, cache_read_tokens = input_tokens, 0
            latency_bonus_ms = 0.0
            self._seen_cache_keys.add(cache_key)

        text = (
            "[local_stub] Deterministic stand-in response. Replace with a real provider "
            f"(see src/providers/litellm_provider.py) for live inference. digest={digest[:8]}"
        )

        elapsed_ms = (time.perf_counter() - start) * 1000 + self.simulated_latency_ms + latency_bonus_ms
        return LLMResponse(
            text=text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            thinking_tokens=thinking_tokens,
            latency_ms=max(0.0, elapsed_ms),
            model=self.name,
            cache_creation_tokens=cache_creation_tokens,
            cache_read_tokens=cache_read_tokens,
        )
