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
