"""Provider factory: resolves a provider name/spec string to an ``LLMProvider`` instance."""

from __future__ import annotations

from src.providers.base import LLMProvider
from src.providers.local_stub import LocalStubProvider

__all__ = ["get_provider"]


def get_provider(spec: str) -> LLMProvider:
    """Resolve a provider spec string to a provider instance.

    Supported specs:
        - ``"local_stub"``                 -> deterministic, offline stub (default).
        - ``"litellm:<model-name>"``       -> any LiteLLM-supported model, e.g.
          ``"litellm:gpt-4o"``, ``"litellm:claude-3-5-sonnet-20241022"``,
          ``"litellm:gemini/gemini-1.5-pro"``, ``"litellm:ollama/llama3"``.
    """
    if spec == "local_stub" or not spec:
        return LocalStubProvider()

    if spec.startswith("litellm:"):
        from src.providers.litellm_provider import LiteLLMProvider  # local import: optional dep

        model = spec.split(":", 1)[1]
        return LiteLLMProvider(model=model)

    raise ValueError(f"Unknown provider spec: {spec!r}")
