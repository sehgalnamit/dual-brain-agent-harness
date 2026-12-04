"""LiteLLM-backed provider: one adapter for OpenAI, Anthropic, Gemini, and 100+ others.

Optional dependency -- only imported when this provider is actually
selected, so the core harness has zero hard dependency on any one model
vendor's SDK.
"""

from __future__ import annotations

import time

from src.providers.base import Effort, LLMResponse

__all__ = ["LiteLLMProvider"]


class LiteLLMProvider:
    """Routes ``complete()`` through ``litellm.completion`` for ``model``.

    Args:
        model: a LiteLLM model string, e.g. ``"gpt-4o"``, ``"claude-3-5-sonnet-20241022"``,
            ``"gemini/gemini-1.5-pro"``, or ``"ollama/llama3"`` for a fully local run.

    Raises:
        ImportError: if ``litellm`` is not installed (``pip install -r requirements-dev.txt``
            or ``pip install litellm``).
    """

    def __init__(self, model: str) -> None:
        try:
            import litellm
        except ImportError as exc:  # pragma: no cover - exercised only without the optional dep
            raise ImportError(
                "litellm is not installed. Install it with `pip install litellm` or "
                "`pip install -r requirements-dev.txt` to use LiteLLMProvider."
            ) from exc
        self._litellm = litellm
        self.model = model
        self.name = f"litellm:{model}"

    def complete(
        self,
        prompt: str,
        *,
        max_tokens: int = 512,
        thinking_budget_tokens: int | None = None,
        effort: Effort | None = None,
    ) -> LLMResponse:
        start = time.perf_counter()

        kwargs: dict = {}
        if thinking_budget_tokens is not None:
            # Forwarded best-effort: supported by Anthropic/Claude models via LiteLLM; other
            # vendors may ignore or reject it depending on LiteLLM's provider mapping.
            kwargs["thinking"] = {"type": "enabled", "budget_tokens": thinking_budget_tokens}
        if effort is not None:
            kwargs["reasoning_effort"] = effort

        response = self._litellm.completion(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
            **kwargs,
        )
        elapsed_ms = (time.perf_counter() - start) * 1000

        choice = response["choices"][0]["message"]["content"]
        usage = response.get("usage", {}) or {}
        reasoning_details = usage.get("completion_tokens_details", {}) or {}

        return LLMResponse(
            text=choice,
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            thinking_tokens=reasoning_details.get("reasoning_tokens", 0),
            latency_ms=elapsed_ms,
            model=self.model,
            cache_creation_tokens=usage.get("cache_creation_input_tokens", 0) or 0,
            cache_read_tokens=usage.get("cache_read_input_tokens", 0) or 0,
        )
