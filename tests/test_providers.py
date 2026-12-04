from __future__ import annotations

import pytest

from src.providers.local_stub import LocalStubProvider
from src.providers.registry import get_provider


def test_local_stub_provider_is_deterministic():
    provider = LocalStubProvider(simulated_latency_ms=0)
    first = provider.complete("what is the status of claim 123?")
    second = provider.complete("what is the status of claim 123?")
    assert first.text == second.text
    assert first.input_tokens == second.input_tokens
    assert first.output_tokens == second.output_tokens


def test_local_stub_provider_differs_for_different_prompts():
    provider = LocalStubProvider(simulated_latency_ms=0)
    first = provider.complete("prompt A")
    second = provider.complete("a completely different prompt B")
    assert first.text != second.text


def test_get_provider_returns_local_stub_by_default():
    provider = get_provider("local_stub")
    assert isinstance(provider, LocalStubProvider)
    provider_default = get_provider("")
    assert isinstance(provider_default, LocalStubProvider)


def test_get_provider_unknown_spec_raises():
    with pytest.raises(ValueError):
        get_provider("not_a_real_provider")


def test_get_provider_litellm_spec_requires_litellm_or_raises_import_error():
    try:
        provider = get_provider("litellm:gpt-4o")
    except ImportError:
        pytest.skip("litellm not installed in this environment")
    else:
        assert provider.name == "litellm:gpt-4o"


def test_local_stub_second_identical_call_is_a_simulated_cache_hit():
    provider = LocalStubProvider(simulated_latency_ms=0)
    first = provider.complete("repeat this exact prompt")
    second = provider.complete("repeat this exact prompt")
    assert first.cache_creation_tokens > 0
    assert first.cache_read_tokens == 0
    assert second.cache_creation_tokens == 0
    assert second.cache_read_tokens > 0


def test_local_stub_changing_thinking_budget_invalidates_cache():
    provider = LocalStubProvider(simulated_latency_ms=0)
    provider.complete("same prompt", thinking_budget_tokens=1000)
    second = provider.complete("same prompt", thinking_budget_tokens=2000)
    # Same prompt text, but a different thinking budget -- the breakpoint is invalidated,
    # so this must be billed as a fresh cache write, not a cache read.
    assert second.cache_creation_tokens > 0
    assert second.cache_read_tokens == 0


def test_local_stub_changing_effort_invalidates_cache():
    provider = LocalStubProvider(simulated_latency_ms=0)
    first = provider.complete("same prompt", effort="low")
    second = provider.complete("same prompt", effort="high")
    assert first.cache_creation_tokens > 0
    assert second.cache_creation_tokens > 0
    assert second.cache_read_tokens == 0


def test_local_stub_thinking_budget_caps_thinking_tokens():
    provider = LocalStubProvider(simulated_latency_ms=0)
    unbounded = provider.complete("a prompt long enough to produce some thinking tokens")
    bounded = provider.complete(
        "a different prompt long enough to produce some thinking tokens", thinking_budget_tokens=1
    )
    assert bounded.thinking_tokens <= 1
    assert unbounded.thinking_tokens >= 0
