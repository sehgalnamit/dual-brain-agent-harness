from __future__ import annotations

import pytest

from src.harness.feedforward_guards import FeedforwardGuards, RBACViolation
from src.providers.mcp_adapter import MCPToolAdapter


@pytest.fixture
def guards(domain_config):
    return FeedforwardGuards(domain_config)


def test_call_tool_succeeds_for_permitted_role(guards):
    def fake_executor(tool_name, arguments):
        return f"called {tool_name} with {arguments}"

    adapter = MCPToolAdapter(guards, role="claims_adjuster", tool_executor=fake_executor)
    result = adapter.call_tool("lookup_policy", {"policy_id": "P-1"})
    assert result.is_error is False
    assert "lookup_policy" in result.content


def test_call_tool_raises_rbac_violation_for_disallowed_tool(guards):
    adapter = MCPToolAdapter(guards, role="claims_adjuster", tool_executor=lambda n, a: "unreachable")
    with pytest.raises(RBACViolation):
        adapter.call_tool("approve_payout", {})


def test_call_tool_never_invokes_executor_when_rbac_denies(guards):
    calls = []

    def fake_executor(tool_name, arguments):
        calls.append(tool_name)
        return "should not happen"

    adapter = MCPToolAdapter(guards, role="claims_adjuster", tool_executor=fake_executor)
    with pytest.raises(RBACViolation):
        adapter.call_tool("approve_payout", {})
    assert calls == []


def test_call_tool_wraps_executor_exception_as_error_result(guards):
    def failing_executor(tool_name, arguments):
        raise RuntimeError("downstream MCP server unreachable")

    adapter = MCPToolAdapter(guards, role="senior_adjuster", tool_executor=failing_executor)
    result = adapter.call_tool("approve_payout", {})
    assert result.is_error is True
    assert "unreachable" in result.content
